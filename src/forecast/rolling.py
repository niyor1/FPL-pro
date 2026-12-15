"""Lagged player features from single-fixture weeks with confirmed scores."""

from collections import Counter, defaultdict
from datetime import datetime
from math import exp

from src.core import DATA, index, read
from src.forecast.availability import availability
from src.ingest.shots import enrich


def history_before(snapshot):
    if snapshot.get("source") == "demo":
        return {}
    results = {}
    directory = DATA / "raw" / str(snapshot["season"]) / "results"
    for g in range(max(1, snapshot["gw"] - 8), snapshot["gw"]):
        path = directory / f"{g}.json"
        if path.exists():
            results[g] = index(read(path)["players"])
            enrich(snapshot, g, results[g])
    return results


def recent(snapshot, results):
    """Keep the latest five team matches with unambiguous fixture attribution."""
    done = {
        f["id"]: f
        for f in snapshot["fixtures"]
        if f["finished"] and f["event"] and f["event"] < snapshot["gw"]
    }
    history = defaultdict(list)
    for gw in sorted(results):
        if gw >= snapshot["gw"]:
            continue
        for i, r in results[gw].items():
            links = r.get("explain", [])
            if len(links) != 1:
                continue
            fixture = done.get(links[0]["fixture"])
            if fixture and fixture["event"] == gw:
                history[i].append(r["stats"])
    return {i: rows[-5:] for i, rows in history.items()}


def minutes_profile(player, rows, games):
    """Shrink recent appearances toward season usage. Probabilities are conditional on fitness."""
    n = len(rows)
    # Two prior observations for the season rate, then two season-weighted recent matches.
    starts = player.get("starts") or 0
    season_start = min(1.0, (starts + 1) / (games + 2))
    season_minutes = min(90.0, (player["minutes"] + 90) / (games + 2))
    weights = [0.8 ** (n - i - 1) for i in range(n)]

    def blend(key, prior):
        return (sum(w * key(r) for w, r in zip(weights, rows)) + 2 * prior) / (
            sum(weights) + 2
        )

    start = blend(lambda r: r["starts"] > 0, season_start)
    sub = blend(
        lambda r: r["minutes"] > 0 and not r["starts"], (1 - season_start) * 0.25
    )
    long = blend(lambda r: r["minutes"] >= 60, season_start * 0.9)
    mins = blend(lambda r: r["minutes"], season_minutes)
    return dict(start=start, sub=sub, sixty=long, minutes=min(90 * (start + sub), mins))


def rate(rows, key):
    minutes = sum(r["minutes"] for r in rows)
    if not minutes or any(r.get(key) is None for r in rows):
        return None
    return 90 * sum(float(r[key]) for r in rows) / minutes


def kickoff(f):
    return datetime.fromisoformat(f["kickoff_time"]) if f.get("kickoff_time") else None


def build(snapshot, horizon, results=None):
    history = recent(snapshot, history_before(snapshot) if results is None else results)
    fixtures = defaultdict(list)
    played = Counter()
    last = {}
    start = snapshot["gw"]
    for f in snapshot["fixtures"]:
        for side, other in [("team_h", "team_a"), ("team_a", "team_h")]:
            t = f[side]
            if f["finished"] and f["event"] and f["event"] < start:
                played[t] += 1
                when = kickoff(f)
                if when and (t not in last or when > last[t]):
                    last[t] = when
            if f["event"] in range(start, start + horizon) and not f["finished"]:
                fixtures[t].append((f, side == "team_h", f[other]))
    # Use player xG totals and minutes-weighted team xGC from the same snapshot.
    attack = Counter()
    defence = Counter()
    time = Counter()
    for p in snapshot["players"]:
        team = p["team"]
        attack[team] += float(p["expected_goals"])
        if p.get("expected_goals_conceded") is not None:
            defence[team] += float(p["expected_goals_conceded"])
            time[team] += p["minutes"]
    output = {}
    for p in snapshot["players"]:
        team = p["team"]
        rows = history.get(p["id"], [])
        profile = minutes_profile(p, rows, played[team])
        xg = rate(rows, "expected_goals")
        xa = rate(rows, "expected_assists")
        stats = dict(
            samples=len(rows),
            xg90=xg,
            xa90=xa,
            xgi90=None if xg is None or xa is None else xg + xa,
            defensive90=rate(rows, "defensive_contribution"),
            npxg90=rate(rows, "non_penalty_expected_goals"),
            set_pieces=sum(
                p.get(k) == 1
                for k in [
                    "penalties_order",
                    "corners_and_indirect_freekicks_order",
                    "direct_freekicks_order",
                ]
            ),
        )
        forecasts = []
        previous = last.get(team)
        for f, home, opp in sorted(
            fixtures[team],
            key=lambda x: (x[0]["event"], x[0].get("kickoff_time") or ""),
        ):
            when = kickoff(f)
            congested = bool(
                when and previous and 0 < (when - previous).total_seconds() < 4 * 86400
            )
            previous = when
            prob = availability(p, f["event"] - start, f, snapshot["season"])
            rotation = 0.95 if congested else 1.0
            scaled = {k: round(v * prob * rotation, 5) for k, v in profile.items()}

            def goals(a, b, venue):
                team_rate = (attack[a] + 4.5) / (played[a] + 3)
                opp_rate = (defence[b] + 4.5 * 11) / (time[b] / 90 + 33)
                return (team_rate + opp_rate) / 2 * (1.08 if venue else 0.92)

            forecasts.append(
                dict(
                    gw=f["event"],
                    home=home,
                    opponent=opp,
                    congested=congested,
                    availability=prob,
                    team_xg=goals(team, opp, home),
                    clean_sheet=exp(-goals(opp, team, not home)),
                    **scaled,
                )
            )
        output[p["id"]] = dict(**stats, fixtures=forecasts)
    return output


def vector(row):
    values = []
    for field in ["xg90", "xa90", "xgi90", "defensive90"]:
        values.extend([row[field] or 0.0, int(row[field] is None)])
    return [
        row["samples"],
        row["set_pieces"],
        *values,
        *[
            sum(f[k] for f in row["fixtures"])
            for k in (
                "start",
                "sub",
                "sixty",
                "minutes",
                "home",
                "team_xg",
                "clean_sheet",
                "congested",
            )
        ],
    ]
