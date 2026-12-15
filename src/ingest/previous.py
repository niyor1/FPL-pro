"""Validate a pinned 2025/26 outcome archive. Never use its snapshots as predictors."""

import csv
from collections import Counter
from datetime import datetime
from hashlib import sha256
from io import StringIO

import requests

from src.core import CFG, DATA, ROOT, digest, read, require, save
from src.ingest.run import fetch, history, load

REF = "b28e81730669470d04b8450335049403d4db29b2"
BASE = (
    f"https://raw.githubusercontent.com/olbauday/FPL-Core-Insights/{REF}/data/2025-2026"
)
DIR = DATA / "raw/2025/archive"
HASHES = {
    "players": "20621e5a365a5ab5ed4f787345b75975f2b32e79fab5d219235c6060084ccee4",
    "playerstats": "45deee671ee07bd413422ecdf0a40322abffc186d2fe4f953d17456d9b58ea76",
    "gameweek_summaries": "ae62591d6c4a393f8d63202bd24f509d0717672c2e1a2b4942bd56d63ebaecfe",
}


def table(name):
    path = DIR / f"{name}.csv"
    if path.exists():
        data = path.read_bytes()
    else:
        response = requests.get(f"{BASE}/{name}.csv", timeout=45)
        response.raise_for_status()
        data = response.content
    require(sha256(data).hexdigest() == HASHES[name], "Archive digest mismatch")
    if not path.exists():
        save(path, data.decode())
    return list(csv.DictReader(StringIO(data.decode())))


def reconcile(rows, players):
    seen = set()
    points = Counter()
    final = {}
    for r in sorted(rows, key=lambda x: int(x["gw"])):
        i, g = int(r["id"]), int(r["gw"])
        require(
            i in players and 1 <= g <= 38 and (i, g) not in seen,
            "Unknown or duplicate player-week",
        )
        seen.add((i, g))
        points[i] += int(r["event_points"])
        require(points[i] == int(r["total_points"]), "Cumulative points mismatch")
        if g == 38:
            code = int(players[i]["player_code"])
            require(code not in final, "Duplicate historical code")
            final[code] = dict(
                position=players[i]["position"],
                **{
                    k: int(r[k])
                    for k in (
                        "minutes",
                        "starts",
                        "goals_scored",
                        "assists",
                        "total_points",
                    )
                },
            )
    require(len(final) == len(players), "Incomplete final gameweek")
    return final


def audit():
    dates = sorted(table("gameweek_summaries"), key=lambda r: int(r["id"]))
    deadlines = [datetime.fromisoformat(r["deadline_time"]) for r in dates]
    require(
        [int(r["id"]) for r in dates] == list(range(1, 39))
        and all(r["finished"] == r["data_checked"] == "True" for r in dates)
        and deadlines == sorted(set(deadlines)),
        "Unverified deadlines",
    )
    people = table("players")
    players = {int(r["player_id"]): r for r in people}
    require(len(players) == len(people), "Duplicate player")
    rows = table("playerstats")
    final = reconcile(rows, players)
    s = load(history(2026)[6])
    require(
        deadlines[-1] < datetime.fromisoformat(s["captured"]), "Overlapping seasons"
    )
    matched = [p for p in s["players"] if p["code"] in final]
    require(len(matched) == len({p["code"] for p in matched}), "Ambiguous mapping")
    positions = ["", "Goalkeeper", "Defender", "Midfielder", "Forward"]
    checks = []
    for pos in range(1, 5):
        for p in sorted(
            (p for p in matched if p["element_type"] == pos),
            key=lambda p: -final[p["code"]]["minutes"],
        )[:2]:
            path = DIR / f"official-{p['code']}.json"
            if not path.exists():
                data = fetch(CFG["api"] + f"/element-summary/{p['id']}/")
                save(
                    path,
                    [r for r in data["history_past"] if r["season_name"] == "2025/26"],
                )
            official = read(path)
            require(
                len(official) == 1 and official[0]["element_code"] == p["code"],
                "Historical code mismatch",
            )
            checks.append(
                {
                    k: official[0][k] - v
                    for k, v in final[p["code"]].items()
                    if k != "position" and official[0][k] != v
                }
            )
    require(not any(checks), f"Official totals differ {checks}")
    save(DIR / "verified-priors.json", final)
    return dict(
        source=BASE,
        prior_hash=digest(final),
        hashes=HASHES,
        first=dates[0]["deadline_time"],
        last=dates[-1]["deadline_time"],
        weeks=38,
        player_weeks=len(rows),
        players=len(final),
        matched_gw6=len(matched),
        position_changes=sum(
            final[p["code"]]["position"] != positions[p["element_type"]]
            for p in matched
        ),
        official_spot_checks=len(checks),
    )


if __name__ == "__main__":
    result = audit()
    save(ROOT / "docs/previous-season.json", result)
    print(result)
