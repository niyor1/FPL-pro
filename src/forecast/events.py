"""Walk-forward minutes and event models. Run with verified prior-season usage only."""

import json
from collections import defaultdict
from random import Random

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.backtesting.decisions import compare_move, summarize
from src.backtesting.run import features
from src.core import DATA, OUT, ROOT, digest, index, read, require, save
from src.forecast.model import scores
from src.forecast.poisson import expected
from src.forecast.rolling import build
from src.generation.scenarios import sample
from src.ingest.previous import DIR
from src.ingest.run import history, load
from src.optimiser.rules import rank

DRAWS = 1024


def target(p, r):
    pos = p["element_type"]
    return dict(
        start=int(r["starts"] > 0),
        sub=int(not r["starts"] and r["minutes"] > 0),
        sixty=int(r["minutes"] >= 60),
        minutes=r["minutes"],
        goal=int(r["goals_scored"] > 0),
        assist=int(r["assists"] > 0),
        clean=int(r["clean_sheets"] > 0),
        defensive=int(
            pos != 1 and r["defensive_contribution"] >= (10 if pos == 2 else 12)
        ),
    )


def frame(s, priors):
    profiles = build(s, 1)
    players = s["players"]
    require(
        all(len(r["fixtures"]) == 1 for r in profiles.values()),
        "Single-fixture folds only",
    )
    fixtures = [profiles[p["id"]]["fixtures"][0] for p in players]
    x = features(s, 1, profiles)
    extra = []
    for p in players:
        prior = priors.get(str(p["code"]), {})
        extra.append(
            [
                p["status"] == "d",
                p["status"] == "i",
                p["status"] == "s",
                float(
                    p.get("chance_of_playing_next_round")
                    if p.get("chance_of_playing_next_round") is not None
                    else -1
                ),
                bool(prior),
                prior.get("minutes", 0) / 38,
                prior.get("starts", 0) / 38,
            ]
        )
    x = np.column_stack((x, extra))
    baseline = {
        k: np.array([f[k] for f in fixtures])
        for k in ("minutes", "start", "sub", "sixty")
    }
    return dict(
        x=x,
        base=baseline,
        profiles=profiles,
        congestion=np.array([f["congested"] for f in fixtures]),
        injury=np.array([p["status"] in ("i", "d") for p in players]),
        rotation=np.array([p["starts"] >= 0.6 * (s["gw"] - 1) for p in players]),
        pos=np.array([p["element_type"] for p in players]),
    )


def logistic(x, y, test):
    classes = np.unique(y)
    if len(classes) == 1:
        return np.full(len(test), float(classes[0]))
    model = make_pipeline(StandardScaler(), LogisticRegression(C=0.08, max_iter=400))
    return model.fit(x, y).predict_proba(test)[:, 1]


def predict(past, now):
    x = np.vstack([f["x"] for f in past])
    test = now["x"]
    y = {k: np.concatenate([f["y"][k] for f in past]) for k in past[0]["y"]}
    pos = np.concatenate([f["pos"] for f in past])
    playing = y["start"] + y["sub"] > 0
    p = {"start": logistic(x, y["start"], test)}
    bench = y["start"] == 0
    p["sub"] = (1 - p["start"]) * logistic(x[bench], y["sub"][bench], test)
    appear = p["start"] + p["sub"]
    for k in ("sixty", "goal", "assist", "clean", "defensive"):
        mask = playing.copy()
        if k == "clean":
            mask = y["sixty"] > 0
        if k == "defensive":
            mask &= pos != 1
        prob = logistic(x[mask], y[k][mask], test)
        if k == "defensive":
            prob[now["pos"] == 1] = 0
        p[k] = prob * (p["sixty"] if k == "clean" else appear)
    for key, n in (("minutes", 0), ("minutes_no_prior", 4)):
        model = HistGradientBoostingRegressor(
            max_iter=45, max_leaf_nodes=10, l2_regularization=3, random_state=42
        )
        cols = x.shape[1] - n
        p[key] = (
            model.fit(x[:, :cols], y["minutes"]).predict(test[:, :cols]).clip(0, 90)
        )
    return p


def simulate(p, pos, seed):
    rng = np.random.default_rng(seed)

    def draw(prob):
        return rng.random((DRAWS, len(pos))) < prob

    appear = p["start"] + p["sub"]
    plays = draw(appear)

    def conditional(key, parent):
        return draw(
            np.divide(
                p[key], parent, out=np.zeros_like(parent, dtype=float), where=parent > 0
            )
        )

    sixty = plays & conditional("sixty", appear)
    total = plays.astype(int) + sixty
    total += (plays & conditional("goal", appear)) * np.array([0, 10, 6, 5, 4])[pos]
    total += 3 * (plays & conditional("assist", appear))
    total += 2 * (plays & conditional("defensive", appear))
    total += (sixty & conditional("clean", p["sixty"])) * np.array([0, 4, 4, 1, 0])[pos]
    return total.mean(axis=0)


def calibration(p, y):
    require(
        len(p) == len(y) > 0 and np.all((p >= 0) & (p <= 1)), "Invalid probabilities"
    )
    bins = np.minimum(9, (p * 10).astype(int))
    error = sum(abs((p[bins == k] - y[bins == k]).sum()) for k in range(10)) / len(y)
    return dict(
        n=len(y),
        brier=round(float(np.mean((p - y) ** 2)), 5),
        predicted=round(float(p.mean()), 5),
        observed=round(float(y.mean()), 5),
        ece10=round(float(error), 5),
    )


def metrics(frames):
    out = {}
    for name in ("base", "fitted"):
        out[name] = {}
        for k in frames[0][name]:
            pred = np.concatenate([f[name][k] for f in frames])
            truth = np.concatenate(
                [f["y"]["minutes" if k.startswith("minutes") else k] for f in frames]
            )
            if k.startswith("minutes"):
                out[name][k + "_mae"] = round(float(abs(pred - truth).mean()), 3)
            else:
                out[name][k] = calibration(pred, truth)
        for group in (
            "congestion",
            "injury",
            "rotation",
            "defenders",
            "midfielders",
            "forwards",
        ):
            if group in ("defenders", "midfielders", "forwards"):
                if name == "base":
                    continue
                mask = (
                    np.concatenate([f["pos"] for f in frames])
                    == {"defenders": 2, "midfielders": 3, "forwards": 4}[group]
                )
                keys = ["defensive"]
            else:
                mask = np.concatenate([f[group] for f in frames])
                keys = ["start", "sub"] if group == "injury" else ["start"]
            if mask.any():
                out[name][group] = {
                    k: calibration(
                        np.concatenate([f[name][k] for f in frames])[mask],
                        np.concatenate([f["y"][k] for f in frames])[mask],
                    )
                    for k in keys
                }
    return out


def recovery(past, paths):
    """For injury flags, forecast any minutes in the second and third week."""
    output = {}
    for offset in (1, 2):
        samples = {}
        fitted = []
        baseline = []
        truth = []
        folds = []
        for g in range(6, 16 - offset):
            snap = load(paths[g])
            profiles = build(snap, offset + 1)
            test = []
            rates = []
            ids = []
            for i, pl in enumerate(snap["players"]):
                if pl["status"] not in ("i", "d"):
                    continue
                games = [
                    f for f in profiles[pl["id"]]["fixtures"] if f["gw"] == g + offset
                ]
                if len(games) != 1:
                    continue
                f = games[0]
                test.append([*past[g]["x"][i], f["availability"], int(f["congested"])])
                rates.append(f["start"] + f["sub"])
                ids.append(pl["id"])
            unfinished = {f["event"] for f in snap["fixtures"] if not f["finished"]}
            train = [
                k for k in samples if k + offset < g and k + offset not in unfinished
            ]
            if len(train) >= 2:
                x = np.vstack([samples[k][0] for k in train])
                y = np.concatenate([samples[k][1] for k in train])
                fitted.extend(logistic(x, y, np.array(test)))
                baseline.extend(rates)
                folds.append(dict(gw=g, target=g + offset, train=train))
            outcomes = index(
                read(DATA / f"raw/2026/results/{g + offset}.json")["players"]
            )
            labels = np.array([int(outcomes[i]["stats"]["minutes"] > 0) for i in ids])
            samples[g] = (test, labels)
            if len(train) >= 2:
                truth.extend(labels)
        output[offset] = dict(
            folds=folds,
            fitted=calibration(np.array(fitted), np.array(truth)),
            baseline=calibration(np.array(baseline), np.array(truth)),
        )
    return output


def check_scoring(player, record):
    stats = record["stats"]
    parts = [v for f in record["explain"] for v in f["stats"]]
    require(
        sum(v["points"] for v in parts) == stats["total_points"],
        "Final points disagree with scoring breakdown",
    )
    earned = sum(
        v["points"] for v in parts if v["identifier"] == "defensive_contribution"
    )
    require(
        earned == 2 * target(player, stats)["defensive"], "Defensive scoring mismatch"
    )


def benchmark():
    prior = read(DIR / "verified-priors.json")
    require(
        digest(prior) == read(ROOT / "docs/previous-season.json")["prior_hash"],
        "Historical priors changed",
    )
    paths = history(2026)
    past = {}
    folds = []
    moves = defaultdict(list)
    for g in range(6, 16):
        s = load(paths[g])
        players = index(s["players"])
        row = frame(s, prior)
        unfinished = {f["event"] for f in s["fixtures"] if not f["finished"]}
        train = [k for k in past if k < g and k not in unfinished]
        if len(train) >= 3:
            p = predict([past[k] for k in train], row)
            row["fitted"] = p
            event = simulate(p, row["pos"], g + 350)
            methods = {
                "projection": scores(s, 1),
                "poisson": {
                    i: expected(v, row["profiles"][i]) for i, v in players.items()
                },
                "events": dict(zip(players, event.tolist(), strict=True)),
            }
            decisions = []
            for n in range(40):
                squad, out = sample(players, Random(f"2026-{g}-{n}"), n % 4 + 1)
                for name, values in methods.items():
                    rows, _ = rank(players, squad, out, values)
                    if rows:
                        decisions.append((name, squad, out, rows[0]["id"]))
        # Only reveal this deadline's outcomes after predictions and moves are fixed.
        actual = index(read(DATA / f"raw/2026/results/{g}.json")["players"])
        for i, pl in players.items():
            check_scoring(pl, actual[i])
        ys = [target(pl, actual[i]["stats"]) for i, pl in players.items()]
        row["y"] = {k: np.array([r[k] for r in ys]) for k in ys[0]}
        past[g] = row
        if len(train) < 3:
            continue
        results = {g: {i: v["stats"]["total_points"] for i, v in actual.items()}}
        weekly = {
            k: {i: {g: v} for i, v in values.items()} for k, values in methods.items()
        }
        for name, squad, out, incoming in decisions:
            moves[name].append(
                compare_move(players, squad, out, incoming, weekly[name], results)
            )
        rmse = {
            k: round(
                float(
                    np.sqrt(
                        np.mean([(v - results[g][i]) ** 2 for i, v in values.items()])
                    )
                ),
                4,
            )
            for k, values in methods.items()
        }
        folds.append(
            dict(
                gw=g,
                train=train,
                snapshot=s["raw_sha256"],
                outcome=digest(results),
                rmse=rmse,
                minutes_mae=metrics([row])["fitted"]["minutes_mae"],
            )
        )
    tested = [past[f["gw"]] for f in folds]
    save(OUT / "event-moves.json", moves)
    return dict(
        draws=DRAWS,
        prior_hash=digest(prior),
        checked_points=sum(len(f["x"]) for f in past.values()),
        recovery=recovery(past, paths),
        folds=folds,
        overall=metrics(tested),
        last_week=metrics(tested[-1:]),
        moves={k: summarize(v) for k, v in moves.items()},
    )


if __name__ == "__main__":
    report = benchmark()
    save(ROOT / "docs/event-models.json", json.dumps(report, indent=2) + "\n")
    print(report["moves"])
