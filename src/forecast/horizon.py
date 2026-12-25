"""Direct forecasts for each of the next four gameweeks, from one deadline."""

import argparse
from collections import defaultdict

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from src.core import OUT, ROOT, digest, index, read, require, save
from src.forecast.season import PARAMETERS, context, matrix, model_inputs
from src.forecast.season_features import frame
from src.ingest.deadlines import archived, fixtures, season
from src.ingest.run import history

WINDOW = 4
MODEL = ROOT / "models/horizon-2025.joblib"
REPORT = OUT / "horizon"
SCHEDULE = ROOT / "configs/horizon-2025.json"


def inputs():
    return dict(
        **model_inputs(),
        schedule=digest(read(SCHEDULE)),
        horizon_code=digest((ROOT / "src/forecast/horizon.py").read_text()),
        window=WINDOW,
    )


def targets(g):
    return range(g, min(g + WINDOW, 39))


def extend(snapshot, hashes):
    """Read later fixtures at the origin revision, never from a later deadline."""
    g = snapshot["gw"]
    schedule = list(snapshot["fixtures"])
    # Three fixtures moved into GW33 still appeared in the archived GW34 file.
    # The verified current schedule takes precedence over stale future entries.
    known = {(f["team_h"], f["team_a"]) for f in schedule}
    future = set()
    for target in targets(g)[1:]:
        rev = dict(sha=snapshot["revision"], fixtures=hashes[str(g)][str(target)])
        rows = archived(target, rev, "fixtures", future=True)
        for match in fixtures(target, rows, at_deadline=False):
            pair = match["team_h"], match["team_a"]
            if pair not in known:
                require(pair not in future, "Duplicate future fixture")
                future.add(pair)
                schedule.append(match)
    return snapshot | dict(fixtures=schedule)


def batches(snapshot, prior):
    return {
        t: frame(snapshot, prior, lead=t - snapshot["gw"] + 1)
        for t in targets(snapshot["gw"])
    }


def fit(rows, cutoff):
    """The target, not just the origin, must be before the decision."""
    require(
        rows and max(r["target"] for r in rows) < cutoff, "Unfinished training week"
    )
    counts = np.asarray([r["fixtures"] for r in rows])
    points = np.asarray([r["actual"] for r in rows])
    return HistGradientBoostingRegressor(**PARAMETERS).fit(
        matrix(rows), points / counts, sample_weight=counts
    )


def predict(models, frames):
    first = next(iter(frames))
    forecast = {
        r["id"]: dict(
            id=r["id"],
            active=r["active"],
            baseline=r["baseline"],
            fixtures=[],
            adjusted=[],
            direct=[],
        )
        for r in frames[first]
    }
    for target, batch in frames.items():
        model = models[target - first + 1]
        rates = model.predict(matrix(batch))
        require(np.isfinite(rates).all(), "Non-finite horizon prediction")
        for row, rate in zip(batch, rates, strict=True):
            player = forecast[row["id"]]
            player["fixtures"].append(row["fixtures"])
            player["adjusted"].append(row["adjusted"])
            player["direct"].append(round(max(0.0, float(rate)) * row["fixtures"], 3))
    return list(forecast.values())


def mature(pending, training, target, outcomes):
    """Release only this week's labels, after producing all current predictions."""
    for lead, rows in pending.pop(target).items():
        for r in rows:
            if r["fixtures"]:
                training[lead].append(
                    dict(
                        features=r["features"],
                        fixtures=r["fixtures"],
                        target=target,
                        actual=outcomes[r["id"]]["points"],
                    )
                )


def train():
    hashes = read(SCHEDULE)
    prior, walk = {}, {}
    pending, training = defaultdict(dict), defaultdict(list)
    first = 11
    for snapshot, outcomes in season():
        g = snapshot["gw"]
        frames = batches(extend(snapshot, hashes), prior)
        if g >= first:
            models = {t - g + 1: fit(training[t - g + 1], g) for t in frames}
            walk[g] = predict(models, frames)
        for target, batch in frames.items():
            pending[target][target - g + 1] = batch
        mature(pending, training, g, outcomes)
        prior[g] = index(snapshot["players"])
    require(not pending and set(walk) == set(range(first, 39)), "Incomplete season")
    models = {k: fit(rows, 39) for k, rows in training.items()}
    meta = dict(
        inputs=inputs(), rows={str(k): len(rows) for k, rows in training.items()}
    )
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(dict(models=models, metadata=meta), MODEL, compress=3)
    write("walk-forward", walk, meta)
    print("Training rows per lead", meta["rows"], flush=True)
    return models, meta


def trained():
    require(MODEL.exists(), "Run python -m src.forecast.horizon train")
    saved = joblib.load(MODEL)
    require(saved["metadata"]["inputs"] == inputs(), "Horizon inputs changed. Retrain.")
    return saved["models"], saved["metadata"]


def write(name, forecasts, meta, captures=None):
    payload = dict(
        model=meta,
        captures=captures,
        forecasts=forecasts,
        forecast_digest=digest(forecasts),
    )
    save(REPORT / f"{name}.json", payload)
    print("Saved", name, digest(payload), flush=True)


def evaluate(models, meta):
    paths = history(2026)
    forecasts = {g: predict(models, batches(*context(g, paths))) for g in range(7, 17)}
    captures = {g: digest(read(paths[g])) for g in range(4, 17) if g in paths}
    write("retrospective", forecasts, meta, captures)


def latest(models, meta):
    paths = history(2026)
    s, prior = context(max(paths), paths)
    players = index(s["players"])
    rows = predict(models, batches(s, prior))
    for row in rows:
        p = players[row["id"]]
        row.update(
            name=p["web_name"],
            team=s["teams"][str(p["team"])],
            direct_total=round(sum(row["direct"]), 3),
            adjusted_total=round(sum(row["adjusted"]), 3),
        )
    rows.sort(key=lambda r: (-r["direct_total"], r["id"]))
    path = REPORT / f"2026-gw{s['gw']}.json"
    save(
        path,
        dict(
            model=meta,
            weeks=list(targets(s["gw"])),
            captured=s["captured"],
            deadline=s["deadline"],
            snapshot=s["raw_sha256"],
            players=rows,
        ),
    )
    print("Saved", path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["train", "compare", "predict"])
    action = parser.parse_args().action
    with threadpool_limits(limits=1):
        models, meta = trained() if action == "predict" else train()
        if action == "compare":
            evaluate(models, meta)
        if action == "predict":
            latest(models, meta)


if __name__ == "__main__":
    main()
