"""Shared pre-deadline features and target-week formula comparisons."""

from collections import Counter, defaultdict
from statistics import mean

from src.core import require
from src.forecast.availability import appearance
from src.forecast.model import project
from src.optimiser.rules import available

FEATURE_VERSION = 2
WINDOWS = {"last_minutes": 1, "recent_minutes": 3}
PRIOR_GAMES = 5


def recent_minutes(player, old, games, window_games, at_start):
    """Return minutes per team match and a reason when the full window is unavailable."""
    average = player["minutes"] / max(games, 1)
    if at_start:
        return average, "season_start"
    if old is None:
        return average, "missing_capture"
    before = old.get(player["id"])
    if before is None:
        return average, "new_player"
    require(before.get("code") == player.get("code"), "Player identity changed")
    if before["team"] != player["team"]:
        return average, "changed_team"
    if not window_games:
        return average, "no_matches"
    change = player["minutes"] - before["minutes"]
    if not 0 <= change <= 90 * window_games:
        return average, "inconsistent_minutes"
    return change / window_games, None


def adjusted_scores(snapshot, played, attack, conceded, lead=1):
    """Keep the original formula and replace only the per-fixture difficulty input."""
    games = sum(played.values())
    league_xg = sum(attack.values()) / games if games else 0
    league_xgc = sum(conceded.values()) / games if games else 0

    def difficulty(opponent):
        if not played[opponent] or not league_xg or not league_xgc:
            return 3.0
        # Difference in league-relative rates shrunk towards equality.
        difference = (
            attack[opponent] / league_xg - conceded[opponent] / league_xgc
        ) / (played[opponent] + PRIOR_GAMES)
        return min(5.0, max(1.0, 3.0 + 2 * difference))

    fixtures = [
        f
        | dict(
            team_h_difficulty=difficulty(f["team_a"]),
            team_a_difficulty=difficulty(f["team_h"]),
        )
        if f["event"] == snapshot["gw"] + lead - 1
        else f
        for f in snapshot["fixtures"]
    ]
    return project(snapshot | dict(fixtures=fixtures), lead)


def frame(snapshot, prior, *, lead=1):
    """Move only the target fixtures forward. All history ends at the origin."""
    g = snapshot["gw"]
    require(g >= 2, "A completed opening gameweek is required")
    require(1 <= lead <= 39 - g, "Invalid forecast lead")
    target = g + lead - 1
    played, attack, conceded = Counter(), Counter(), Counter()
    counts = {n: Counter() for n in WINDOWS.values()}
    opponents = defaultdict(list)
    for f in snapshot["fixtures"]:
        home, away = f["team_h"], f["team_a"]
        if f["finished"]:
            require(f["event"] and f["event"] < g, "Result in forecast window")
            played.update([home, away])
            for n, count in counts.items():
                if f["event"] >= g - n:
                    count.update([home, away])
        elif f["event"] == target:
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
        # Each conceded chance is attributed to the players on the pitch.
        conceded[p["team"]] += float(p["expected_goals_conceded"]) / 11

    projection = project(snapshot, lead)
    adjusted = adjusted_scores(snapshot, played, attack, conceded, lead)
    rows = []
    for p in players:
        team = p["team"]
        games = max(played[team], 1)
        matches = opponents[team]
        recent, fallbacks = {}, {}
        for key, n in WINDOWS.items():
            if g - n == 1:
                # The window spans every completed match. Ignore preseason totals.
                recent[key] = p["minutes"] / games
                continue
            recent[key], reason = recent_minutes(
                p, prior.get(g - n), games, counts[n][team], g - n < 1
            )
            if reason:
                fallbacks[key] = reason
        x = dict(
            position=p["element_type"],
            price=p["now_cost"],
            availability=appearance(p),
            form=float(p["form"]),
            points=p["total_points"] / games,
            minutes=p["minutes"] / games,
            starts=p["starts"] / games,
            **recent,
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
                fallbacks=fallbacks,
                active=available(p) and p["minutes"] > 0,
                baseline=projection[p["id"]][target],
                adjusted=adjusted[p["id"]][target],
            )
        )
    return rows
