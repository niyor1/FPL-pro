"""Legality is independent of projected points. Every money amount is in tenths."""

from collections import Counter

from src.core import require

QUOTAS = {1: 2, 2: 5, 3: 5, 4: 3}
MINIMUM = {1: 1, 2: 3, 3: 2, 4: 1}
MAXIMUM = {1: 1, 2: 5, 3: 5, 4: 3}


def integer(n):
    return type(n) is int and n >= 0


def validate(players, squad):
    picks = squad["picks"]
    require(
        integer(squad["bank"])
        and integer(squad["free_transfers"])
        and squad["free_transfers"] <= 5,
        "Invalid bank or free transfers",
    )
    require(len(picks) == 15, "Squad must have 15 players")
    owned = {}
    for item in picks:
        pid = item["id"]
        require(
            integer(pid) and pid in players and pid not in owned,
            "Unknown or duplicate player",
        )
        cost = item["selling_price"]
        require(
            integer(cost) and 0 < cost <= players[pid]["now_cost"],
            "Invalid selling price",
        )
        owned[pid] = cost
    require(
        Counter(players[i]["element_type"] for i in owned) == QUOTAS,
        "Invalid squad positions",
    )
    require(
        max(club_counts(players, owned).values()) <= 3,
        "Starting squad exceeds the three-player club limit",
    )
    return owned


def club_counts(players, ids):
    return Counter(players[i]["team"] for i in ids)


def available(p):
    return p["status"] == "a" and p.get("can_select") is not False


def check_move(players, squad, outs, ins):
    owned = validate(players, squad)
    require(all(integer(pid) for pid in [*outs, *ins]), "Invalid transfer ID")
    require(
        len(outs) == len(ins) == len(set(outs)) == len(set(ins)),
        "Duplicate or unbalanced transfers",
    )
    require(set(outs) <= owned.keys(), "Outgoing player not owned")
    require(
        set(ins) <= players.keys() - owned.keys(), "Incoming player missing or owned"
    )
    require(all(available(players[i]) for i in ins), "Unavailable player")
    final = (owned.keys() - set(outs)) | set(ins)
    require(
        Counter(players[i]["element_type"] for i in final) == QUOTAS,
        "Position mismatch",
    )
    require(max(club_counts(players, final).values()) <= 3, "Club limit exceeded")
    bank = (
        squad["bank"]
        + sum(owned[i] for i in outs)
        - sum(players[i]["now_cost"] for i in ins)
    )
    require(bank >= 0, "Insufficient funds")
    return bank, 4 * max(0, len(ins) - squad["free_transfers"])


def rank(players, squad, out, score):
    owned = validate(players, squad)
    require(integer(out) and out in owned, "Select an owned player to sell")
    counts = club_counts(players, owned.keys() - {out})
    budget = squad["bank"] + owned[out]
    rows = []
    rejected = Counter()
    for i, p in players.items():
        if p["element_type"] != players[out]["element_type"]:
            continue
        if i in owned:
            reason = "owned"
        elif not available(p):
            reason = "unavailable"
        elif p["now_cost"] > budget:
            reason = "over budget"
        elif counts[p["team"]] >= 3 or max(counts.values()) > 3:
            reason = "club limit"
        else:
            rows.append(
                dict(
                    id=i,
                    bank_after=budget - p["now_cost"],
                    club_count=counts[p["team"]] + 1,
                    score=score[i],
                )
            )
            continue
        rejected[reason] += 1
    rows.sort(
        key=lambda r: (
            -r["score"],
            -float(players[r["id"]]["form"] or 0),
            -r["bank_after"],
            r["id"],
        )
    )
    return rows, dict(rejected)
