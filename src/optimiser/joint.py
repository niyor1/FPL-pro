"""Joint squad, transfer, XI and captain optimisation over a disclosed candidate pool."""

import pulp as lp

from src.backtesting.decisions import lineup
from src.core import require
from src.optimiser.plan import check_strategy
from src.optimiser.rules import (
    MAXIMUM,
    MINIMUM,
    QUOTAS,
    available,
    check_move,
    validate,
)


def candidates(players, owned, weekly, weeks, decay=1.0):
    """Owned players plus, per position, the 3 cheapest, the 8 best over the window and
    the 3 best in each of the first four weeks. Matched the full-pool optimum in review
    tests (12/12 squads, 3 weeks). Later weeks enter through the decayed window total."""
    pool = set(owned)
    for pos in QUOTAS:
        ids = [
            i for i, p in players.items() if p["element_type"] == pos and available(p)
        ]

        def window(i):
            return sum(decay**t * weekly[i][g] for t, g in enumerate(weeks))

        pool.update(sorted(ids, key=lambda i: (players[i]["now_cost"], i))[:3])
        pool.update(sorted(ids, key=lambda i: (-window(i), i))[:8])
        for g in weeks[:4]:
            pool.update(sorted(ids, key=lambda i: (-weekly[i][g], i))[:3])
    return sorted(pool)


def optimise(
    players,
    squad,
    weekly,
    limit,
    chips,
    stress=False,
    *,
    ft_value=0.0,
    decay=1.0,
    time_limit=12,
):
    neutral = check_strategy(ft_value, decay)
    owned = validate(players, squad)
    weeks = sorted(weekly[next(iter(owned))])
    require(1 <= len(weeks) <= 8, "Joint planning supports one to eight deadlines")
    pool = candidates(players, owned, weekly, weeks, decay)
    model = lp.LpProblem("joint", lp.LpMaximize)
    prev = {i: int(i in owned) for i in pool}
    bank = squad["bank"]
    ft = squad["free_transfers"]
    # Track discounted lots. A sale ends the discount even if later repurchased.
    original = {i: 1 for i in owned}
    cheap = prev.copy()
    value = lp.LpAffineExpression()
    # Decayed points and the value of transfers left at the end steer the choice.
    # Hits are certain costs, so they are not discounted. Reported totals stay undiscounted.
    scored = lp.LpAffineExpression()
    chosen = {}
    for t, g in enumerate(weeks):
        chip = chips.get(g)
        unlimited = chip in ("freehit", "wildcard")
        cap = 15 if unlimited else limit
        price = {i: players[i]["now_cost"] + int(stress and t > 0) for i in pool}

        def binary(name, ids=pool):
            return lp.LpVariable.dicts(f"{name}_{g}", ids, cat="Binary")

        x, buy, sell, xi, captain = map(binary, ("owned", "buy", "sell", "xi", "cap"))
        kept = binary("original", owned)
        first = binary("first")
        for i in pool:
            model += x[i] == prev[i] + buy[i] - sell[i]
            model += sell[i] <= prev[i]
            model += buy[i] <= 1 - prev[i]
            if not available(players[i]):
                model += buy[i] == 0
            model += captain[i] <= xi[i]
            model += xi[i] <= x[i]
            if i in owned:
                model += kept[i] <= original[i]
                model += kept[i] <= x[i]
                model += kept[i] >= original[i] - sell[i]
            if t == 0:
                model += first[i] == x[i]
            else:
                model += first[i] <= cheap[i]
                model += first[i] <= x[i]
                model += first[i] >= cheap[i] - sell[i]
        for pos, n in QUOTAS.items():
            ids = [i for i in pool if players[i]["element_type"] == pos]
            model += lp.lpSum(x[i] for i in ids) == n
            starters = lp.lpSum(xi[i] for i in ids)
            model += starters >= MINIMUM[pos]
            model += starters <= MAXIMUM[pos]
        for team in {players[i]["team"] for i in pool}:
            model += lp.lpSum(x[i] for i in pool if players[i]["team"] == team) <= 3
        model += lp.lpSum(xi.values()) == 11
        model += lp.lpSum(captain.values()) == 1
        cash = bank + lp.lpSum(price[i] * (sell[i] - buy[i]) for i in pool)
        cash -= lp.lpSum(
            (players[i]["now_cost"] - owned[i]) * (original[i] - kept[i]) for i in owned
        )
        if stress and t:
            cash -= lp.lpSum(cheap[i] - first[i] for i in pool)
        model += cash >= 0
        count = lp.lpSum(buy.values())
        model += count <= cap
        hits = 0
        if not unlimited:
            # Enumerate the legal free-transfer transitions, including zero and the five-transfer cap.
            states = binary("state", [(f, n) for f in range(6) for n in range(cap + 1)])
            model += lp.lpSum(states.values()) == 1
            model += lp.lpSum(f * v for (f, n), v in states.items()) == ft
            model += lp.lpSum(n * v for (f, n), v in states.items()) == count
            hits = lp.lpSum(4 * max(0, n - f) * v for (f, n), v in states.items())
            ft = lp.lpSum(min(5, max(0, f - n) + 1) * v for (f, n), v in states.items())
        if chip != "freehit":
            prev, bank, original, cheap = x, cash, kept, first
        starters = x if chip == "bench" else xi
        points = lp.lpSum(
            weekly[i][g] * (starters[i] + (2 if chip == "triple" else 1) * captain[i])
            for i in pool
        )
        value += points - hits - 0.00001 * count
        scored += decay**t * points - hits - 0.00001 * count
        chosen[g] = x
    model += value if neutral else scored + ft_value * ft
    status = model.solve(
        lp.HiGHS(msg=False, threads=1, gapRel=0, gapAbs=0, timeLimit=time_limit)
    )
    # On the time limit, keep the best plan found and report that it is unproven.
    optimal = model.sol_status == lp.LpSolutionOptimal
    require(
        status == lp.LpStatusOptimal
        and (optimal or model.sol_status == lp.LpSolutionIntegerFeasible),
        "Joint solver found no plan in time. Shorten the horizon.",
    )
    gap = 0.0 if optimal else mip_gap(model)
    state = squad
    steps = []
    for t, g in enumerate(weeks):
        prices = (
            players
            if not stress or not t
            else {i: p | dict(now_cost=p["now_cost"] + 1) for i, p in players.items()}
        )
        before = set(validate(prices, state))
        ids = {i for i, v in chosen[g].items() if v.value() > 0.5}
        outs, ins = sorted(before - ids), sorted(ids - before)
        bank, hit = check_move(prices, state, outs, ins)
        line = lineup(prices, ids, weekly, g)
        chip = chips.get(g)
        unlimited = chip in ("freehit", "wildcard")
        if unlimited:
            hit = 0
        free = state["free_transfers"]
        following = free if unlimited else min(5, max(0, free - len(ins)) + 1)
        if chip != "freehit":
            picks = [p for p in state["picks"] if p["id"] in ids] + [
                dict(id=i, selling_price=prices[i]["now_cost"]) for i in ins
            ]
            state = dict(picks=picks, bank=bank, free_transfers=following)
        net = line["projected"] - hit
        if chip == "bench":
            net += sum(weekly[i][g] for i in ids - set(line["xi"]))
        if chip == "triple":
            net += weekly[line["captain"]][g]
        steps.append(
            dict(
                **line,
                chip=chip,
                outs=outs,
                ins=ins,
                hit=hit,
                net=round(net, 3),
                bank=bank,
                bank_next=state["bank"],
                free=free,
                free_next=following,
            )
        )
    net = round(sum(w["net"] for w in steps), 3)
    # The replay re-picks each week's best XI and captain for the chosen squads. That
    # matches a proven optimum exactly, and can only improve an interrupted incumbent.
    modelled = lp.value(value) or 0
    require(
        abs(net - modelled) < 0.001 if optimal else net > modelled - 0.001,
        "Replayed plan disagrees with optimiser",
    )
    return dict(weeks=steps, net=net, candidates=len(pool), optimal=optimal, gap=gap)


def mip_gap(model):
    """Relative gap between the incumbent and the best bound, if HiGHS reports it."""
    try:
        return round(float(model.solverModel.getInfo().mip_gap), 4)
    except (AttributeError, TypeError, ValueError):
        return None
