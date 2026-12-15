"""Replay three cheap policies on matched squads, with two no-transfer controls."""

from statistics import mean

from src.backtesting.decisions import points
from src.backtesting.league import POLICIES, choose, initial, policy_scores
from src.core import DATA, OUT, digest, index, read, require, save
from src.ingest.run import history, load

SEEDS = tuple(range(40, 64))
WEEKS = tuple(range(6, 15))


def prepare(season, weeks):
    paths = history(season)
    require(
        weeks and list(weeks) == list(range(weeks[0], weeks[-1] + 1)),
        "Expected consecutive weeks",
    )
    frames = []
    for gw in weeks:
        require(gw in paths, f"Missing GW{gw} snapshot")
        s = load(paths[gw])
        require(s["season"] == season and s["gw"] == gw, "Mismatched snapshot")
        players = index(s["players"])
        values = {p: policy_scores(s, players, p) for p in POLICIES}
        frames.append((gw, players, values, s["raw_sha256"]))
    return frames


def play(frames, start, policy):
    state = held = start
    rows = []
    for gw, players, values, _ in frames:
        args = (values[policy], gw)
        move = choose(players, state, *args)
        stay = choose(players, state, *args, force=([], []))
        hold = choose(players, held, *args, force=([], []))
        rows.append(dict(gw=gw, move=move, stay=stay["lineup"], hold=hold["lineup"]))
        state, held = move["after"], hold["after"]
    return rows


def evaluate(rows, results):
    """Compare to holding the original squad and skipping just this week's move."""
    gains = []
    total = held = bonus = 0
    for r in rows:
        decision = r["move"]
        line = decision["lineup"]
        actual = points(line, results) - decision["hit"]
        total += actual
        held += points(r["hold"], results)
        bonus += results[r["gw"]][line["captain"]]
        if decision["ins"]:
            gains.append(actual - points(r["stay"], results))
    return dict(
        points=total,
        hold=held,
        gain=total - held,
        captain_bonus=bonus,
        transfers=len(gains),
        wins=sum(g > 0 for g in gains),
        draws=gains.count(0),
        losses=sum(g < 0 for g in gains),
        immediate_gain=sum(gains),
    )


def summarize(rows):
    def average(key):
        return round(mean(r[key] for r in rows), 2)

    return dict(
        means={
            k: average(k)
            for k in ("points", "hold", "gain", "captain_bonus", "immediate_gain")
        },
        points_range=[min(r["points"] for r in rows), max(r["points"] for r in rows)],
        beat_hold=sum(r["gain"] > 0 for r in rows),
        transfers={
            k: sum(r[k] for r in rows) for k in ("transfers", "wins", "draws", "losses")
        },
    )


def benchmark(season=2026, weeks=WEEKS, seeds=SEEDS):
    frames = prepare(season, weeks)
    runs = []
    for seed in seeds:
        position = seed % 4 + 1
        start = initial(frames[0][1], seed=seed, position=position)
        decisions = {p: play(frames, start, p) for p in POLICIES}
        runs.append(
            dict(seed=seed, position=position, start=start, decisions=decisions)
        )
    require(
        runs and len({digest(r["start"]) for r in runs}) == len(runs),
        "Need distinct starting squads",
    )
    # All actions across all weeks and controls are fixed before accessing outcomes.
    results = {}
    for gw in weeks:
        path = DATA / "raw" / str(season) / "results" / f"{gw}.json"
        require(path.is_file(), f"Missing GW{gw} outcomes")
        stats = index(read(path)["players"])
        results[gw] = {i: v["stats"]["total_points"] for i, v in stats.items()}
    for run in runs:
        run["scores"] = {
            p: evaluate(rows, results) for p, rows in run["decisions"].items()
        }
    totals = {p: summarize([r["scores"][p] for r in runs]) for p in POLICIES}
    for p in POLICIES:
        totals[p]["ahead_of"] = {
            q: sum(r["scores"][p]["points"] > r["scores"][q]["points"] for r in runs)
            for q in POLICIES
            if q != p
        }
    report = dict(
        season=season,
        weeks=list(weeks),
        seeds=list(seeds),
        snapshots={g: h for g, _, _, h in frames},
        outcome_hash=digest(results),
        runs_hash=digest(runs),
        policies=totals,
    )
    save(OUT / "paired-league.json", dict(summary=report, runs=runs))
    return report


if __name__ == "__main__":
    print(benchmark()["policies"])
