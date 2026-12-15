"""Compare a fixed squad with one immediate move, making decisions before scoring."""

from collections import Counter
from statistics import mean

from src.core import require
from src.optimiser.rules import MAXIMUM, MINIMUM, check_move


def lineup(players, ids, weekly, gw):
    """Optimal XI for a fixed squad. Fill positional minima, then the best remaining slots."""
    order = sorted(ids, key=lambda i: (-weekly[i][gw], i))
    counts = Counter()
    xi = []
    for limits in (MINIMUM, MAXIMUM):
        for i in order:
            pos = players[i]["element_type"]
            if i not in xi and counts[pos] < limits[pos]:
                xi.append(i)
                counts[pos] += 1
                if len(xi) == 11:
                    break
    require(len(xi) == 11, "Cannot form a legal XI")
    captain = min(xi, key=lambda i: (-weekly[i][gw], i))
    return dict(
        gw=gw,
        xi=xi,
        captain=captain,
        projected=round(sum(weekly[i][gw] for i in xi + [captain]), 3),
    )


def plan(players, ids, weekly):
    return [lineup(players, ids, weekly, gw) for gw in sorted(weekly[min(ids)])]


def points(line, results):
    actual = results[line["gw"]]
    return sum(actual[i] for i in line["xi"] + [line["captain"]])


def compare_move(players, squad, out, incoming, weekly, results, hold=None):
    bank, hit = check_move(players, squad, [out], [incoming])
    ids = {p["id"] for p in squad["picks"]}
    hold = hold or plan(players, ids, weekly)
    buy = plan(players, (ids - {out}) | {incoming}, weekly)
    # Only read outcomes after both lineups and captains have been frozen.
    before = sum(points(line, results) for line in hold)
    after = sum(points(line, results) for line in buy)
    expected = sum(
        y["projected"] - x["projected"] for x, y in zip(hold, buy, strict=True)
    )
    return dict(
        hit=hit,
        bank_after=bank,
        projected_gain=round(expected - hit, 3),
        realised_gain=after - before - hit,
        hold_points=before,
        move_points=after - hit,
        hold=hold,
        move=buy,
    )


def summarize(moves):
    n = len(moves)
    require(n, "No scored decisions")
    gains = [m["realised_gain"] for m in moves]
    expected = [m["projected_gain"] for m in moves]
    errors = [pred - real for pred, real in zip(expected, gains)]
    return dict(
        n=n,
        projected=round(mean(expected), 3),
        realised=round(mean(gains), 3),
        bias=round(mean(errors), 3),
        mae=round(mean(map(abs, errors)), 3),
        losses=sum(g < 0 for g in gains),
        ties=gains.count(0),
        wins=sum(g > 0 for g in gains),
        projected_nonpositive=sum(g <= 0 for g in expected),
        conditional_realised=round(
            mean(g if pred > 0 else 0 for g, pred in zip(gains, expected)), 3
        ),
    )
