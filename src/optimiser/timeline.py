"""Compare rolling plans conditional on fixed fixture projections and a chosen chip."""

import argparse
from pathlib import Path
from random import Random

from src.backtesting.decisions import lineup
from src.core import index, read, require
from src.forecast.model import project
from src.generation.scenarios import sample
from src.ingest.run import latest, load
from src.optimiser.plan import DECAY, FT_VALUE, check_strategy, solve
from src.optimiser.rules import check_move, validate

CHIPS = ("wildcard", "freehit", "bench", "triple")


def chip_state(squad, start):
    """Dated entries survive a half reset. Undated flags apply at their saved GW."""
    history = squad.get("chip_history", [])
    taken = squad.get("used_this_half", [])
    saved = squad.get("chips_as_of", start)
    require(type(saved) is int and 1 <= saved <= start, "Invalid chip reference week")
    require(
        isinstance(taken, list) and all(c in CHIPS for c in taken),
        "Invalid used chips",
    )
    require(isinstance(history, list), "Invalid chip history")
    if squad.get("last_chip") == "freehit":
        last = dict(gw=saved - 1, chip="freehit")
        if not any(
            isinstance(r, dict)
            and r.get("gw") == saved - 1
            and r.get("chip") == "freehit"
            for r in history
        ):
            history = [*history, last]
    weeks = set()
    used = set()
    free_hits = set()
    for row in history:
        require(
            isinstance(row, dict)
            and row.get("chip") in CHIPS
            and type(row.get("gw")) is int
            and 1 <= row["gw"] < start,
            "Invalid chip history",
        )
        chip, gw = row["chip"], row["gw"]
        key = (chip, gw <= 19)
        require(gw not in weeks and key not in used, "Duplicate chip history")
        weeks.add(gw)
        used.add(key)
        if chip == "freehit":
            require(gw > 1, "No Free Hit in GW1")
            free_hits.add(gw)
    require(
        not any(gw + 1 in free_hits for gw in free_hits), "No consecutive Free Hits"
    )
    used.update((c, saved <= 19) for c in taken)
    return {c for c, first in used if first == (start <= 19)}, start - 1 in free_hits


def timeline(
    snapshot,
    squad,
    horizon=4,
    limit=1,
    chip=None,
    chip_gw=None,
    stress=False,
    joint=False,
    *,
    ft_value=0.0,
    decay=1.0,
    planner=None,
):
    """Plan transfers week by week.

    planner: "rolling" re-solves one move set per week (the original method), "joint"
    solves all weeks in one MILP over a pruned pool, and "best" runs both and keeps the
    better. Default: "best" with joint=True, otherwise "rolling".
    """
    neutral = check_strategy(ft_value, decay)
    planner = planner or ("best" if joint else "rolling")
    require(planner in ("rolling", "joint", "best"), "Unknown planner")
    require(type(horizon) is int and 1 <= horizon <= 8, "Select 1–8 weeks")
    require(type(limit) is int and 1 <= limit <= 5, "Select 1–5 moves per week")
    require(
        squad.get("season", snapshot["season"]) == snapshot["season"],
        "Squad season mismatch",
    )
    require(type(stress) is bool, "Invalid price scenario")
    players = index(snapshot["players"])
    validate(players, squad)
    start = snapshot["gw"]
    weeks = range(start, start + horizon)
    taken, previous_free = chip_state(squad, start)
    require(chip is None or chip in CHIPS, "Unknown chip")
    require(type(joint) is bool, "Invalid joint option")
    if chip:
        require(
            snapshot["season"] == 2026 and type(chip_gw) is int and chip_gw in weeks,
            "Select a chip week in the 2026/27 window",
        )
        require(chip != "freehit" or chip_gw > 1, "No Free Hit in GW1")
        require(
            chip != "freehit" or chip_gw != start or not previous_free,
            "No consecutive Free Hits",
        )
        if (start <= 19) == (chip_gw <= 19):
            require(chip not in taken, "Chip already used in this half")
    chips = {chip_gw: chip} if chip else {}
    weekly = project(snapshot, horizon)
    # Stress only the cost to buy. Future selling values of today's squad stay fixed.
    future = {
        i: p | dict(now_cost=p["now_cost"] + int(stress)) for i, p in players.items()
    }
    cache = {}

    def simulate(delay):
        current = squad
        steps = []
        for gw in weeks:
            prices = players if gw == start else future
            active = chips.get(gw)
            unlimited = active in ("freehit", "wildcard")
            cap = 15 if unlimited else (0 if delay and gw == start else limit)
            end = (
                gw + 1
                if active == "freehit"
                else next(
                    (g for g in weeks if g > gw and chips.get(g) == "wildcard"),
                    weeks.stop,
                )
            )
            target = [g for g in range(gw, end) if g == gw or chips.get(g) != "freehit"]
            key = (
                gw,
                cap,
                current["bank"],
                current["free_transfers"],
                tuple(sorted(validate(prices, current).items())),
            )
            if key not in cache:
                if cap:
                    remaining = {
                        i: {g: row[g] for g in target} for i, row in weekly.items()
                    }
                    plan = solve(
                        prices,
                        current,
                        remaining,
                        cap,
                        chips=chips,
                        ft_value=ft_value,
                        decay=decay,
                    )
                    cache[key] = (plan["outs"], plan["ins"])
                else:
                    cache[key] = ([], [])
            outs, ins = cache[key]
            bank, hit = check_move(prices, current, outs, ins)
            picks = [p for p in current["picks"] if p["id"] not in outs] + [
                dict(id=i, selling_price=prices[i]["now_cost"]) for i in ins
            ]
            ids = {p["id"] for p in picks}
            line = lineup(prices, ids, weekly, gw)
            if unlimited:
                hit = 0
            net = line["projected"] - hit
            if active == "bench":
                net += sum(weekly[i][gw] for i in ids - set(line["xi"]))
            if active == "triple":
                net += weekly[line["captain"]][gw]
            ft = current["free_transfers"]
            following = ft if unlimited else min(5, max(0, ft - len(ins)) + 1)
            if active != "freehit":
                current = dict(bank=bank, free_transfers=following, picks=picks)
            steps.append(
                dict(
                    **line,
                    chip=active,
                    outs=outs,
                    ins=ins,
                    hit=hit,
                    net=round(net, 3),
                    bank=bank,
                    bank_next=current["bank"],
                    free=ft,
                    free_next=following,
                )
            )
        return dict(
            delay=delay, weeks=steps, net=round(sum(w["net"] for w in steps), 3)
        )

    plans = []
    if planner != "joint":
        plans.append(simulate(False))
        if chips.get(start) not in ("freehit", "wildcard"):
            plans.append(simulate(True))
    hold = sum(
        lineup(players, validate(players, squad), weekly, gw)["projected"]
        for gw in weeks
    )
    candidate = None
    if planner != "rolling":
        from src.optimiser.joint import optimise

        candidate = optimise(
            players, squad, weekly, limit, chips, stress, ft_value=ft_value, decay=decay
        )

    def score(p):
        # Choose between plans on the objective the solvers use.
        if neutral:
            return p["net"]
        weeks = p["weeks"]
        points = sum(
            decay**t * (w["net"] + w["hit"]) - w["hit"] for t, w in enumerate(weeks)
        )
        return points + ft_value * weeks[-1]["free_next"]

    winner = max(
        plans + ([candidate] if candidate else []),
        key=lambda p: (score(p), -sum(len(w["ins"]) for w in p["weeks"])),
    )
    return dict(
        plan=winner,
        joint=candidate,
        selected="joint" if winner is candidate else "rolling",
        hold=round(hold, 3),
        gain=round(winner["net"] - hold, 3),
        stress=stress,
        totals=[p["net"] for p in plans] or [candidate["net"]],
        strategy=dict(ft_value=ft_value, decay=decay),
        planner=planner,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--squad", type=Path)
    parser.add_argument("--horizon", type=int, default=4)
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--chip", choices=["bench", "triple", "freehit", "wildcard"])
    parser.add_argument("--chip-gw", type=int)
    parser.add_argument("--stress", action="store_true")
    parser.add_argument("--joint", action="store_true")
    parser.add_argument("--planner", choices=["rolling", "joint", "best"])
    parser.add_argument("--ft-value", type=float, default=FT_VALUE)
    parser.add_argument("--decay", type=float, default=DECAY)
    args = parser.parse_args()
    snapshot = load(latest())
    players = index(snapshot["players"])
    squad = read(args.squad) if args.squad else sample(players, Random(44), 3)[0]
    result = timeline(
        snapshot,
        squad,
        args.horizon,
        args.limit,
        args.chip,
        args.chip_gw,
        args.stress,
        args.joint,
        ft_value=args.ft_value,
        decay=args.decay,
        planner=args.planner,
    )
    for w in result["plan"]["weeks"]:
        print(
            "GW",
            w["gw"],
            w["chip"] or "",
            w["outs"],
            "→",
            w["ins"],
            "C",
            w["captain"],
            "FT",
            w["free"],
            "→",
            w["free_next"],
            "hit",
            w["hit"],
            "bank next",
            w["bank_next"] / 10,
            "net",
            w["net"],
        )
    print(
        "Compared plans", result["totals"], "gain vs hold without chips", result["gain"]
    )
