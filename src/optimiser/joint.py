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


class NoFeasiblePlan(ValueError):
    """The solver stopped before finding a feasible plan."""


def chip_flags(model, options):
    """One chip per week, one use of each chip per half, no adjacent Free Hits."""
    flags = {}
    for g, costs in sorted(options.items()):
        flags[g] = lp.LpVariable.dicts(f"chip_{g}", list(costs), cat="Binary")
        model += lp.lpSum(flags[g].values()) <= 1
        if "freehit" in costs and "freehit" in flags.get(g - 1, {}):
            model += flags[g]["freehit"] + flags[g - 1]["freehit"] <= 1
    for first_half in (True, False):
        half = [row for g, row in flags.items() if (g <= 19) == first_half]
        for name in sorted({name for row in half for name in row}):
            model += lp.lpSum(row.get(name, 0) for row in half) <= 1
    return flags


def restore(model, freehit, before, after, name):
    """Carry the pre-week state forward only when Free Hit is selected."""
    result = lp.LpVariable(name, 0, 1)
    model += result - before <= 1 - freehit
    model += before - result <= 1 - freehit
    model += result - after <= freehit
    model += after - result <= freehit
    return result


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
    chip_options=None,
):
    neutral = check_strategy(ft_value, decay)
    owned = validate(players, squad)
    weeks = sorted(weekly[next(iter(owned))])
    require(1 <= len(weeks) <= 8, "Joint planning supports one to eight deadlines")
    pool = candidates(players, owned, weekly, weeks, decay)
    model = lp.LpProblem("joint", lp.LpMaximize)
    flags = chip_flags(model, chip_options) if chip_options else {}
    prev = {i: int(i in owned) for i in pool}
    budget = squad["bank"] + sum(owned.values())
    ft = squad["free_transfers"]
    # Track discounted lots. A sale ends the discount even if later repurchased.
    original = {i: 1 for i in owned if players[i]["now_cost"] != owned[i]}
    cheap = prev.copy()
    value = lp.LpAffineExpression()
    # Decayed points and the value of transfers left at the end steer the choice.
    # Hits are certain costs, so they are not discounted. Reported totals stay undiscounted.
    scored = lp.LpAffineExpression()
    chosen = {}
    for t, g in enumerate(weeks):
        chip = chips.get(g)
        choices = flags.get(g, {})
        reset = choices.get("wildcard", 0) + choices.get("freehit", 0)
        unlimited = chip in ("freehit", "wildcard")
        cap = 15 if unlimited else limit
        price = {i: players[i]["now_cost"] + int(stress and t > 0) for i in pool}

        def binary(name, ids=pool):
            return lp.LpVariable.dicts(f"{name}_{g}", ids, cat="Binary")

        x, buy, sell, xi, captain = map(binary, ("owned", "buy", "sell", "xi", "cap"))
        kept = binary("original", original)
        first = binary("first") if stress else {}
        for i in pool:
            model += x[i] == prev[i] + buy[i] - sell[i]
            model += sell[i] <= prev[i]
            model += buy[i] <= 1 - prev[i]
            if not available(players[i]):
                model += buy[i] == 0
            model += captain[i] <= xi[i]
            model += xi[i] <= x[i]
            if i in original:
                model += kept[i] <= original[i]
                model += kept[i] <= x[i]
                model += kept[i] >= original[i] - sell[i]
            if not stress:
                continue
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
        # Bank plus resale values stays constant. Repurchases lose the old
        # discount. A price rise applies only to newly acquired players.
        cash = budget - lp.lpSum(price[i] * x[i] for i in pool)
        cash += lp.lpSum(
            (players[i]["now_cost"] - owned[i]) * kept[i] for i in original
        )
        if stress and t:
            cash += lp.lpSum(first.values())
        model += cash >= 0
        count = lp.lpSum(buy.values())
        model += count <= cap + (15 - cap) * reset
        hits = 0
        if not unlimited:
            # Enumerate the legal free-transfer transitions, including zero and the five-transfer cap.
            # A separate state preserves the allowance on a Wildcard or Free Hit.
            can_reset = "wildcard" in choices or "freehit" in choices
            moves = range(-1 if can_reset else 0, cap + 1)
            states = binary("state", [(f, n) for f in range(6) for n in moves])
            model += lp.lpSum(states.values()) == 1
            model += lp.lpSum(f * v for (f, n), v in states.items()) == ft
            regular = lp.lpSum(n * v for (f, n), v in states.items() if n >= 0)
            if can_reset:
                model += lp.lpSum(states[f, -1] for f in range(6)) == reset
                model += count >= regular + reset
                model += count <= regular + 15 * reset
            else:
                model += regular == count
            hits = lp.lpSum(4 * max(0, n - f) * v for (f, n), v in states.items())
            ft = lp.lpSum(
                (f if n == -1 else min(5, max(0, f - n) + 1)) * v
                for (f, n), v in states.items()
            )
        if "freehit" in choices and g != weeks[-1]:
            fh = choices["freehit"]

            def carry(key, before, after):
                return {
                    i: restore(model, fh, before[i], after[i], f"{key}_{g}_{i}")
                    for i in before
                }

            after = carry("next", prev, x)
            for i in pool:
                model += after[i] <= prev[i] + buy[i]
                model += after[i] >= prev[i] - sell[i]
            for pos, n in QUOTAS.items():
                model += (
                    lp.lpSum(
                        after[i] for i in pool if players[i]["element_type"] == pos
                    )
                    == n
                )
            prev = after
            original = carry("discount", original, kept)
            if stress:
                cheap = carry("price", cheap, first)
        elif chip != "freehit":
            prev, original, cheap = x, kept, first
        starters = x if chip == "bench" else xi
        points = lp.lpSum(
            weekly[i][g] * (starters[i] + (2 if chip == "triple" else 1) * captain[i])
            for i in pool
        )
        for name, size in (("bench", 4), ("triple", 1)):
            if name in choices:
                extra = binary(name)
                model += lp.lpSum(extra.values()) == size * choices[name]
                for i in pool:
                    model += extra[i] <= choices[name]
                    model += extra[i] <= (
                        x[i] - xi[i] if name == "bench" else captain[i]
                    )
                points += lp.lpSum(weekly[i][g] * extra[i] for i in pool)
        value += points - hits - 0.00001 * count
        scored += decay**t * points - hits - 0.00001 * count
        chosen[g] = x
    objective = value if neutral else scored + ft_value * ft
    if flags:
        # Prefer saving a chip on ties. Reserve values never reduce displayed points.
        objective = objective - lp.lpSum(
            (chip_options[g][name] + 0.0001) * flag
            for g, row in flags.items()
            for name, flag in row.items()
        )
    model += objective
    status = model.solve(
        lp.HiGHS(msg=False, threads=1, gapRel=0, gapAbs=0, timeLimit=time_limit)
    )
    # On the time limit, keep the best plan found and report that it is unproven.
    optimal = model.sol_status == lp.LpSolutionOptimal
    if status != lp.LpStatusOptimal or not (
        optimal or model.sol_status == lp.LpSolutionIntegerFeasible
    ):
        raise NoFeasiblePlan("Joint solver found no plan in time. Shorten the horizon.")
    if flags:
        chips = {
            g: name
            for g, row in flags.items()
            for name, flag in row.items()
            if flag.value() > 0.5
        }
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
