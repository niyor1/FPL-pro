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


def solve(
    players, squad, weekly, limit=1, force_out=None, force_in=None, *, chips=None
):
    chips = chips or {}
    owned = validate(players, squad)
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
    for team in {players[i]["team"] for i in pool}:
        m += lp.lpSum(x[i] for i in pool if players[i]["team"] == team) <= 3
    incoming = [i for i in pool if i not in owned]
    moves = lp.lpSum(x[i] for i in incoming)
    m += moves <= limit
    m += lp.lpSum(x[i] * players[i]["now_cost"] for i in incoming) <= squad[
        "bank"
    ] + lp.lpSum((1 - x[i]) * v for i, v in owned.items())
    hits = lp.LpVariable("hits", 0, cat="Integer")
    unlimited = chips.get(weeks[0]) in ("wildcard", "freehit")
    m += hits >= moves - (15 if unlimited else squad["free_transfers"])
    lineups = {}
    value = lp.LpAffineExpression()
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
        value += lp.lpSum(weekly[i][gw] * (starters[i] + bonus * c[i]) for i in pool)
        lineups[gw] = (y, c)
    # At millipoint precision, break ties by conserving transfers.
    m += value - 4 * hits - 0.00001 * moves
    status = m.solve(lp.HiGHS(msg=False, threads=1, gapRel=0, gapAbs=0))
    require(status == lp.LpStatusOptimal, "No feasible plan")

    def selected(variables):
        return sorted(i for i, v in variables.items() if v.value() > 0.5)

    ins = sorted(set(selected(x)) - owned.keys())
    outs = sorted(owned.keys() - set(selected(x)))
    bank, penalty = check_move(players, squad, outs, ins)
    if unlimited:
        penalty = 0
    return dict(
        ins=ins,
        outs=outs,
        bank_after=bank,
        hit=penalty,
        net_points=round((lp.value(value) or 0) - penalty, 3),
        weeks=[
            dict(gw=g, xi=selected(y), captain=selected(c)[0])
            for g, (y, c) in lineups.items()
        ],
    )


def compare(players, squad, weekly, limit, force_out=None, force_in=None):
    hold = solve(players, squad, weekly, 0)
    plan = solve(players, squad, weekly, limit, force_out, force_in)
    return dict(
        plan=plan, hold=hold, gain=round(plan["net_points"] - hold["net_points"], 3)
    )
