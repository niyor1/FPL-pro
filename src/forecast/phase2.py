"""One-week minutes formula and blends. Never write to the forward experiment."""

from collections import Counter
from datetime import datetime
from statistics import mean

import numpy as np
from scipy.optimize import minimize
from threadpoolctl import threadpool_limits

from src.core import OUT, ROOT, digest, index, read, require, save
from src.forecast import horizon, season
from src.forecast.rolling import minutes_profile
from src.ingest.run import history, load
from src.optimiser.rules import available

PUBLIC = ROOT / "docs/phase2.json"
LOCAL = OUT / "phase2"
FIELDS = {
    "baseline": "baseline",
    "adjusted": "adjusted",
    "minutes": "minutes_only",
    "B": "improved",
    "C": "prediction",
    "D": "two_stage",
    **{k: k for k in ("E1", "E2", "E3", "E4")},
}
COMPONENTS = ("improved", "prediction", "two_stage")
EQUAL = [1 / 3] * 3


def profiles(s, past):
    """Derive recent single-match usage from consecutive pre-deadline totals."""
    g = s["gw"]
    matches = Counter()
    played = Counter()
    for f in s["fixtures"]:
        if f["finished"]:
            require(0 < f["event"] < g, "Result in forecast window")
            for team in (f["team_h"], f["team_a"]):
                matches[f["event"], team] += 1
                played[team] += 1
    current = index(s["players"])
    snapshots = {**past, g: current}
    result = {}
    for i, p in current.items():
        rows = []
        for t in range(max(2, g - 5), g):
            if matches[t, p["team"]] != 1:
                continue
            before = snapshots.get(t, {}).get(i)
            after = snapshots.get(t + 1, {}).get(i)
            if before is None or after is None:
                continue
            require(
                before["code"] == after["code"] == p["code"], "Player identity changed"
            )
            if before["team"] != p["team"] or after["team"] != p["team"]:
                continue
            mins = after["minutes"] - before["minutes"]
            starts = after["starts"] - before["starts"]
            if 0 <= mins <= 90 and starts in (0, 1):
                rows.append(dict(minutes=mins, starts=starts))
        games = played[p["team"]]
        profile = minutes_profile(p, rows, games)
        # Half weight to minutes and half to expected appearance points
        # (one for playing and a second for reaching 60 minutes).
        play = min(1.0, profile["start"] + profile["sub"])
        sixty = min(play, profile["sixty"])
        share = 0.5 * profile["minutes"] / 90 + 0.25 * (play + sixty)
        full = p["minutes"] / 90
        old = min(1.0, (full + 1) / (games + 2))
        rate = (p["total_points"] + 6) / (full + 2)
        form = 0.25 * float(p["form"] or 0)
        base = 0.75 * rate * old + form
        revised = 0.75 * rate * share + form
        # Preserve fixture and availability multipliers in the saved projections.
        scale = revised / base if rows and base > 0 else 1.0
        result[i] = dict(**profile, samples=len(rows), scale=scale)
    return result


def weights(errors):
    """Minimum squared error convex combination of the three out-of-fold forecasts."""
    if not errors:
        return EQUAL.copy()
    err = np.asarray(errors, dtype=float)
    gram = err.T @ err / len(err)
    fit = minimize(
        lambda w: w @ gram @ w,
        EQUAL,
        jac=lambda w: 2 * gram @ w,
        method="SLSQP",
        bounds=[(0, 1)] * 3,
        constraints={"type": "eq", "fun": lambda w: w.sum() - 1},
        options={"ftol": 1e-12},
    )
    require(fit.success and np.isfinite(fit.x).all(), "Ensemble fit failed")
    return (fit.x / fit.x.sum()).tolist()


def combine(row, profile, mix):
    b = round(row["adjusted"] * profile["scale"], 3)
    c, d = row["prediction"], row["two_stage"]
    return row | dict(
        improved=b,
        minutes_only=round(row["baseline"] * profile["scale"], 3),
        E1=round(mean([b, c]), 3),
        E2=round(mean([c, d]), 3),
        E3=round(mean([b, c, d]), 3),
        E4=round(sum(w * v for w, v in zip(mix, (b, c, d), strict=True)), 3),
    )


def enrich(snapshots, batches, fixed=None):
    """Use expanding weights on 2025/26 and fixed weights in the next season."""
    past, learned, rows, errors = {}, {}, {}, []
    for g, s in sorted(snapshots.items()):
        if g in batches:
            mix = weights(errors) if fixed is None else fixed
            profile = profiles(s, past)
            require(
                profile.keys() == index(batches[g]).keys(), "Different player pools"
            )
            learned[g] = mix
            rows[g] = [combine(r, profile[r["id"]], mix) for r in batches[g]]
            if fixed is None:
                errors.extend(
                    [
                        [r[k] - r["actual"] for k in COMPONENTS]
                        for r in rows[g]
                        if r["active"]
                    ]
                )
        past[g] = index(s["players"])
    require(rows.keys() == batches.keys(), "Missing comparison deadline")
    return rows, learned, weights(errors) if fixed is None else fixed


def source():
    return digest(
        {
            name: (ROOT / f"src/forecast/{name}.py").read_text()
            for name in ("phase2", "rolling")
        }
    )


def latest():
    published = read(PUBLIC)
    require(
        published["source"] == source()
        and published["comparison"] == digest(read(season.SUMMARY)),
        "Run python -m src.backtesting.phase2_league first",
    )
    paths = history(2026)
    require(paths, "No 2026/27 captures")
    g = max(paths)
    s, prior = season.context(g, paths)
    past = {}
    for t in range(max(2, g - 5), g):
        if t in paths:
            old = load(paths[t])
            require(
                old["season"] == 2026
                and old["gw"] == t
                and datetime.fromisoformat(old["captured"])
                < datetime.fromisoformat(s["captured"]),
                "Invalid history",
            )
            past[t] = index(old["players"])
    profile = profiles(s, past)
    players = index(s["players"])
    with threadpool_limits(limits=1):
        model, meta = season.trained_model()
        require(meta == read(season.SUMMARY)["model"], "Unexpected one-week model")
        multi, _ = horizon.trained()
        frames = horizon.batches(s, prior)
        window = index(horizon.predict(multi, frames))
        rows = season.predict(model, frames[g])
    rankings = []
    for row in rows:
        i = row["id"]
        p = players[i]
        combined = combine(row, profile[i], published["weights"])
        require(window[i]["direct"][0] == row["prediction"], "Inconsistent first lead")
        rankings.append(
            dict(
                id=i,
                name=p["web_name"],
                team=s["teams"][str(p["team"])],
                position=p["element_type"],
                price=p["now_cost"],
                available=available(p),
                p_play=row["p_play"],
                conditional=row["points_if_play"],
                usage=profile[i],
                scores={name: combined[k] for name, k in FIELDS.items()},
                direct=window[i]["direct"],
                adjusted=window[i]["adjusted"],
                fixtures=window[i]["fixtures"],
            )
        )
    payload = dict(
        season=2026,
        gw=g,
        captured=s["captured"],
        deadline=s["deadline"],
        snapshot=s["raw_sha256"],
        report=digest(published),
        players=rankings,
    )
    save(LOCAL / "latest.json", payload)
    print("Saved", len(rankings), "players for GW", g, LOCAL / "latest.json")


if __name__ == "__main__":
    latest()
