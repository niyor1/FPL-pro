"""Dated 2025/26 inputs for single-week forecasting, separate from live captures."""

import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import StringIO

import requests

from src.core import DATA, ROOT, index, read, require, save
from src.ingest.previous import BASE, REF, reconcile, table

MANIFEST = ROOT / "configs/deadlines-2025.json"
CACHE = DATA / "raw/2025/deadlines"
POSITIONS = ("Goalkeeper", "Defender", "Midfielder", "Forward")


def archived(gw, revision, name, *, future=False):
    """Use only the pinned bytes, including on cache hits."""
    sha = revision["sha"]
    path = CACHE / sha / (f"gw{gw}-{name}.csv" if future else f"{name}.csv")
    if path.exists():
        data = path.read_bytes()
    else:
        folder = f"By Tournament/Premier League/GW{gw}/" if name == "fixtures" else ""
        url = f"{BASE.replace(REF, sha)}/{folder}{name}.csv"
        response = requests.get(url, timeout=(10, 60))
        response.raise_for_status()
        data = response.content
    require(
        sha256(data).hexdigest() == revision[name], f"GW{gw} {name} digest mismatch"
    )
    if not path.exists():
        save(path, data.decode())
    return csv.DictReader(StringIO(data.decode("utf-8-sig")))


def fixtures(gw, rows, *, at_deadline=True):
    pairs = []
    for row in rows:
        require(
            int(Decimal(row["gameweek"])) == gw
            and row["finished"] == "False"
            and not row["home_score"]
            and not row["away_score"],
            "Expected an upcoming fixture",
        )
        pairs.append((int(Decimal(row["home_team"])), int(Decimal(row["away_team"]))))
    # Team codes, home first. Announcements predate the respective deadlines.
    # Do not backdate these corrections to earlier forecast origins.
    if at_deadline and gw == 31:  # https://www.premierleague.com/en/news/4593685
        pairs.remove((43, 31))
    if at_deadline and gw == 33:  # https://www.premierleague.com/en/news/4624106
        pairs.extend([(90, 43), (36, 8), (91, 2)])
    if at_deadline and gw == 36:  # https://www.premierleague.com/en/news/4637009
        pairs.append((43, 31))
    return [
        dict(
            event=gw,
            team_h=h,
            team_a=a,
            finished=False,
            team_h_difficulty=3,
            team_a_difficulty=3,
        )
        for h, a in pairs
    ]


def player(row, person):
    chance = row["chance_of_playing_next_round"]
    cost = Decimal(row["now_cost"]) * 10
    require(cost > 0 and cost == int(cost), "Unexpected price precision")
    return dict(
        id=int(row["id"]),
        code=int(person["player_code"]),
        team=int(person["team_code"]),
        element_type=POSITIONS.index(person["position"]) + 1,
        now_cost=int(cost),
        chance_of_playing_next_round=float(chance) if chance else None,
        status=row["status"],
        form=float(row["form"]),
        minutes=int(row["minutes"]),
        starts=int(row["starts"]),
        total_points=int(row["total_points"]),
        expected_goals=float(row["expected_goals"]),
        expected_assists=float(row["expected_assists"]),
        expected_goals_conceded=float(row["expected_goals_conceded"]),
    )


def load_week(item):
    gw, rev, deadline = item
    require(
        datetime.fromisoformat(rev["commit_time"]) < datetime.fromisoformat(deadline),
        f"GW{gw} revision after deadline",
    )
    schedule = fixtures(gw, archived(gw, rev, "fixtures"))
    if gw == 1:
        # Preseason cumulative fields come from the previous season.
        return schedule, []
    people = {int(p["player_id"]): p for p in archived(gw, rev, "players")}
    # The source switched from labelling by upcoming to completed week at GW12.
    label = gw if gw <= 11 else gw - 1
    players = [
        player(r, people[int(r["id"])])
        for r in archived(gw, rev, "playerstats")
        if int(r["gw"]) == label
    ]
    require(index(players).keys() == people.keys(), f"GW{gw} incomplete player table")
    return schedule, players


def check_previous(players, previous):
    """Check that inputs already include the preceding round and nothing later."""
    by_id = index(players)
    for i in by_id.keys() | previous.keys():
        for key in (
            "minutes",
            "starts",
            "total_points",
            "expected_goals",
            "expected_assists",
            "expected_goals_conceded",
        ):
            require(
                by_id.get(i, {}).get(key, 0) == float(previous.get(i, {}).get(key, 0)),
                f"Prior {key} mismatch for player {i}",
            )


def season():
    """Yield a pre-deadline snapshot and separate weekly points and minutes."""
    manifest = read(MANIFEST)
    dates = {int(r["id"]): r["deadline_time"] for r in table("gameweek_summaries")}
    people = {int(r["player_id"]): r for r in table("players")}
    rows = table("playerstats")
    reconcile(rows, people)
    results = {g: {} for g in range(1, 39)}
    for row in rows:
        results[int(row["gw"])][int(row["id"])] = row

    past = []
    jobs = [(g, manifest[str(g)], dates[g]) for g in range(1, 39)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for g, (schedule, players) in enumerate(pool.map(load_week, jobs), 1):
            if g > 1:
                check_previous(players, results[g - 1])
                require(
                    all(
                        p["code"] == int(people[p["id"]]["player_code"])
                        for p in players
                    ),
                    "Player identity changed",
                )
                labels = {
                    i: dict(
                        points=int(r["event_points"]),
                        minutes=int(r["minutes"])
                        - int(results[g - 1].get(i, {}).get("minutes", 0)),
                    )
                    for i, r in results[g].items()
                }
                require(
                    index(players).keys() <= labels.keys(), "Missing player outcomes"
                )
                yield (
                    dict(
                        season=2025,
                        gw=g,
                        players=players,
                        fixtures=past + schedule,
                        deadline=dates[g],
                        revision=manifest[str(g)]["sha"],
                    ),
                    labels,
                )
            past.extend(f | {"finished": True} for f in schedule)
    require(
        len(past) == len({(f["team_h"], f["team_a"]) for f in past}) == 380,
        "Incomplete league schedule",
    )
