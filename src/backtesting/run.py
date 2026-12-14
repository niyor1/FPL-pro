"""Walk-forward forecasting and forced-transfer replay using confirmed results."""

import argparse
from collections import defaultdict
from random import Random
from statistics import mean

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.core import CFG, DATA, OUT, index, read, require, save
from src.forecast.model import appearance, scores
from src.generation.scenarios import sample
from src.ingest.run import history, load
from src.optimiser.rules import available, rank


def features(s, h):
    """Only the frozen snapshot enters this function."""
    projected = scores(s, h)
    fixtures = defaultdict(list)
    for f in s["fixtures"]:
        if f["event"] in range(s["gw"], s["gw"] + h):
            for k in ("team_h", "team_a"):
                fixtures[f[k]].append(f[k + "_difficulty"] or 3)
    x = []
    for p in s["players"]:
        fs = fixtures[p["team"]]
        games = max(1, s["gw"] - 1)
        x.append(
            [
                *(int(p["element_type"] == i) for i in range(1, 5)),
                appearance(p),
                p["now_cost"],
                p["minutes"] / games,
                p["starts"] / games,
                p["total_points"] / games,
                float(p["form"]),
                float(p["points_per_game"]),
                float(p["expected_goals"]) / games,
                float(p["expected_assists"]) / games,
                p["clean_sheets"] / games,
                len(fs),
                sum(fs),
                projected[p["id"]],
            ]
        )
    return np.asarray(x, dtype=float)


def frame(snapshot, results, h):
    ids = [p["id"] for p in snapshot["players"]]
    weeks = range(snapshot["gw"], snapshot["gw"] + h)
    require(all(i in results[g] for i in ids for g in weeks), "Missing player outcome")
    y = np.asarray([sum(results[g][i] for g in weeks) for i in ids])
    return features(snapshot, h), y, dict(zip(ids, y.tolist()))


def regress(train, x, ids):
    previous_x = np.concatenate([item[0] for item in train])
    previous_y = np.concatenate([item[1] for item in train])
    models = {
        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=20)),
        "boosted": HistGradientBoostingRegressor(
            max_iter=50,
            max_leaf_nodes=12,
            l2_regularization=2,
            random_state=CFG["seed"],
        ),
    }
    return {
        k: dict(zip(ids, model.fit(previous_x, previous_y).predict(x).tolist()))
        for k, model in models.items()
    }


def replay(season, h, count):
    paths = history(season)
    results = {
        int(p.stem): {r["id"]: r["stats"]["total_points"] for r in read(p)["players"]}
        for p in (DATA / "raw" / str(season) / "results").glob("*.json")
    }
    frames = {}
    report = []
    for gw, path in paths.items():
        if any(g not in results for g in range(gw, gw + h)):
            continue
        s = load(path)
        players = index(s["players"])
        x, y, actual = frame(s, results, h)
        # Train only on targets completed strictly before this decision.
        unfinished = {f["event"] for f in s["fixtures"] if not f["finished"]}
        train = [
            g
            for g in frames
            if g + h <= gw and not unfinished.intersection(range(g, g + h))
        ]
        frames[gw] = (x, y)
        if not train:
            continue
        methods = {
            "projection": scores(s, h),
            "form": scores(s, h, "form"),
            "total_points": scores(s, h, "total_points"),
        }
        if h == 1:
            methods["ep_next"] = scores(s, h, "ep_next")
        methods.update(regress([frames[g] for g in train], x, list(players)))
        pool = [i for i, p in players.items() if available(p)]
        loss = {
            m: round(
                float(np.sqrt(np.mean([(pred[i] - actual[i]) ** 2 for i in pool]))), 3
            )
            for m, pred in methods.items()
            if m not in ("total_points", "form")
        }
        picks = []
        for n in range(count):
            squad, out = sample(players, Random(f"{season}-{gw}-{n}"), n % 4 + 1)
            rows, _ = rank(players, squad, out, methods["projection"])
            if not rows:
                continue

            def choose(pred):
                return max(
                    rows,
                    key=lambda r: (
                        pred[r["id"]],
                        float(players[r["id"]]["form"]),
                        r["bank_after"],
                        -r["id"],
                    ),
                )["id"]

            selected = {method: choose(pred) for method, pred in methods.items()}
            picks.append(
                dict(
                    out=out,
                    squad=squad,
                    selected=selected,
                    points={m: actual[i] for m, i in selected.items()},
                )
            )
        require(picks, "No legal replacements")
        report.append(
            dict(
                gw=gw,
                captured=s["captured"],
                snapshot=s["raw_sha256"],
                train=train,
                rmse=loss,
                realised={m: mean(r["points"][m] for r in picks) for m in methods},
                unique={m: len({r["selected"][m] for r in picks}) for m in methods},
                picks=picks,
            )
        )
    require(report, "Not enough completed, non-overlapping windows for this horizon")
    summary = {
        k: {m: round(mean(r[k][m] for r in report), 3) for m in report[0][k]}
        for k in ("rmse", "realised")
    }
    summary.update(
        weeks=[r["gw"] for r in report], scenarios=sum(len(r["picks"]) for r in report)
    )
    return dict(season=season, horizon=h, summary=summary, folds=report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, default=2026)
    parser.add_argument("--count", type=int, default=40)
    parser.add_argument("--horizon", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    result = replay(args.season, args.horizon, args.count)
    save(OUT / f"replay-{args.season}-{args.horizon}.json", result)
    print(result["summary"])
