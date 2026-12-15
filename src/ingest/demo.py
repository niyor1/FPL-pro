"""Build a repeatable, in-memory season from the fictional benchmark players."""

from datetime import datetime, timedelta, timezone

from src.core import ROOT, read
from src.ingest.run import normalise


def demo_snapshot():
    players = read(ROOT / "examples/benchmark.json")["players"]
    names = sorted({p["team"] for p in players})
    teams = [dict(id=i, short_name=name) for i, name in enumerate(names, 1)]
    for player in players:
        player["team"] = names.index(player["team"]) + 1
        # Keep exported demo picks distinct from real player IDs.
        player["id"] += 1_000_000

    start = datetime(2026, 8, 15, 10, tzinfo=timezone.utc)
    current = 16
    events, fixtures = [], []
    rotation = [team["id"] for team in teams]
    for gw in range(1, current + 8):
        deadline = start + timedelta(weeks=gw - 1)
        events.append(
            dict(id=gw, is_next=gw == current, deadline_time=deadline.isoformat())
        )
        # Round robin, reversing the venues for the return legs.
        for i in range(len(rotation) // 2):
            home, away = rotation[i], rotation[-i - 1]
            if (i + gw) % 2:
                home, away = away, home
            fixtures.append(
                dict(
                    id=len(fixtures) + 1,
                    event=gw,
                    team_h=home,
                    team_a=away,
                    team_h_difficulty=2 + away % 3,
                    team_a_difficulty=2 + home % 3,
                    started=gw < current,
                    finished=gw < current,
                    kickoff_time=(deadline + timedelta(hours=3)).isoformat(),
                )
            )
        rotation.insert(1, rotation.pop())
    boot = dict(teams=teams, elements=players, events=events)
    captured = start + timedelta(weeks=current - 1, days=-1)
    return normalise(boot, fixtures, captured, "demo")
