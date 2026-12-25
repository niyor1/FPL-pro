"""Read saved public scores and local simulated squads without importing training tools."""

import json
import re
import sqlite3
from contextlib import closing

from src.core import OUT, ROOT, digest, read, require

REPORT = ROOT / "docs/phase2.json"
LOCAL = OUT / "phase2"
FORWARD = OUT / "horizon/forward.json"


def summary(demo):
    report = read(REPORT)
    data = dict(methods=report["methods"], weights=report["weights"], demo=demo)
    for year in ("2025", "2026"):
        block = report[year]
        data[year] = {
            k: block[k]
            for k in ("weeks", "weekly", "active", "top_five", "standings", "paired")
        }
        data[year]["detail"] = not demo and (LOCAL / f"{year}.json").exists()
    data["horizon"] = read(ROOT / "docs/horizon.json")
    if not demo and FORWARD.is_file():
        saved = read(FORWARD)
        data["forward"] = {
            k: saved[k]
            for k in (
                "season",
                "enabled",
                "decisions",
                "scored",
                "pending",
                "missed",
                "standings",
                "paired",
            )
            if k in saved
        }
    return data


def latest(snapshot):
    path = LOCAL / "latest.json"
    require(path.is_file(), "Generate rankings with python -m src.forecast.phase2")
    data = read(path)
    require(
        data["snapshot"] == snapshot["raw_sha256"]
        and data["gw"] == snapshot["gw"]
        and data["season"] == snapshot["season"]
        and data["report"] == digest(read(REPORT)),
        "Rankings do not match this capture. Run python -m src.forecast.phase2 and restart the server.",
    )
    return data


def choice(line, names):
    def label(i):
        return names.get(str(i), f"#{i}")

    return dict(
        captain=label(line["captain"]),
        xi=[label(i) for i in line["xi"]],
        ins=[label(i) for i in line["ins"]],
        outs=[label(i) for i in line["outs"]],
        hit=line["hit"],
        net=line.get("net"),
        projected=line["projected"],
        bank=line["bank"],
    )


def replay(year, g):
    report = read(REPORT)
    block = report[year]
    require(g in block["weeks"], "Unknown replay week")
    data = read(LOCAL / f"{year}.json")
    require(
        digest(data) == block["detail"],
        "Replay details do not match the published scores",
    )
    j = block["weeks"].index(g)
    names = data["names"]
    squads = [
        {m: choice(lines[j], names) for m, lines in run.items()} for run in data["runs"]
    ]
    players = [dict(name=names[str(r["id"])], **r) for r in data["forecasts"][str(g)]]
    return dict(players=players, squads=squads)


def forward(g, snapshot):
    """Read only a published synthetic decision. Never serve other ledger tables."""
    report = read(FORWARD)
    require(snapshot["season"] == report["season"], "Different forward season")
    saved = {r["gw"]: r["digest"] for r in report["decisions"]}
    require(g in saved, "No frozen decision")
    path = OUT / "history.sqlite3"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute(
            "SELECT record FROM horizon WHERE season=? AND gw=?", (report["season"], g)
        ).fetchone()
    require(row is not None, "Missing forward decision")
    record = json.loads(row[0])
    require(digest(record) == saved[g], "Forward decision changed")
    names = {str(p["id"]): p["web_name"] for p in snapshot["players"]}
    return dict(
        squads=[
            {m: choice(v["line"], names) for m, v in squad.items()}
            for squad in record["squads"]
        ]
    )


def route(path, snapshot):
    demo = snapshot.get("source") == "demo"
    if path == "/analytics/data":
        return summary(demo)
    require(not demo, "Local forecasts are unavailable in demo mode.")
    if path == "/analytics/players":
        return latest(snapshot)
    match = re.fullmatch(
        r"/analytics/replay/(2025|2026|forward)/([1-9]|[12][0-9]|3[0-8])", path
    )
    require(match, "Unknown analytics request")
    year, g = match.groups()
    if year == "forward":
        return forward(int(g), snapshot)
    return replay(year, int(g))
