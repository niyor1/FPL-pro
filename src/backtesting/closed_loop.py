"""Closed-loop replay: run a transfer policy week by week with the squad state rolled forward.

Each week the policy sees only that week's pre-deadline snapshot. Only the first week of its
plan is executed. Selling prices follow the half-rise rule from purchase prices, free
transfers roll (cap 5) and the XI and captain chosen before the deadline are scored with the
final results. No chips, automatic substitutions or vice-captain fallback.

Two scoring targets:
- points: actual FPL points (XI + captain − hits).
- xpoints: actual points with goals, assists, clean sheets and goals conceded replaced by
  their expectations from realised xG, xA and xGC. Same decisions, far less luck, so
  policy differences need fewer gameweeks to detect.

Compare policies with `paired`, which pairs squads, bootstraps over gameweeks (the shared
source of noise) and reports how many gameweeks 80% power would need.

    python -m src.backtesting.closed_loop --weeks 7-15 --squads 16 \
        --policies hold rolling-4 rolling-4-ft joint-4-ft --procs 4
"""

import argparse
import math
from datetime import datetime
from multiprocessing import Pool
from random import Random
from statistics import mean, stdev

import pulp as lp

from src.backtesting.decisions import lineup
from src.backtesting.league import roster
from src.core import DATA, OUT, index, read, require, save
from src.forecast.model import project
from src.ingest.run import history, load
from src.optimiser.plan import DECAY, FT_VALUE
from src.optimiser.rules import MAXIMUM, MINIMUM, QUOTAS, available, check_move
from src.optimiser.timeline import timeline

# FPL scoring for the parts of a score that xpoints replaces, by element_type.
GOAL = {1: 10, 2: 6, 3: 5, 4: 4}
ASSIST = 3
CLEAN = {1: 4, 2: 4, 3: 1, 4: 0}
LUCK = ("goals_scored", "assists", "clean_sheets", "goals_conceded")

# name: planner, horizon, transfers per week, saved-transfer value, weekly decay.
PRESETS = {
    "hold": None,
    "rolling-4": ("rolling", 4, 1, 0.0, 1.0),  # Release 0.1.0 dashboard default.
    "rolling-1-ft": ("rolling", 1, 1, FT_VALUE, DECAY),
    "rolling-4-ft": ("rolling", 4, 1, FT_VALUE, DECAY),
    "joint-4-ft": ("joint", 4, 1, FT_VALUE, DECAY),
    "joint-6-ft": ("joint", 6, 1, FT_VALUE, DECAY),
}


def policy(name):
    """A preset name, or planner:horizon:limit[:ft_value[:decay]], e.g. joint:6:2:1.5:0.9."""
    if name in PRESETS:
        return PRESETS[name]
    parts = name.split(":")
    require(
        3 <= len(parts) <= 5 and parts[0] in ("rolling", "joint", "best"),
        f"Unknown policy {name}",
    )
    numbers = [float(x) for x in parts[3:]]
    ft_value, decay = (numbers + [0.0, 1.0][len(numbers) :])[:2]
    return (parts[0], int(parts[1]), int(parts[2]), ft_value, decay)


def poisson_floor_half(rate, terms=30):
    """E[floor(N / 2)] for N ~ Poisson(rate): expected goals-conceded deductions."""
    p, total = math.exp(-rate), 0.0
    for k in range(terms):
        total += (k // 2) * p
        p *= rate / (k + 1)
    return total


def expected_points(pos, record):
    """Actual points with the luck-driven parts replaced by expectations from xG/xA/xGC."""
    stats = record["stats"]
    parts = [v for f in record.get("explain", []) for v in f["stats"]]
    for v in parts:
        rule = dict(
            goals_scored=GOAL[pos] * v["value"],
            assists=ASSIST * v["value"],
            clean_sheets=CLEAN[pos] * v["value"],
            goals_conceded=-(v["value"] // 2) if pos <= 2 else 0,
        ).get(v["identifier"], v["points"])
        require(v["points"] == rule, f"Scoring rule changed: {v['identifier']}")
    luck = sum(v["points"] for v in parts if v["identifier"] in LUCK)
    base = stats["total_points"] - luck
    if not stats["minutes"]:
        return float(base)
    xg, xa, xgc = (
        float(stats[k])
        for k in ("expected_goals", "expected_assists", "expected_goals_conceded")
    )
    value = base + GOAL[pos] * xg + ASSIST * xa
    if stats["minutes"] >= 60:
        value += CLEAN[pos] * math.exp(-xgc)
    if pos <= 2:
        value -= poisson_floor_half(xgc)
    return value


def score(players, line, results):
    """XI plus captain under both targets. Missing records score zero (did not play)."""
    total = dict(points=0, xpoints=0.0)
    for i in line["xi"] + [line["captain"]]:
        record = results.get(i)
        if record:
            total["points"] += record["stats"]["total_points"]
            total["xpoints"] += expected_points(players[i]["element_type"], record)
    total["xpoints"] = round(total["xpoints"], 3)
    return total


def starting_squad(snapshot, seed, budget=1000, noise=0.35, horizon=4, *, values=None):
    """A plausible manager squad: the best 15 under budget for noisy multi-week projections.

    Noise varies squads by seed. Only 11 starters count fully, so benches come out cheap.
    """
    players = index(snapshot["players"])
    if values is None:
        weekly = project(snapshot, horizon)
        values = {i: sum(v.values()) for i, v in weekly.items()}
    rng = Random(seed)
    pool = [i for i, p in players.items() if available(p)]
    value = {i: values[i] * max(0.2, 1 + rng.gauss(0, noise)) for i in pool}
    m = lp.LpProblem("squad", lp.LpMaximize)
    x = lp.LpVariable.dicts("x", pool, cat="Binary")
    s = lp.LpVariable.dicts("s", pool, cat="Binary")
    for pos, n in QUOTAS.items():
        ids = [i for i in pool if players[i]["element_type"] == pos]
        m += lp.lpSum(x[i] for i in ids) == n
        m += lp.lpSum(s[i] for i in ids) >= MINIMUM[pos]
        m += lp.lpSum(s[i] for i in ids) <= MAXIMUM[pos]
    m += lp.lpSum(s.values()) == 11
    for i in pool:
        m += s[i] <= x[i]
    for team in {players[i]["team"] for i in pool}:
        m += lp.lpSum(x[i] for i in pool if players[i]["team"] == team) <= 3
    m += lp.lpSum(x[i] * players[i]["now_cost"] for i in pool) <= budget
    m += lp.lpSum(value[i] * (s[i] + 0.1 * x[i]) for i in pool)
    require(
        m.solve(lp.HiGHS(msg=False, threads=1)) == lp.LpStatusOptimal,
        "No affordable starting squad",
    )
    ids = sorted(i for i in pool if x[i].value() > 0.5)
    return dict(
        purchases=[[i, players[i]["now_cost"]] for i in ids],
        bank=budget - sum(players[i]["now_cost"] for i in ids),
        free_transfers=1,
    )


def decide(snapshot, squad, spec):
    players = index(snapshot["players"])
    if spec is None:
        weekly = project(snapshot, 1)
        ids = {p["id"] for p in squad["picks"]}
        return [], [], lineup(players, ids, weekly, snapshot["gw"]), 0.0
    planner, horizon, limit, ft_value, decay = spec
    horizon = max(1, min(horizon, 39 - snapshot["gw"]))
    out = timeline(
        snapshot,
        squad,
        horizon,
        limit,
        planner=planner,
        ft_value=ft_value,
        decay=decay,
    )
    first = out["plan"]["weeks"][0]
    return first["outs"], first["ins"], first, out["gain"]


def replay(snapshots, results, spec, start, weeks):
    """Run one policy from one starting state. Returns per-week rows, or stops when a
    held player leaves the game (recorded as `aborted`)."""
    state = dict(start)
    rows = []
    for g in weeks:
        s = snapshots[g]
        require(
            datetime.fromisoformat(s["captured"])
            < datetime.fromisoformat(s["deadline"]),
            f"GW{g} snapshot captured after its deadline",
        )
        players = index(s["players"])
        missing = [i for i, _ in state["purchases"] if i not in players]
        if missing:
            return dict(rows=rows, aborted=g)
        squad = roster(players, state) | dict(season=s["season"])
        outs, ins, line, projected = decide(s, squad, spec)
        bank, hit = check_move(players, squad, outs, ins)
        got = score(players, line, results[g])
        bought = dict(state["purchases"])
        for i in outs:
            del bought[i]
        for i in ins:
            bought[i] = players[i]["now_cost"]
        ft = state["free_transfers"]
        state = dict(
            purchases=sorted([i, paid] for i, paid in bought.items()),
            bank=bank,
            free_transfers=min(5, max(0, ft - len(ins)) + 1),
        )
        rows.append(
            dict(
                gw=g,
                points=got["points"] - hit,
                xpoints=round(got["xpoints"] - hit, 3),
                hit=hit,
                moves=len(ins),
                free=ft,
                bank=bank,
                projected_gain=projected,
            )
        )
    return dict(rows=rows, aborted=None)


def summary(runs):
    """Mean per-squad totals by policy, over complete runs only."""
    table = {}
    for name in sorted({r["policy"] for r in runs}):
        done = [r["rows"] for r in runs if r["policy"] == name and not r["aborted"]]
        if not done:
            continue
        table[name] = dict(
            squads=len(done),
            points=round(mean(sum(w["points"] for w in r) for r in done), 2),
            xpoints=round(mean(sum(w["xpoints"] for w in r) for r in done), 2),
            moves=round(mean(sum(w["moves"] for w in r) for r in done), 2),
            hits=round(mean(sum(w["hit"] for w in r) for r in done), 2),
            banked=round(mean(w["free"] > 1 for r in done for w in r), 3),
        )
    return table


def paired(runs, a, b, target="points", draws=10000, seed=0):
    """Policy a minus policy b on squads both completed.

    The interval bootstraps gameweeks, because every squad shares each week's outcomes.
    power_weeks: gameweeks needed for 80% power (two-sided 5%) at +1 and +2 a week.
    """
    by = {(r["policy"], r["seed"]): r for r in runs if not r["aborted"]}
    seeds = sorted(s for p, s in by if p == a and (b, s) in by)
    require(seeds, f"No squads completed under both {a} and {b}")
    weeks = [w["gw"] for w in by[(a, seeds[0])]["rows"]]

    def week(policy, g, s):
        return next(w[target] for w in by[(policy, s)]["rows"] if w["gw"] == g)

    diff = {g: mean(week(a, g, s) - week(b, g, s) for s in seeds) for g in weeks}
    rng = Random(seed)
    boot = sorted(sum(diff[rng.choice(weeks)] for _ in weeks) for _ in range(draws))
    spread = stdev(diff.values()) if len(weeks) > 1 else 0.0
    totals = {s: sum(week(a, g, s) - week(b, g, s) for g in weeks) for s in seeds}
    return dict(
        a=a,
        b=b,
        target=target,
        squads=len(seeds),
        weeks=len(weeks),
        total=round(sum(diff.values()), 3),
        per_week=round(mean(diff.values()), 3),
        interval=[
            round(boot[int(0.025 * draws)], 3),
            round(boot[int(0.975 * draws) - 1], 3),
        ],
        ahead=sum(t > 0 for t in totals.values()),
        behind=sum(t < 0 for t in totals.values()),
        weekly_sd=round(spread, 3),
        power_weeks={str(d): math.ceil((2.8 * spread / d) ** 2) for d in (1, 2)},
        weekly=[round(diff[g], 3) for g in weeks],
    )


_CACHE = {}


def _load(season, weeks):
    key = (season, tuple(weeks))
    if key not in _CACHE:
        paths = history(season)
        require(all(g in paths for g in weeks), "Missing snapshot for a replay week")
        snapshots = {g: load(paths[g]) for g in weeks}
        results = {
            g: index(read(DATA / f"raw/{season}/results/{g}.json")["players"])
            for g in weeks
        }
        _CACHE[key] = (snapshots, results)
    return _CACHE[key]


def _job(args):
    season, weeks, name, seed = args
    snapshots, results = _load(season, weeks)
    start = starting_squad(snapshots[weeks[0]], seed)
    run = replay(snapshots, results, policy(name), start, weeks)
    return dict(policy=name, seed=seed, **run)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--season", type=int, default=2026)
    parser.add_argument("--weeks", default="7-15", help="First-last gameweek")
    parser.add_argument("--squads", type=int, default=16)
    parser.add_argument("--policies", nargs="+", default=list(PRESETS))
    parser.add_argument("--baseline", default="hold")
    parser.add_argument("--procs", type=int, default=1)
    parser.add_argument("--out")
    args = parser.parse_args()
    first, last = map(int, args.weeks.split("-"))
    weeks = list(range(first, last + 1))
    for name in args.policies:
        policy(name)
    jobs = [
        (args.season, weeks, name, seed)
        for seed in range(args.squads)
        for name in args.policies
    ]
    if args.procs > 1:
        with Pool(args.procs) as pool:
            runs = pool.map(_job, jobs, chunksize=1)
    else:
        runs = [_job(j) for j in jobs]
    table = summary(runs)
    comparisons = [
        paired(runs, name, args.baseline, target)
        for name in table
        if name != args.baseline and args.baseline in table
        for target in ("points", "xpoints")
    ]
    out = args.out or OUT / f"closed-loop-{args.season}-{first}-{last}.json"
    save(
        out,
        dict(
            season=args.season,
            weeks=weeks,
            squads=args.squads,
            policies={n: policy(n) for n in args.policies},
            summary=table,
            comparisons=comparisons,
            runs=runs,
        ),
    )
    print(
        f"{'policy':<16}{'points':>9}{'xpoints':>9}{'moves':>7}{'hits':>6}{'banked':>8}"
    )
    for name, row in table.items():
        print(
            f"{name:<16}{row['points']:>9}{row['xpoints']:>9}{row['moves']:>7}"
            f"{row['hits']:>6}{row['banked']:>8}"
        )
    for c in comparisons:
        lo, hi = c["interval"]
        print(
            f"{c['a']} − {c['b']} [{c['target']}]: {c['total']:+.1f} "
            f"({lo:+.1f} to {hi:+.1f}), ahead {c['ahead']}/{c['squads']}, "
            f"80% power at +1/wk needs {c['power_weeks']['1']} GW"
        )
    print("Saved", out)


if __name__ == "__main__":
    main()
