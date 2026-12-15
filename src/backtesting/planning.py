"""Freeze three-week plans before scoring. Separate chip bonuses from squad changes."""

import json
from statistics import mean

from src.backtesting.decisions import plan, points
from src.backtesting.league import initial, roster
from src.core import DATA, OUT, ROOT, digest, index, read, require, save
from src.forecast.model import project
from src.ingest.run import history, load
from src.optimiser.joint import optimise
from src.optimiser.timeline import timeline


def freeze(snapshot, seed):
    g = snapshot["gw"]
    players = index(snapshot["players"])
    squad = roster(players, initial(players, seed=seed, position=seed % 4 + 1))
    weekly = project(snapshot, 3)
    ids = {p["id"] for p in squad["picks"]}
    hold = plan(players, ids, weekly)
    base = timeline(snapshot, squad, 3, 1)
    plans = dict(
        hold=dict(
            weeks=[r | dict(ins=[], outs=[], hit=0, chip=None) for r in hold],
            net=base["hold"],
        ),
        rolling=base["plan"],
    )
    for k, cap, chips, stress in [
        ("joint", 1, {}, False),
        ("two_moves", 2, {}, False),
        ("price_rise", 1, {}, True),
        ("bench", 1, {g + 1: "bench"}, False),
        ("triple", 1, {g + 1: "triple"}, False),
    ]:
        plans[k] = optimise(players, squad, weekly, cap, chips, stress)
    return dict(
        gw=g,
        seed=seed,
        snapshot=snapshot["raw_sha256"],
        initial=sorted(ids),
        plans=plans,
    )


def score(ids, choice, results):
    owned = set(ids)
    total = bonus = hits = 0
    for line in choice["weeks"]:
        owned = (owned - set(line["outs"])) | set(line["ins"])
        require(
            set(line["xi"]) <= owned
            and line["captain"] in line["xi"]
            and len(owned) == 15,
            "Bad XI",
        )
        total += points(line, results)
        actual = results[line["gw"]]
        hits += line["hit"]
        if line["chip"] == "triple":
            bonus += actual[line["captain"]]
        if line["chip"] == "bench":
            bonus += sum(actual[i] for i in owned - set(line["xi"]))
    return dict(net=total + bonus - hits, bonus=bonus, hits=hits)


def replay():
    paths = history(2026)
    rows = []
    for gw in (7, 10, 13):
        s = load(paths[gw])
        for seed in (40, 41, 42, 43):
            rows.append(freeze(s, seed))
            print(gw, seed, flush=True)
    results = {
        g: {
            p["id"]: p["stats"]["total_points"]
            for p in read(DATA / f"raw/2026/results/{g}.json")["players"]
        }
        for g in range(7, 16)
    }
    for r in rows:
        r["scores"] = {
            k: score(r["initial"], v, results) for k, v in r["plans"].items()
        }
    summary = {}
    for name in rows[0]["plans"]:
        scores = [r["scores"][name] for r in rows]
        summary[name] = dict(
            projected=round(mean(r["plans"][name]["net"] for r in rows), 3),
            actual=round(mean(v["net"] for v in scores), 3),
            hit_points=sum(v["hits"] for v in scores),
            bonus_points=sum(v["bonus"] for v in scores),
            above_rolling=sum(
                r["scores"][name]["net"] > r["scores"]["rolling"]["net"] for r in rows
            ),
        )
    hit = [
        r["scores"]["two_moves"]["net"] - r["scores"]["joint"]["net"]
        for r in rows
        if r["scores"]["two_moves"]["hits"]
    ]
    save(OUT / "planning.json", rows)
    return dict(
        windows=[7, 10, 13],
        seeds=[40, 41, 42, 43],
        runs=len(rows),
        digest=digest(rows),
        summary=summary,
        hit_cases=len(hit),
        hit_wins=sum(x > 0 for x in hit),
        hit_net_vs_one=sum(hit),
    )


if __name__ == "__main__":
    report = replay()
    save(ROOT / "docs/planning.json", json.dumps(report, indent=2) + "\n")
    print(report)
