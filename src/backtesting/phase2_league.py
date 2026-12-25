"""Compare the Phase 2 forecasts on matched gameweeks and simulated squads."""

import argparse
import json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

from src.backtesting.forecast_league import LIMIT, SQUADS, replay, summarize
from src.backtesting.horizon_league import starts
from src.core import CFG, digest, index, read, require, save
from src.forecast import season
from src.forecast.phase2 import FIELDS, LOCAL, PUBLIC, enrich, source
from src.forecast.season_report import DRAWS, metrics, paired, weekly_totals
from src.ingest.deadlines import season as archive
from src.ingest.previous import table
from src.ingest.run import history, load


def comparison(year, summary):
    historical = year == 2025
    part = "walk_forward" if historical else "retrospective"
    saved = read(season.REPORT / (part.replace("_", "-") + ".json"))
    require(
        saved["model"] == summary["model"]
        and all(saved["model"].get(k) == v for k, v in season.model_inputs().items())
        and digest(saved["forecasts"]) == summary[part]["forecast_digest"],
        "Run python -m src.forecast.season compare",
    )
    weeks = range(11, 39) if historical else range(7, 16)
    if historical:
        snapshots = {s["gw"]: s for s, _ in archive()}
        names = {int(p["player_id"]): p["web_name"] for p in table("players")}
    else:
        paths = history(year)
        require(
            digest(season.evaluation_inputs(paths))
            == digest(summary["retrospective_inputs"]),
            "Changed comparison captures",
        )
        snapshots = {g: load(paths[g]) for g in range(2, 16) if g in paths}
        names = {
            p["id"]: p["web_name"] for s in snapshots.values() for p in s["players"]
        }
    batches = defaultdict(list)
    for r in saved["forecasts"]:
        batches[r["gw"]].append(r)
    require(
        set(batches) == set(weeks)
        and all(s["season"] == year and s["gw"] == g for g, s in snapshots.items()),
        "Mismatched comparison weeks",
    )
    return snapshots, batches, names


def prepare(snapshots, rows):
    rounds, results = {}, {}
    for g, batch in rows.items():
        players = index(snapshots[g]["players"])
        forecasts = {
            name: {r["id"]: {g: r[key]} for r in batch} for name, key in FIELDS.items()
        }
        rounds[g] = (players, forecasts)
        results[g] = {r["id"]: r["actual"] for r in batch}
    return rounds, results


def score(rows, runs):
    totals = [weekly_totals(batch, FIELDS) for batch in rows.values()]
    all_rows = [r for batch in rows.values() for r in batch]
    active = [r for r in all_rows if r["active"]]
    weekly = {}
    for j, (g, batch) in enumerate(rows.items()):
        weekly[g] = dict(
            net={m: mean(run[m][j]["net"] for run in runs) for m in runs[0]},
            errors=metrics([r for r in batch if r["active"]], FIELDS),
        )
    return dict(
        weekly=weekly,
        all_players=metrics(all_rows, FIELDS),
        active=metrics(active, FIELDS),
        top_five={
            name: sum(w[name][-1] for w in totals) / sum(w[name][-2] for w in totals)
            for name in FIELDS
        },
        bootstrap=paired(totals, DRAWS, CFG["seed"], FIELDS),
        **summarize(runs),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--procs", type=int, default=4)
    args = parser.parse_args()
    summary = read(season.SUMMARY)
    report = dict(
        source=source(),
        comparison=digest(summary),
        limit=LIMIT,
        squads=SQUADS,
        methods=list(FIELDS),
    )
    fixed = None
    with ProcessPoolExecutor(max_workers=args.procs) as pool:
        for year in (2025, 2026):
            snapshots, batches, names = comparison(year, summary)
            rows, learned, fixed = enrich(snapshots, batches, fixed)
            print(year, "B, C, D weights for next season", fixed, flush=True)
            initial = starts(snapshots[min(rows)])
            rounds, results = prepare(snapshots, rows)
            jobs = [
                pool.submit(replay, year, rounds, results, start, tuple(FIELDS))
                for start in initial
            ]
            runs = []
            for job in jobs:
                runs.append(job.result())
                print(year, len(runs), "of", SQUADS, flush=True)
            scores = score(rows, runs)
            detail = dict(names=names, starts=initial, runs=runs, forecasts=rows)
            save(LOCAL / f"{year}.json", detail)
            captures = {g: digest(s) for g, s in snapshots.items()}
            report[str(year)] = dict(
                weeks=list(rows),
                weights=learned,
                detail=digest(detail),
                captures=captures,
                **scores,
            )
            print({k: v["net"] for k, v in scores["standings"].items()}, flush=True)
    report["weights"] = fixed
    save(PUBLIC, json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
