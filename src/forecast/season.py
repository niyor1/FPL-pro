"""Train a one-gameweek points model on 2025/26 and score it without changing the planner."""

import argparse
from collections import Counter, defaultdict
from statistics import mean

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from src.core import CFG, DATA, OUT, ROOT, digest, index, read, require, save
from src.forecast.availability import appearance
from src.forecast.model import scores
from src.ingest.deadlines import MANIFEST, season
from src.ingest.previous import REF
from src.ingest.run import history, load
from src.optimiser.rules import available

MODEL = ROOT / "models/points-2025.joblib"
REPORT = OUT / "points-2025"
PARAMETERS = dict(
    max_iter=70,
    max_leaf_nodes=10,
    learning_rate=0.06,
    min_samples_leaf=60,
    l2_regularization=5,
    early_stopping=False,
    random_state=CFG["seed"],
)


def frame(snapshot, prior):
    """Make the same pre-deadline features for archived and live players."""
    g = snapshot["gw"]
    require(g >= 2, "A completed opening gameweek is required")
    played, attack, conceded = Counter(), Counter(), Counter()
    opponents = defaultdict(list)
    for f in snapshot["fixtures"]:
        home, away = f["team_h"], f["team_a"]
        if f["finished"]:
            require(f["event"] and f["event"] < g, "Result in forecast window")
            played.update([home, away])
        elif f["event"] == g:
            opponents[home].append((away, 1))
            opponents[away].append((home, 0))
    players = snapshot["players"]
    for p in players:
        require(
            p.get("expected_goals_conceded") is not None
            and p.get("starts") is not None,
            "Missing player history. Upgrade captures with python -m src.ingest.verify --upgrade",
        )
        attack[p["team"]] += float(p["expected_goals"])
        # A conceded chance appears on the rows of everyone on the pitch.
        conceded[p["team"]] += float(p["expected_goals_conceded"]) / 11

    def recent(p, n):
        if g - n <= 1 or g - n not in prior:
            return p["minutes"] / (g - 1)
        old = prior[g - n].get(p["id"])
        return (p["minutes"] - (old["minutes"] if old else 0)) / n

    projection = scores(snapshot, 1)
    rows = []
    for p in players:
        team = p["team"]
        games = max(played[team], 1)
        matches = opponents[team]
        # Exclude identifiers, labels and final-season membership from the model.
        x = dict(
            position=p["element_type"],
            price=p["now_cost"],
            availability=appearance(p),
            form=float(p["form"]),
            points=p["total_points"] / games,
            minutes=p["minutes"] / games,
            starts=p["starts"] / games,
            last_minutes=recent(p, 1),
            recent_minutes=recent(p, 3),
            xg=float(p["expected_goals"]) / games,
            xa=float(p["expected_assists"]) / games,
            team_xg=attack[team] / games,
            team_xgc=conceded[team] / games,
            home=mean(h for _, h in matches) if matches else 0,
            opponent_xg=mean(attack[t] / max(played[t], 1) for t, _ in matches)
            if matches
            else 0,
            opponent_xgc=mean(conceded[t] / max(played[t], 1) for t, _ in matches)
            if matches
            else 0,
        )
        rows.append(
            dict(
                gw=g,
                id=p["id"],
                fixtures=len(matches),
                features=x,
                active=available(p) and p["minutes"] > 0,
                baseline=projection[p["id"]],
            )
        )
    return rows


def labelled(rows, outcomes):
    require(all(r["id"] in outcomes for r in rows), "Missing player outcomes")
    require(
        all(r["fixtures"] or outcomes[r["id"]] == 0 for r in rows),
        "Points in a blank gameweek",
    )
    return [r | dict(actual=outcomes[r["id"]]) for r in rows]


def matrix(rows):
    x = np.asarray([list(r["features"].values()) for r in rows], dtype=float)
    require(np.isfinite(x).all(), "Non-finite player features")
    return x


def fit(rows):
    # A double is one observation of mean points per fixture, weighted twice.
    played = [r for r in rows if r["fixtures"]]
    weights = np.array([r["fixtures"] for r in played])
    target = np.array([r["actual"] for r in played]) / weights
    return HistGradientBoostingRegressor(**PARAMETERS).fit(
        matrix(played), target, sample_weight=weights
    )


def predict(model, rows):
    per_game = model.predict(matrix(rows))
    require(np.isfinite(per_game).all(), "Non-finite model output")
    return [
        r | dict(prediction=round(max(0.0, float(v)) * r["fixtures"], 3))
        for r, v in zip(rows, per_game, strict=True)
    ]


def walk_forward(weeks):
    train, forecasts = [], []
    for g in sorted(weeks):
        require(all(r["gw"] == g for r in weeks[g]), "Wrong gameweek")
        if g >= 11:
            forecasts.extend(predict(fit(train), weeks[g]))
        train.extend(weeks[g])
    return forecasts


def metrics(rows):
    def errors(key):
        delta = np.array([r[key] - r["actual"] for r in rows])
        return dict(
            mae=float(np.abs(delta).mean()), rmse=float(np.sqrt((delta**2).mean()))
        )

    return dict(n=len(rows), baseline=errors("baseline"), boosted=errors("prediction"))


def report(rows):
    active = [r for r in rows if r["active"]]
    groups = defaultdict(list)
    for r in active:
        groups[r["gw"], r["features"]["position"]].append(r)

    def top(key):
        return mean(
            r["actual"]
            for group in groups.values()
            for r in sorted(group, key=lambda r: (-r[key], r["id"]))[:5]
        )

    return dict(
        all_players=metrics(rows),
        available_with_minutes=metrics(active),
        top_five_per_position=dict(baseline=top("baseline"), boosted=top("prediction")),
        by_week={
            g: metrics([r for r in rows if r["gw"] == g])
            for g in sorted({r["gw"] for r in rows})
        },
    )


def train():
    weeks, prior = {}, {}
    for s, outcomes in season():
        g = s["gw"]
        weeks[g] = labelled(frame(s, prior), outcomes)
        prior[g] = index(s["players"])
    forecasts = walk_forward(weeks)
    rows = [r for week in weeks.values() for r in week]
    metadata = dict(
        season=2025,
        outcome_revision=REF,
        deadlines=digest(read(MANIFEST)),
        sklearn=sklearn.__version__,
        features=list(rows[0]["features"]),
        parameters=PARAMETERS,
        rows=len(rows),
        fit_rows=sum(r["fixtures"] > 0 for r in rows),
    )
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(dict(model=fit(rows), metadata=metadata), MODEL, compress=3)
    print("Trained", metadata["fit_rows"], "non-blank rows from GW2–38.", MODEL)
    return metadata, forecasts


def current(g, paths):
    require(g in paths, f"Missing GW{g} capture")
    s = load(paths[g])
    require(s["season"] == 2026 and s["gw"] == g, "Expected a 2026/27 capture")
    prior = {}
    for k in (g - 1, g - 3):
        if k in paths:
            old = load(paths[k])
            require(
                old["season"] == s["season"] and old["gw"] == k,
                "Invalid previous snapshot",
            )
            prior[k] = index(old["players"])
    return s, frame(s, prior)


def trained_model():
    require(MODEL.is_file(), "First run python -m src.forecast.season train")
    artifact = joblib.load(MODEL)
    meta = artifact["metadata"]
    require(
        meta["sklearn"] == sklearn.__version__
        and meta["deadlines"] == digest(read(MANIFEST))
        and meta["outcome_revision"] == REF
        and meta["parameters"] == PARAMETERS,
        "Model inputs changed. Retrain before scoring.",
    )
    return artifact["model"], meta


def score_week(g, paths, model, meta):
    s, batch = current(g, paths)
    require(
        meta["features"] == list(batch[0]["features"]),
        "Features changed. Retrain before scoring.",
    )
    return s, predict(model, batch)


def evaluate(paths, model, meta):
    rows = []
    for g in range(7, 16):
        _, batch = score_week(g, paths, model, meta)
        data = read(DATA / f"raw/2026/results/{g}.json")
        outcomes = {
            i: p["stats"]["total_points"] for i, p in index(data["players"]).items()
        }
        rows.extend(labelled(batch, outcomes))
    return rows


def rank_latest(paths, model, meta):
    g = max(paths)
    s, batch = score_week(g, paths, model, meta)
    players = index(s["players"])
    ranking = [
        dict(
            id=r["id"],
            name=players[r["id"]]["web_name"],
            team=s["teams"][str(players[r["id"]]["team"])],
            position=r["features"]["position"],
            fixtures=r["fixtures"],
            points=r["prediction"],
            baseline=r["baseline"],
            available=available(players[r["id"]]),
        )
        for r in batch
    ]
    ranking.sort(key=lambda r: (-r["points"], r["id"]))
    path = REPORT / f"2026-gw{g}.json"
    save(
        path,
        dict(
            model=meta,
            gw=g,
            captured=s["captured"],
            deadline=s["deadline"],
            snapshot=s["raw_sha256"],
            players=ranking,
        ),
    )
    print("Saved", path)
    for r in [r for r in ranking if r["available"]][:10]:
        print(r["name"], r["team"], r["points"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["train", "evaluate", "predict"])
    action = parser.parse_args().action
    with threadpool_limits(limits=1):
        if action == "train":
            meta, rows = train()
        else:
            model, meta = trained_model()
            paths = history(2026)
            require(paths, "No 2026/27 captures found")
            if action == "predict":
                return rank_latest(paths, model, meta)
            rows = evaluate(paths, model, meta)
    summary = report(rows)
    path = REPORT / ("walk-forward.json" if action == "train" else "retrospective.json")
    save(
        path,
        dict(
            model=meta,
            metrics=summary,
            forecasts=[
                {k: v for k, v in r.items() if k != "features"}
                | {"position": r["features"]["position"]}
                for r in rows
            ],
        ),
    )
    print("Saved", path)
    for k in ("all_players", "available_with_minutes", "top_five_per_position"):
        print(k, summary[k])


if __name__ == "__main__":
    main()
