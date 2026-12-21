"""Public, last-deadline team import. No authentication, manager metadata or writes."""

from datetime import datetime

from src.core import CFG, index, now, require
from src.ingest.run import fetch
from src.optimiser.rules import validate


def public_team(snapshot, entry):
    require(type(entry) is int and 0 < entry < 10**10, "Enter a numeric FPL team ID")
    gw = snapshot["gw"] - 1
    require(
        gw > 0 and datetime.fromisoformat(snapshot["deadline"]) > now(),
        "Import requires an upcoming deadline and previous public picks",
    )
    current = fetch(CFG["api"] + "/bootstrap-static/")
    require(
        any(
            e["is_next"] and e["deadline_time"] == snapshot["deadline"]
            for e in current["events"]
        ),
        "Refresh the snapshot before importing",
    )
    data = fetch(f"{CFG['api']}/entry/{entry}/event/{gw}/picks/")
    require(data["entry_history"]["event"] == gw, "Unexpected picks gameweek")
    require(
        data.get("active_chip") != "freehit",
        "Last week was a Free Hit. Load the restored squad manually.",
    )
    players = index(snapshot["players"])
    ids = [r["element"] for r in data["picks"]]
    require(all(i in players for i in ids), "Missing player. Refresh the snapshot.")
    picks = [dict(id=i, selling_price=players[i]["now_cost"]) for i in ids]
    chip = {"3xc": "triple", "bboost": "bench", "wildcard": "wildcard"}.get(
        data.get("active_chip")
    )
    team = dict(
        season=snapshot["season"],
        picks=picks,
        bank=data["entry_history"]["bank"],
        free_transfers=None,
        source_gw=gw,
        chip_history=[dict(gw=gw, chip=chip)] if chip else [],
    )
    validate(players, team | {"free_transfers": 0})
    return team
