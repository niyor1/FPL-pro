"""Optional non-penalty shot data. Preserve provenance and reject ambiguous joins."""

import csv
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal

import requests

from src.core import DATA, digest, index, read, require, save
from src.ingest.run import latest, load

REPO = "olbauday/FPL-Core-Insights"
REF = "4c9061f059fe77e327163fa10f4736cca7c32bb7"


def player_id(row):
    pid = Decimal(row["player_id"])
    require(pid == int(pid), "Invalid player ID")
    return int(pid)


def join(results, players, shots):
    stats = {}
    links = defaultdict(set)
    for row in players:
        if not row["player_id"]:
            continue
        i = player_id(row)
        if i not in results or len(results[i]["explain"]) != 1:
            continue
        key = (row["match_id"], i)
        require(key not in stats, "Duplicate match player")
        stats[key] = row
        links[key[0]].add(results[i]["explain"][0]["fixture"])
    counts = Counter()
    values = Counter()
    incomplete = set()
    seen = set()
    for shot in shots:
        match = shot["match_id"]
        token = (match, shot["shot_index"])
        require(token not in seen, "Duplicate shot")
        seen.add(token)
        # Never infer an anonymous shooter. Require complete counts for each
        # linked player independently, even if a teammate is unidentified.
        if not shot["player_id"]:
            continue
        key = (match, player_id(shot))
        if key not in stats or not shot["situation"] or not shot["xg"]:
            incomplete.add(key)
            continue
        counts[key] += 1
        xg = Decimal(shot["xg"])
        require(0 <= xg <= 1, "Invalid shot xG")
        if shot["situation"].lower() != "penalty":
            values[key] += xg
    mapped = Counter(next(iter(ids)) for ids in links.values() if len(ids) == 1)
    verified = {}
    for (match, i), row in stats.items():
        if (match, i) in incomplete or len(links[match]) != 1:
            continue
        fixture = next(iter(links[match]))
        if mapped[fixture] != 1:
            continue
        total = counts[match, i]
        if Decimal(row["total_shots"] or "0") != total:
            continue
        if not total and float(results[i]["stats"]["expected_goals"]) > 0:
            continue
        verified[str(i)] = dict(fixture=fixture, xg=float(values[match, i]))
    return verified


def directory(season):
    return DATA / "raw" / str(season) / "shots" / REF


def fetch(url):
    response = requests.get(url, timeout=(8, 30))
    response.raise_for_status()
    return response


def ingest(snapshot):
    require(snapshot["season"] == 2026, "Pinned source only covers 2026/27")
    commit = fetch(f"https://api.github.com/repos/{REPO}/commits/{REF}").json()
    require(commit["sha"] == REF, "Revision mismatch")
    published = commit["commit"]["committer"]["date"]
    require(
        datetime.fromisoformat(published)
        <= datetime.fromisoformat(snapshot["captured"]),
        "Shot source newer than snapshot",
    )
    for gw in range(max(1, snapshot["gw"] - 8), snapshot["gw"]):
        result_path = DATA / "raw" / "2026" / "results" / f"{gw}.json"
        if not result_path.exists():
            continue
        source = f"https://raw.githubusercontent.com/{REPO}/{REF}/data/2026-2027/By Tournament/Premier League/GW{gw}"
        folder = directory(2026) / str(gw)
        tables = []
        for name in ("playermatchstats.csv", "shots.csv"):
            path = folder / name
            if not path.exists():
                response = fetch(source + "/" + name)
                save(path, response.content.decode("utf-8-sig"))
            with path.open() as stream:
                tables.append(list(csv.DictReader(stream)))
        results = index(read(result_path)["players"])
        verified = join(results, *tables)
        overlay = dict(
            source=source,
            published=published,
            raw_hash=digest(tables),
            results_hash=digest(results),
            verified=verified,
        )
        save(folder / "verified.json", overlay)
        active = {str(i) for i, r in results.items() if r["stats"]["minutes"] > 0}
        print(
            "GW",
            gw,
            len(active & verified.keys()),
            "/",
            len(active),
            "played IDs matched",
        )


def enrich(snapshot, gw, results):
    path = directory(snapshot["season"]) / str(gw) / "verified.json"
    if not path.exists():
        return
    data = read(path)
    if datetime.fromisoformat(data["published"]) > datetime.fromisoformat(
        snapshot["captured"]
    ):
        return
    require(
        data["results_hash"] == digest(results),
        "Rebuild shot joins after a results change",
    )
    for key, row in data["verified"].items():
        player = results[int(key)]
        require(
            player["explain"][0]["fixture"] == row["fixture"], "Shot fixture mismatch"
        )
        player["stats"]["non_penalty_expected_goals"] = row["xg"]


if __name__ == "__main__":
    ingest(load(latest()))
