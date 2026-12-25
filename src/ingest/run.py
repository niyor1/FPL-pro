"""Immutable raw captures, verified projections of the data, and dated replay."""

import argparse
import gzip
import json
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.core import CFG, DATA, digest, index, now, read, require, save


def fetch(url):
    with requests.Session() as s:
        s.mount(
            "https://",
            HTTPAdapter(
                max_retries=Retry(
                    total=3,
                    backoff_factor=1,
                    status_forcelist=[429, 500, 502, 503, 504],
                )
            ),
        )
        r = s.get(url, timeout=(8, 30))
        r.raise_for_status()
        return (
            json.loads(gzip.decompress(r.content))
            if r.content.startswith(b"\x1f\x8b")
            else r.json()
        )


def stamp(t):
    return t.strftime("%Y-%m-%dT%H%M%SZ")


def normalise(boot, fixtures, t, source):
    teams = index(boot["teams"])
    events = index(boot["events"])
    players = index(boot["elements"])
    index(fixtures)
    upcoming = [e for e in events.values() if e["is_next"]]
    require(len(upcoming) == 1, "No unique upcoming gameweek")
    gw = upcoming[0]["id"]
    deadline = upcoming[0]["deadline_time"]
    require(t < datetime.fromisoformat(deadline), "Capture after deadline")
    season = int(events[1]["deadline_time"][:4])
    for p in players.values():
        require(
            p["team"] in teams
            and p["element_type"] in range(1, 5)
            and type(p["now_cost"]) is int
            and p["now_cost"] > 0,
            "Invalid player",
        )
        for field in ("expected_goals", "expected_assists", "form"):
            require(
                p.get(field) is not None and math.isfinite(float(p[field])),
                f"Missing or invalid {field}",
            )
        require(
            p.get("minutes", -1) >= 0 and type(p.get("total_points")) is int,
            "Missing player performance",
        )
        if p.get("ep_next") is not None:
            require(math.isfinite(float(p["ep_next"])), "Invalid expected points")
    for f in fixtures:
        require(
            f["team_h"] in teams
            and f["team_a"] in teams
            and f["team_h"] != f["team_a"],
            "Invalid fixture",
        )
        require(f["event"] is None or f["event"] in events, "Invalid gameweek")
        require(
            not (f["event"] and f["event"] >= gw and f["started"]),
            "Future fixture already started",
        )
    keys = "id code web_name team element_type now_cost status chance_of_playing_next_round minutes starts total_points form ep_next expected_goals expected_assists goals_scored assists clean_sheets points_per_game can_select news penalties_order direct_freekicks_order corners_and_indirect_freekicks_order defensive_contribution expected_goals_conceded".split()
    fkeys = "id team_h team_a team_h_difficulty team_a_difficulty event finished kickoff_time".split()
    return dict(
        season=season,
        gw=gw,
        deadline=deadline,
        captured=t.isoformat(),
        source=source,
        raw_sha256=digest([boot, fixtures]),
        teams={str(i): v["short_name"] for i, v in teams.items()},
        players=[{k: p.get(k) for k in keys} for p in players.values()],
        fixtures=[{k: f.get(k) for k in fkeys} for f in fixtures],
    )


def capture(boot, fixtures, t, source):
    snap = normalise(boot, fixtures, t, source)
    key = f"{snap['season']}/gw{snap['gw']:02d}-{stamp(t)}"
    raw = DATA / "raw" / key
    path = DATA / "processed" / (key + ".json")
    if path.exists():
        require(read(path) == snap, "Snapshot collision")
        return path
    save(raw / "bootstrap-static.json", boot)
    save(raw / "fixtures.json", fixtures)
    save(path, snap)
    print(path, len(snap["players"]), "players", flush=True)
    return path


def load(path):
    snap = read(path)
    require(
        datetime.fromisoformat(snap["captured"])
        < datetime.fromisoformat(snap["deadline"]),
        "Late snapshot",
    )
    return snap


def history(season):
    paths = {}
    for path in sorted((DATA / "processed" / str(season)).glob("gw*.json")):
        paths[int(path.name[2:4])] = path
    return paths


def latest():
    paths = sorted((DATA / "processed").glob("*/gw*.json"))
    require(paths, "Run python -m src.ingest.run first")
    return paths[-1]


def fresh_snapshot():
    files = sorted((DATA / "processed").glob("*/gw*.json"))
    if files:
        s = load(files[-1])
        clock = now()
        left = (datetime.fromisoformat(s["deadline"]) - clock).total_seconds()
        age = (clock - datetime.fromisoformat(s["captured"])).total_seconds()
        if left > 0 and age < (900 if left <= 3600 else 21600):
            return s


def capture_live(boot):
    fixtures = fetch(CFG["api"] + "/fixtures/")
    return capture(boot, fixtures, now(), CFG["api"])


def live(due=False):
    if not due:
        return capture_live(fetch(CFG["api"] + "/bootstrap-static/"))

    from src.backtesting import league

    recent = fresh_snapshot()
    if recent and not league.scheduled_leagues(recent["season"]):
        return
    boot = fetch(CFG["api"] + "/bootstrap-static/")
    season = int(boot["events"][0]["deadline_time"][:4])
    jobs = league.scheduled_leagues(season)
    try:
        upcoming = [e for e in boot["events"] if e["is_next"]]
        if not upcoming:
            return
        if (
            recent
            and len(upcoming) == 1
            and recent["season"] == season
            and recent["gw"] == upcoming[0]["id"]
            and recent["deadline"] == upcoming[0]["deadline_time"]
        ):
            for schedule, _ in jobs:
                schedule(recent)
            return
        path = capture_live(boot)
        for schedule, _ in jobs:
            schedule(load(path))
        return path
    finally:
        # Final results remain available even when the next capture or freeze fails.
        if jobs:
            outcomes(season, boot=boot)
            for _, report in jobs:
                report(season)


def archive():
    repo = "eicyer/fpl-snapshots"
    ref = CFG["archive"]
    tree = fetch(f"https://api.github.com/repos/{repo}/git/trees/{ref}?recursive=1")
    paths = {item["path"] for item in tree["tree"]}
    base = f"https://raw.githubusercontent.com/{repo}/{ref}/raw"
    times = {
        datetime.strptime(p.split("/")[1], "%Y-%m-%dT%H%M%SZ").replace(
            tzinfo=timezone.utc
        )
        for p in paths
        if p.endswith("/bootstrap-static.json.gz")
        and p.replace("bootstrap-static", "fixtures") in paths
    }

    def get(t, name):
        return fetch(f"{base}/{stamp(t)}/{name}.json.gz")

    events = get(max(times), "bootstrap-static")["events"]

    def replay(e):
        deadline = datetime.fromisoformat(e["deadline_time"])
        if not min(times) < deadline or (deadline > max(times) and not e["is_next"]):
            return
        t = max(x for x in times if x < deadline)
        boot = get(t, "bootstrap-static")
        require(
            any(
                x["is_next"] and x["deadline_time"] == e["deadline_time"]
                for x in boot["events"]
            ),
            "Rescheduled deadline",
        )
        capture(boot, get(t, "fixtures"), t, base)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(replay, events))


def outcomes(season, *, boot=None):
    if boot is None:
        boot = fetch(CFG["api"] + "/bootstrap-static/")
    require(
        int(boot["events"][0]["deadline_time"][:4]) == season,
        "Live season differs from requested season",
    )
    for e in boot["events"]:
        path = DATA / "raw" / str(season) / "results" / f"{e['id']}.json"
        if e["data_checked"] and e["finished"] and not path.exists():
            result = fetch(f"{CFG['api']}/event/{e['id']}/live/")["elements"]
            index(result)
            save(path, dict(captured=now().isoformat(), players=result))
            print("Final GW", e["id"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", choices=["live", "due", "archive", "results"], default="live", nargs="?"
    )
    parser.add_argument("--season", type=int, default=2026)
    args = parser.parse_args()
    if args.mode == "archive":
        archive()
    elif args.mode == "results":
        outcomes(args.season)
    else:
        live(args.mode == "due")
