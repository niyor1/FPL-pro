"""Train a one-gameweek points model on 2025/26 and score it without changing the planner."""

import argparse
import json
from datetime import datetime

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
)
from threadpoolctl import threadpool_limits

from src.core import CFG, DATA, OUT, ROOT, digest, index, read, require, save
from src.forecast.season_features import FEATURE_VERSION, WINDOWS, frame
from src.forecast.season_report import fallbacks, report
from src.ingest.deadlines import MANIFEST, season
from src.ingest.previous import REF
from src.ingest.run import history, load
from src.optimiser.rules import available

MODEL = ROOT / "models/points-2025.joblib"
REPORT = OUT / "points-2025"
SUMMARY = ROOT / "docs/points-2025.json"
# Fixed before the initial run. No search or tuning on the evaluation folds.
PARAMETERS = dict(
    max_iter=70,
    max_leaf_nodes=10,
    learning_rate=0.06,
    min_samples_leaf=60,
    l2_regularization=5,
    early_stopping=False,
    random_state=CFG["seed"],
)


def model_inputs():
    # A version bump is explicit. The digest also catches a missed bump when
    # feature arithmetic or the archived field mappings change in place.
    sources = (
        "forecast/season",
        "forecast/season_features",
        "forecast/availability",
        "forecast/model",
        "ingest/deadlines",
        "ingest/previous",
        "ingest/run",
        "optimiser/rules",
    )
    return dict(
        feature_version=FEATURE_VERSION,
        feature_code=digest(
            {
                path: (ROOT / "src" / f"{path}.py").read_text(encoding="utf-8")
                for path in sources
            }
        ),
        outcome_revision=REF,
        deadlines=digest(read(MANIFEST)),
        sklearn=sklearn.__version__,
        parameters=PARAMETERS,
    )


def labelled(rows, outcomes):
    require(all(r["id"] in outcomes for r in rows), "Missing player outcomes")
    batch = []
    for r in rows:
        record = outcomes[r["id"]]
        minutes, points = record["minutes"], record["points"]
        require(
            0 <= minutes <= 90 * r["fixtures"], "Invalid minutes for scheduled fixtures"
        )
        require(r["fixtures"] or points == 0, "Points in a blank gameweek")
        batch.append(r | dict(actual=points, appeared=int(minutes > 0)))
    return batch


def matrix(rows):
    x = np.asarray([list(r["features"].values()) for r in rows], dtype=float)
    require(np.isfinite(x).all(), "Non-finite player features")
    return x


def fit(rows):
    scheduled = [r for r in rows if r["fixtures"]]
    x = matrix(scheduled)
    counts = np.array([r["fixtures"] for r in scheduled])
    points = np.array([r["actual"] for r in scheduled])
    # Preserve the original single-stage benchmark exactly.
    direct = HistGradientBoostingRegressor(**PARAMETERS).fit(
        x, points / counts, sample_weight=counts
    )
    # Both new stages model a whole week. Count doubles once and expose the
    # scheduled match count to both stages. No appearance labels at inference.
    week_x = np.column_stack((x, counts))
    appeared = np.array([r["appeared"] for r in scheduled], dtype=bool)
    require(appeared.any(), "No appearances to fit")
    classifier = HistGradientBoostingClassifier(**PARAMETERS).fit(week_x, appeared)
    conditional = HistGradientBoostingRegressor(**PARAMETERS).fit(
        week_x[appeared], points[appeared]
    )
    return dict(direct=direct, appearance=classifier, conditional=conditional)


def predict(model, rows):
    x = matrix(rows)
    counts = np.array([r["fixtures"] for r in rows])
    week_x = np.column_stack((x, counts))
    per_game = model["direct"].predict(x)
    classifier = model["appearance"]
    probability = (
        classifier.predict_proba(week_x)[:, 1]
        if len(classifier.classes_) > 1
        else np.full(len(rows), float(classifier.classes_[0]))
    )
    conditional = model["conditional"].predict(week_x)
    require(
        np.isfinite([per_game, probability, conditional]).all(),
        "Non-finite model output",
    )
    forecasts = []
    for row, rate, prob, pts in zip(
        rows, per_game, probability, conditional, strict=True
    ):
        if not row["fixtures"]:
            prob = pts = 0.0
        forecasts.append(
            row
            | dict(
                prediction=round(max(0.0, float(rate)) * row["fixtures"], 3),
                p_play=float(prob),
                points_if_play=float(pts),
                two_stage=round(float(prob * pts), 3),
            )
        )
    return forecasts


def walk_forward(weeks):
    train, forecasts = [], []
    for g in sorted(weeks):
        require(all(r["gw"] == g for r in weeks[g]), "Wrong gameweek")
        if g >= 11:
            forecasts.extend(predict(fit(train), weeks[g]))
        train.extend(weeks[g])
    return forecasts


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
        **model_inputs(),
        features=list(rows[0]["features"]),
        training_fallbacks=fallbacks(rows),
        conditional_rows=sum(r["appeared"] for r in rows),
        stage_features=[*rows[0]["features"], "fixtures"],
        rows=len(rows),
        fit_rows=sum(r["fixtures"] > 0 for r in rows),
    )
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(dict(model=fit(rows), metadata=metadata), MODEL, compress=3)
    print("Trained", metadata["fit_rows"], "non-blank rows from GW2–38.", MODEL)
    return metadata, forecasts


def context(g, paths):
    require(g in paths, f"Missing GW{g} capture")
    s = load(paths[g])
    require(s["season"] == 2026 and s["gw"] == g, "Expected a 2026/27 capture")
    prior = {}
    for n in WINDOWS.values():
        k = g - n
        if k > 1 and k in paths:
            old = load(paths[k])
            require(
                old["season"] == s["season"]
                and old["gw"] == k
                and datetime.fromisoformat(old["captured"])
                < datetime.fromisoformat(s["captured"]),
                "Invalid previous snapshot",
            )
            prior[k] = index(old["players"])
    return s, prior


def current(g, paths):
    s, prior = context(g, paths)
    return s, frame(s, prior)


def trained_model():
    require(MODEL.is_file(), "First run python -m src.forecast.season train")
    artifact = joblib.load(MODEL)
    meta = artifact["metadata"]
    require(
        all(meta.get(k) == value for k, value in model_inputs().items()),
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
            i: dict(points=p["stats"]["total_points"], minutes=p["stats"]["minutes"])
            for i, p in index(data["players"]).items()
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
            adjusted=r["adjusted"],
            p_play=r["p_play"],
            points_if_play=r["points_if_play"],
            two_stage=r["two_stage"],
            fallbacks=r["fallbacks"],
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
            fallbacks=fallbacks(batch),
            players=ranking,
        ),
    )
    print("Saved", path)
    print("Minutes fallbacks", fallbacks(batch))
    for r in [r for r in ranking if r["available"]][:10]:
        print(
            r["name"],
            r["team"],
            "direct",
            r["points"],
            "two-stage",
            r["two_stage"],
            "P(play)",
            round(r["p_play"], 3),
        )


def write_report(name, meta, rows, *, sensitivity_start):
    summary = report(rows)
    # Re-score an explicit subset of the same out-of-sample predictions.
    subset = [r for r in rows if r["gw"] >= sensitivity_start]
    sensitivity = report(subset)
    sensitivity.pop("by_week")
    summary["sensitivity"] = dict(first_gw=sensitivity_start, **sensitivity)
    path = REPORT / f"{name}.json"
    forecasts = [
        {k: v for k, v in r.items() if k != "features"}
        | {"position": r["features"]["position"]}
        for r in rows
    ]
    summary["forecast_digest"] = digest(forecasts)
    save(path, dict(model=meta, metrics=summary, forecasts=forecasts))
    print("Saved", path)
    for k in (
        "all_players",
        "available_with_minutes",
        "top_five_per_position",
        "fallbacks",
    ):
        print(k, summary[k])
    return summary


def evaluation_inputs(paths):
    # Publish aggregate comparisons only. Fingerprint the actual local evaluation
    # data so another checkout can detect different snapshots or label revisions.
    return dict(
        captures={g: digest(read(paths[g])) for g in range(4, 16) if g in paths},
        results={
            g: digest(read(DATA / f"raw/2026/results/{g}.json")["players"])
            for g in range(7, 16)
        },
    )


def publish(meta, walk, retrospective, paths):
    summary = dict(
        model=meta,
        retrospective_inputs=evaluation_inputs(paths),
        walk_forward=walk,
        retrospective=retrospective,
    )
    save(SUMMARY, json.dumps(summary, indent=2, allow_nan=False) + "\n")
    print("Saved", SUMMARY)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=["train", "evaluate", "predict", "compare"],
        help="compare retrains, evaluates both seasons and writes the public summary",
    )
    action = parser.parse_args().action
    with threadpool_limits(limits=1):
        if action in ("train", "compare"):
            meta, rows = train()
            walk = write_report("walk-forward", meta, rows, sensitivity_start=25)
            if action == "train":
                return
        model, meta = trained_model()
        paths = history(2026)
        require(paths, "No 2026/27 captures found")
        if action == "predict":
            return rank_latest(paths, model, meta)
        rows = evaluate(paths, model, meta)
        retrospective = write_report("retrospective", meta, rows, sensitivity_start=9)
        if action == "compare":
            publish(meta, walk, retrospective, paths)


if __name__ == "__main__":
    main()
