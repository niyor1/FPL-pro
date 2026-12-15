"""Transparent, deliberately small baseline. No result lookups during inference."""

from collections import Counter, defaultdict

from src.core import require
from src.forecast.availability import appearance as appearance
from src.forecast.availability import availability


def project(snapshot, horizon=4, policy="recovery"):
    """Return player -> GW -> expected points. Use listed fixtures at capture time."""
    start = snapshot["gw"]
    require(
        type(horizon) is int and 1 <= horizon <= 39 - start,
        "Horizon outside current season",
    )
    require(policy in ("constant", "recovery"), "Unknown availability policy")
    played = Counter()
    schedule = defaultdict(list)
    for f in snapshot["fixtures"]:
        for side in ("team_h", "team_a"):
            if f["finished"]:
                played[f[side]] += 1
            elif f["event"] in range(start, start + horizon):
                difficulty = f[side + "_difficulty"] or 3
                schedule[f[side]].append((f, 1 - 0.12 * (difficulty - 3)))
    predictions = {}
    for p in snapshot["players"]:
        games = played[p["team"]]
        # Shrink playing time and scoring rate towards modest two-game priors.
        full_games = p["minutes"] / 90
        minutes_share = min(1.0, (full_games + 1) / (games + 2))
        rate = (p["total_points"] + 6) / (full_games + 2)
        recent = float(p["form"] or 0)
        base = 0.75 * rate * minutes_share + 0.25 * recent
        weekly = {gw: 0.0 for gw in range(start, start + horizon)}
        for fixture, multiplier in schedule[p["team"]]:
            gw = fixture["event"]
            health = availability(p, gw - start, fixture, snapshot["season"], policy)
            weekly[gw] += base * health * multiplier
        predictions[p["id"]] = {k: round(v, 3) for k, v in weekly.items()}
    return predictions


def scores(snapshot, horizon=4, method="projection"):
    if method == "projection":
        return {
            pid: round(sum(points.values()), 3)
            for pid, points in project(snapshot, horizon).items()
        }
    require(method in ("total_points", "form", "ep_next"), "Unknown ranking method")
    return {p["id"]: float(p[method] or 0) for p in snapshot["players"]}
