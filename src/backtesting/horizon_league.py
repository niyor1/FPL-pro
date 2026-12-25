"""Compare one- and four-week planning on the same deadlines and starting squads."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from src.backtesting.closed_loop import starting_squad
from src.backtesting.forecast_league import LIMIT, SQUADS, replay, summarize
from src.core import CFG, DATA, ROOT, digest, index, read, require, save
from src.forecast.horizon import REPORT, WINDOW, inputs, targets
from src.forecast.season_report import DRAWS
from src.ingest.deadlines import season
from src.ingest.run import history, load
from src.optimiser.plan import DECAY, FT_VALUE

METHODS = ("adjusted_1", "direct_1", "adjusted_4", "direct_4")
PUBLIC = ROOT / "docs/horizon.json"


def projections(g, rows):
    weeks = targets(g)
    forecasts = {"baseline": {r["id"]: {g: r["baseline"]} for r in rows}}
    for method in METHODS:
        field, horizon = method.split("_")
        n = int(horizon)
        forecasts[method] = {
            r["id"]: dict(zip(weeks[:n], r[field][:n], strict=True)) for r in rows
        }
    return forecasts


def starts(s):
    values = {p["id"]: p["total_points"] for p in s["players"]}
    return [starting_squad(s, seed, values=values) for seed in range(SQUADS)]


def errors(forecasts, results):
    """Only completed targets are scored. Four-week totals require all four results."""
    report = {}
    for label, offsets in [(str(k + 1), [k]) for k in range(WINDOW)] + [
        ("total", range(WINDOW))
    ]:
        pairs = [
            (r, sum(results[g + k][r["id"]] for k in offsets))
            for g, rows in forecasts.items()
            if all(g + k in results for k in offsets)
            for r in rows
            if r["active"]
        ]
        if not pairs:
            continue
        entry = dict(n=len(pairs))
        for field in ("adjusted", "direct"):
            diff = np.array(
                [sum(r[field][k] for k in offsets) - actual for r, actual in pairs]
            )
            entry[field] = dict(
                mae=float(np.abs(diff).mean()), rmse=float(np.sqrt((diff**2).mean()))
            )
        report[label] = entry
    return report


def outcomes(g):
    path = DATA / f"raw/2026/results/{g}.json"
    return {
        i: p["stats"]["total_points"] for i, p in index(read(path)["players"]).items()
    }


def prepare(year):
    archived = year == 2025
    name = "walk-forward" if archived else "retrospective"
    raw = read(REPORT / f"{name}.json")
    require(
        raw["model"]["inputs"] == inputs()
        and digest(raw["forecasts"]) == raw["forecast_digest"],
        "Run python -m src.forecast.horizon compare",
    )
    forecasts = {int(k): v for k, v in raw["forecasts"].items()}
    weeks = list(range(11, 39) if archived else range(7, 17))
    require(list(forecasts) == weeks, "Incomplete horizon forecasts")
    if archived:
        data = {s["gw"]: (s, labels) for s, labels in season() if s["gw"] in weeks}
        snapshots = {g: data[g][0] for g in weeks}
        results = {g: {i: r["points"] for i, r in data[g][1].items()} for g in weeks}
    else:
        paths = history(2026)
        hashes = {str(g): digest(read(paths[g])) for g in range(4, 17) if g in paths}
        require(raw["captures"] == hashes, "Changed retrospective captures")
        snapshots = {g: load(paths[g]) for g in weeks}
        results = {g: outcomes(g) for g in weeks}
    rounds = {}
    for g, s in snapshots.items():
        players = index(s["players"])
        require(
            s["season"] == year
            and s["gw"] == g
            and players.keys() == index(forecasts[g]).keys(),
            "Forecast pool mismatch",
        )
        rounds[g] = (players, projections(g, forecasts[g]))
    initial = starts(snapshots[weeks[0]])
    info = dict(
        weeks=weeks,
        predictions=digest(raw),
        results=digest(results),
        start_digest=digest(initial),
        active_errors=errors(forecasts, results),
    )
    return initial, rounds, results, info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--procs", type=int, default=4)
    args = parser.parse_args()
    report = dict(
        inputs=inputs(),
        squads=SQUADS,
        limit=LIMIT,
        ft_value=FT_VALUE,
        decay=DECAY,
        bootstrap_seed=CFG["seed"],
        draws=DRAWS,
    )
    with ProcessPoolExecutor(max_workers=args.procs) as pool:
        for year in (2025, 2026):
            initial, rounds, results, info = prepare(year)
            jobs = [
                pool.submit(replay, year, rounds, results, start, METHODS)
                for start in initial
            ]
            runs = []
            for job in jobs:
                runs.append(job.result())
                print(year, len(runs), "of", len(initial), flush=True)
            block = dict(**info, **summarize(runs))
            save(
                REPORT / f"league-{year}.json", dict(starts=initial, runs=runs, **block)
            )
            report[str(year)] = block
            print(
                year, {k: v["net"] for k, v in block["standings"].items()}, flush=True
            )
    save(PUBLIC, json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
