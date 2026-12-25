"""Replay all one-week forecasts on the same squads. Run season compare first."""

import argparse
import json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

import numpy as np

from src.backtesting.closed_loop import starting_squad
from src.backtesting.decisions import lineup, points
from src.backtesting.league import roster, sale
from src.core import CFG, ROOT, digest, index, read, require, save
from src.forecast.season import REPORT, SUMMARY, evaluation_inputs, model_inputs
from src.forecast.season_report import METHODS, DRAWS
from src.ingest.deadlines import season
from src.ingest.run import history, load
from src.optimiser.plan import DECAY, FT_VALUE, select
from src.optimiser.rules import available, check_move, club_counts

LIMIT = 2
SQUADS = 16
PUBLIC = ROOT / "docs/forecast-league.json"


def forecast_weeks(year, summary):
    """Reject stale forecasts, including predictions made against different captures."""
    historical = year == 2025
    part = "walk_forward" if historical else "retrospective"
    saved = read(REPORT / (part.replace("_", "-") + ".json"))
    require(
        saved["model"] == summary["model"]
        and all(saved["model"].get(k) == v for k, v in model_inputs().items())
        and digest(saved["forecasts"]) == summary[part]["forecast_digest"],
        "Forecast inputs changed. Run python -m src.forecast.season compare",
    )
    weeks = range(11, 39) if historical else range(7, 16)
    if historical:
        snapshots = {s["gw"]: s for s, _ in season() if s["gw"] in weeks}
    else:
        paths = history(2026)
        require(
            digest(evaluation_inputs(paths)) == digest(summary["retrospective_inputs"]),
            "Evaluation data changed",
        )
        snapshots = {g: load(paths[g]) for g in weeks}
    rows = defaultdict(list)
    for row in saved["forecasts"]:
        rows[row["gw"]].append(row)
    require(set(rows) == set(weeks), "Missing forecast week")
    rounds = {}
    results = {}
    for g in weeks:
        s = snapshots[g]
        players = index(s["players"])
        batch = index(rows[g])
        require(
            s["season"] == year and s["gw"] == g and players.keys() == batch.keys(),
            "Mismatched forecast pool",
        )
        forecasts = {
            name: {i: {g: r[key]} for i, r in batch.items()}
            for name, key in METHODS.items()
        }
        rounds[g] = (players, forecasts)
        results[g] = {i: r["actual"] for i, r in batch.items()}
    return snapshots[weeks.start], rounds, results


def decision(year, g, players, weekly, state, hold=False):
    """Solve using only pre-deadline prices and projections."""
    paid = dict(state["purchases"])
    require(paid.keys() <= players.keys(), "A held player left the forecast pool")
    free = state["free_transfers"]
    held = lineup(players, paid, weekly, g)
    bank = state["bank"]
    top_up = year == 2025 and g == 15
    outs, ins = [], []
    if not hold:
        weeks = sorted(weekly[next(iter(paid))])
        require(weeks == list(range(g, g + len(weeks))), "Wrong forecast window")
        owned = {i: sale(players[i]["now_cost"], price) for i, price in paid.items()}
        plan = select(
            players,
            owned,
            bank,
            free,
            weekly,
            LIMIT,
            ft_value=0 if top_up or g == 38 else FT_VALUE,
            decay=DECAY if len(weeks) > 1 else 1.0,
        )
        outs, ins = plan["outs"], plan["ins"]
        require(
            len(ins) == len(outs) <= LIMIT
            and set(outs) <= paid.keys()
            and paid.keys().isdisjoint(ins),
            "Invalid transfer selection",
        )
        # Real club moves can push a squad over the limit before the deadline.
        # A hold is allowed. Any purchase must produce a legal squad.
        if max(club_counts(players, paid).values()) <= 3:
            bank, hit = check_move(players, roster(players, state), outs, ins)
        else:
            require(all(available(players[i]) for i in ins), "Unavailable purchase")
            bank += sum(owned[i] for i in outs) - sum(
                players[i]["now_cost"] for i in ins
            )
            hit = 4 * max(0, len(ins) - free)
        for i in outs:
            del paid[i]
        for i in ins:
            paid[i] = players[i]["now_cost"]
    else:
        hit = 0
    after = dict(
        purchases=sorted(paid.items()),
        bank=bank,
        free_transfers=5 if top_up else min(5, max(0, free - len(ins)) + 1),
    )
    if ins:
        roster(players, after)
    line = lineup(players, paid, weekly, g)
    if not hold:
        projected = line["projected"] + sum(
            lineup(players, paid, weekly, t)["projected"] for t in weeks[1:]
        )
        require(
            abs(projected - plan["gross_points"]) < 0.001,
            "Lineup score mismatch",
        )
    return (
        after,
        dict(
            **line,
            outs=outs,
            ins=ins,
            hit=hit,
            bank=bank,
            free=free,
            free_next=after["free_transfers"],
        ),
        held,
    )


def replay(year, rounds, results, start, methods=tuple(METHODS)):
    """Each method keeps its own squad. Outcomes only enter after selection."""
    runs = {}
    for method in ("hold", *methods):
        state = start
        rows = []
        for g in sorted(rounds):
            players, forecasts = rounds[g]
            weekly = forecasts["baseline" if method == "hold" else method]
            state, line, held = decision(
                year, g, players, weekly, state, method == "hold"
            )
            net = points(line, results) - line["hit"]
            rows.append(
                line
                | dict(
                    net=net,
                    captain_points=results[g][line["captain"]],
                    gain=net - points(held, results),
                )
            )
        runs[method] = rows
    return runs


def summarize(runs):
    """Aggregate the matched starts before resampling common gameweek shocks."""
    table = {}
    weekly = {}
    for name in runs[0]:
        histories = [run[name] for run in runs]
        matrix = np.array([[w["net"] for w in rows] for rows in histories])
        weekly[name] = matrix.mean(axis=0)
        moves = [w for rows in histories for w in rows if w["ins"]]
        table[name] = dict(
            net=float(matrix.sum(axis=1).mean()),
            captain_bonus=mean(
                sum(w["captain_points"] for w in rows) for rows in histories
            ),
            transfers=sum(len(w["ins"]) for w in moves) / len(runs),
            hit_points=sum(w["hit"] for w in moves) / len(runs),
            transfer_weeks=len(moves),
            positive_transfer_weeks=sum(w["gain"] > 0 for w in moves),
            same_week_gain=sum(w["gain"] for w in moves) / len(runs),
            wins_vs_hold=sum(
                sum(w["net"] for w in r[name]) > sum(w["net"] for w in r["hold"])
                for r in runs
            ),
        )
    n = len(weekly["hold"])
    counts = np.random.default_rng(CFG["seed"]).multinomial(
        n, np.full(n, 1 / n), size=DRAWS
    )
    pairs = {}
    for j, name in enumerate(weekly):
        for other in list(weekly)[:j]:
            diff = weekly[name] - weekly[other]
            pairs[f"{name}_minus_{other}"] = dict(
                net=float(diff.sum()),
                ci95=np.quantile(counts @ diff, [0.025, 0.975]).tolist(),
                weeks_ahead=int((diff > 0).sum()),
                squads_ahead=sum(
                    sum(w["net"] for w in run[name]) > sum(w["net"] for w in run[other])
                    for run in runs
                ),
            )
    return dict(standings=table, paired=pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--procs", type=int, default=4)
    args = parser.parse_args()
    summary = read(SUMMARY)
    report = dict(
        source=digest(summary),
        squads=SQUADS,
        limit=LIMIT,
        ft_value=FT_VALUE,
        bootstrap_seed=CFG["seed"],
        squad_seeds=list(range(SQUADS)),
        horizon=1,
        draws=DRAWS,
    )
    with ProcessPoolExecutor(max_workers=args.procs) as pool:
        for year in [2025, 2026]:
            first, rounds, results = forecast_weeks(year, summary)
            values = {p["id"]: p["total_points"] for p in first["players"]}
            starts = [
                starting_squad(first, seed, values=values) for seed in range(SQUADS)
            ]
            for start in starts:
                roster(index(first["players"]), start)
            jobs = [
                pool.submit(replay, year, rounds, results, start) for start in starts
            ]
            runs = []
            for job in jobs:
                runs.append(job.result())
                print(year, len(runs), "of", SQUADS, "matched squads", flush=True)
            result = summarize(runs)
            report[str(year)] = dict(
                weeks=list(rounds), start_digest=digest(starts), **result
            )
            save(
                REPORT / f"league-{year}.json", dict(starts=starts, runs=runs, **result)
            )
            for method, row in result["standings"].items():
                print(method, row["net"], flush=True)
    save(PUBLIC, json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
