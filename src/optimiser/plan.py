"""Optimise today's transfers, with a new lineup and captain for each future week."""

import pulp as lp

from src.core import require
from src.optimiser.rules import (
    MAXIMUM,
    MINIMUM,
    QUOTAS,
    available,
    check_move,
    validate,
)

# Product defaults for the planner objective. A banked free transfer is worth about
# 1.5 points of flexibility, and each later week's projection counts 10% less because
# forecasts and news degrade. Common solver practice. Retune with closed-loop replay.
# Library functions default to the neutral values (0 and 1), so research results reproduce.
FT_VALUE = 1.5
DECAY = 0.9
# The product plans all weeks in one MILP over a pruned pool: in review benchmarks it
# matched or beat the rolling planner in every case at a fraction of the time.
PLANNER = "joint"


def check_strategy(ft_value, decay):
    number = (int, float)
    require(
        isinstance(ft_value, number)
        and not isinstance(ft_value, bool)
        and 0 <= ft_value <= 4,
        "Value of a saved transfer must be 0–4 points",
    )
    require(
        isinstance(decay, number) and not isinstance(decay, bool) and 0 < decay <= 1,
        "Weekly decay must be above 0 and at most 1",
    )
    return ft_value == 0 and decay == 1


def banked(model, moves, free, cap, name):
    """Exact free transfers next week, min(5, max(0, free − moves) + 1), for 0..cap moves."""
    states = lp.LpVariable.dicts(name, range(cap + 1), cat="Binary")
    model += lp.lpSum(states.values()) == 1
    model += lp.lpSum(n * v for n, v in states.items()) == moves
    return lp.lpSum(min(5, max(0, free - n) + 1) * v for n, v in states.items())


def solve(
    players,
    squad,
    weekly,
    limit=1,
    force_out=None,
    force_in=None,
    *,
    chips=None,
    ft_value=0.0,
    decay=1.0,
):
    owned = validate(players, squad)
    plan = select(
        players,
        owned,
        squad["bank"],
        squad["free_transfers"],
        weekly,
        limit,
        force_out,
        force_in,
        chips=chips,
        ft_value=ft_value,
        decay=decay,
    )
    bank, penalty = check_move(players, squad, plan["outs"], plan["ins"])
    if (chips or {}).get(plan["weeks"][0]["gw"]) in ("wildcard", "freehit"):
        penalty = 0
    gross = plan.pop("gross_points")
    return plan | dict(
        bank_after=bank, hit=penalty, net_points=round(gross - penalty, 3)
    )


def select(
    players,
    owned,
    bank,
    free,
    weekly,
    limit,
    force_out=None,
    force_in=None,
    *,
    chips=None,
    ft_value=0.0,
    decay=1.0,
):
    """Choose a squad from owned selling prices. Callers validate state and charge hits."""
    chips = chips or {}
    neutral = check_strategy(ft_value, decay)
    require(type(limit) is int and 0 <= limit <= 15, "Invalid transfer limit")
    require(force_out is None or force_out in owned, "Not owned")
    pool = [i for i, p in players.items() if i in owned or (limit and available(p))]
    weeks = list(weekly[pool[0]])
    m = lp.LpProblem("plan", lp.LpMaximize)
    x = lp.LpVariable.dicts("squad", pool, cat="Binary")
    if force_out is not None:
        m += x[force_out] == 0
    if force_in is not None:
        require(force_in in x and force_in not in owned, "Invalid incoming player")
        m += x[force_in] == 1
    for pos, n in QUOTAS.items():
        m += lp.lpSum(x[i] for i in pool if players[i]["element_type"] == pos) == n
    incoming = [i for i in pool if i not in owned]
    moves = lp.lpSum(x[i] for i in incoming)
    # In a historical replay an actual club transfer can put a legal squad
    # over the limit. It can hold, but any purchase must restore compliance.
    for team in {players[i]["team"] for i in pool}:
        ids = [i for i in pool if players[i]["team"] == team]
        excess = sum(i in owned for i in ids) - 3
        cap = 3
        if excess > 0:
            hold = lp.LpVariable(f"hold_{team}", cat="Binary")
            m += moves <= limit * (1 - hold)
            cap += excess * hold
        m += lp.lpSum(x[i] for i in ids) <= cap
    m += moves <= limit
    m += lp.lpSum(x[i] * players[i]["now_cost"] for i in incoming) <= bank + lp.lpSum(
        (1 - x[i]) * v for i, v in owned.items()
    )
    hits = lp.LpVariable("hits", 0, cat="Integer")
    unlimited = chips.get(weeks[0]) in ("wildcard", "freehit")
    m += hits >= moves - (15 if unlimited else free)
    lineups = {}
    value = lp.LpAffineExpression()
    # Decayed points steer the choice. Reported totals stay undiscounted.
    scored = lp.LpAffineExpression()
    order = sorted(weeks)
    for gw in weeks:
        y = lp.LpVariable.dicts(f"xi{gw}", pool, cat="Binary")
        c = lp.LpVariable.dicts(f"captain{gw}", pool, cat="Binary")
        m += lp.lpSum(y.values()) == 11
        m += lp.lpSum(c.values()) == 1
        for i in pool:
            m += c[i] <= y[i]
            m += y[i] <= x[i]
        for pos in QUOTAS:
            n = lp.lpSum(y[i] for i in pool if players[i]["element_type"] == pos)
            m += n >= MINIMUM[pos]
            m += n <= MAXIMUM[pos]
        starters = x if chips.get(gw) == "bench" else y
        bonus = 2 if chips.get(gw) == "triple" else 1
        week = lp.lpSum(weekly[i][gw] * (starters[i] + bonus * c[i]) for i in pool)
        value += week
        scored += decay ** order.index(gw) * week
        lineups[gw] = (y, c)
    objective = value
    if not neutral:
        objective = scored
        if ft_value and not unlimited:
            objective += ft_value * banked(m, moves, free, limit, "banked")
    # At millipoint precision, break ties by conserving transfers.
    m += objective - 4 * hits - 0.00001 * moves
    status = m.solve(lp.HiGHS(msg=False, threads=1, gapRel=0, gapAbs=0))
    require(status == lp.LpStatusOptimal, "No feasible plan")

    def selected(variables):
        return sorted(i for i, v in variables.items() if v.value() > 0.5)

    ins = sorted(set(selected(x)) - owned.keys())
    outs = sorted(owned.keys() - set(selected(x)))
    return dict(
        ins=ins,
        outs=outs,
        gross_points=lp.value(value) or 0,
        weeks=[
            dict(gw=g, xi=selected(y), captain=selected(c)[0])
            for g, (y, c) in lineups.items()
        ],
    )


def compare(players, squad, weekly, limit, force_out=None, force_in=None, **strategy):
    hold = solve(players, squad, weekly, 0)
    plan = solve(players, squad, weekly, limit, force_out, force_in, **strategy)
    return dict(
        plan=plan, hold=hold, gain=round(plan["net_points"] - hold["net_points"], 3)
    )
