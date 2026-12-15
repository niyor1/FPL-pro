"""Matched seven-policy historical league plus an independent GW15 risk check."""

import argparse
import json
from statistics import mean

from src.backtesting.league import roster, standings
from src.backtesting.risk import evaluate
from src.backtesting.run import replay
from src.backtesting.tournament import tournament
from src.core import CFG, DATA, OUT, ROOT, digest, index, read, require, save
from src.inference.models import MLX
from src.ingest.run import history, load
from src.optimiser.rules import check_move
from src.tracking import experiment


def prepare():
    r = replay(2026, 1, 40, through=15)
    r["folds"] = [f for f in r["folds"] if f["gw"] <= 15]
    require([f["gw"] for f in r["folds"]] == list(range(7, 16)), "Missing early folds")
    save(OUT / "extended-replay.json", r)
    risk = evaluate(r)
    save(OUT / "extended-risk.json", risk)
    last = [r for r in risk["rows"] if r["gw"] == 15]
    return r, dict(
        overall=risk["summary"],
        gw15=dict(
            n=len(last),
            coverage=mean(
                r["forecast"]["low"] <= r["actual"] <= r["forecast"]["high"]
                for r in last
            ),
            adjusted=mean(
                r["forecast"]["low"] - r["padding"]
                <= r["actual"]
                <= r["forecast"]["high"] + r["padding"]
                for r in last
            ),
            brier=mean(
                (r["forecast"]["improve"] - (r["actual"] > 0)) ** 2 for r in last
            ),
        ),
    )


def public_scores(weeks):
    for path in sorted((DATA / "raw/2026").glob("gw16-*/bootstrap-static.json")):
        events = [r for r in read(path)["events"] if r["id"] in weeks]
        if len(events) == len(weeks) and all(
            e["finished"] and e["data_checked"] for e in events
        ):
            return {e["id"]: e["average_entry_score"] for e in events}
    raise ValueError("Need a GW16 capture with all GW10–15 scores final")


def validate_chain(records, players):
    last = {}
    for n, w in enumerate(records):
        pool = players[w["gw"]]
        for policy, d in w["choices"].items():
            require(
                d["before"]
                == (last[policy] if n else w["choices"]["projection"]["before"]),
                "Mismatched squad state",
            )
            pre = roster(pool, d["before"])
            bank, hit = check_move(pool, pre, d["outs"], d["ins"])
            require(
                bank == d["after"]["bank"] and hit == d["hit"], "Inconsistent accounts"
            )
            xi = d["lineup"]["xi"]
            held = dict(d["after"]["purchases"])
            require(
                set(held)
                == (set(dict(d["before"]["purchases"])) - set(d["outs"]))
                | set(d["ins"]),
                "Invalid transfer history",
            )
            require(
                len(xi) == len(set(xi)) == 11
                and set(xi) <= set(held)
                and d["lineup"]["captain"] in xi,
                "Invalid XI",
            )
            last[policy] = d["after"]


def run(seeds=range(40, 64), *, cached=False):
    replay_data, risk = prepare()
    model = None if cached else MLX(max_tokens=8)
    identity = (
        dict(model=CFG["student"], revision=CFG["revision"], adapter=None)
        if cached
        else model.identity
    )
    players = {
        g: index(load(p)["players"]) for g, p in history(2026).items() if 10 <= g <= 15
    }
    records = []
    try:
        with experiment(
            "seven-policy",
            seeds=list(seeds),
            model=identity,
            replay_hash=digest(replay_data),
        ) as exp:
            for seed in seeds:
                path = OUT / "seven" / f"{seed}.json"
                config = dict(
                    seed=seed,
                    replay=digest(replay_data),
                    model=identity,
                    version=1,
                )
                if path.exists() and read(path)["config"] == config:
                    row = read(path)["result"]
                else:
                    require(not cached, "Missing matched tournament cache")
                    row = tournament(replay_data, model, seed=seed)
                    save(path, dict(config=config, result=row))
                require(
                    not row["pending"] and len(row["weeks"]) == 6, "Unscored deadline"
                )
                validate_chain(row["decisions"], players)
                confirmed = standings(row["decisions"], 2026)
                require(
                    all(confirmed[k] == row[k] for k in confirmed),
                    "Historical outcomes changed",
                )
                records.append(row)
                print(seed, row["totals"], flush=True)
            exp["valid"] = sum(r["valid_replies"] for r in records)
    finally:
        if model:
            model.close()
    require(
        len(
            {
                digest(r["decisions"][0]["choices"]["projection"]["before"])
                for r in records
            }
        )
        == len(records),
        "Duplicate start",
    )
    public = public_scores(list(range(10, 16)))
    summary = {}
    for k in records[0]["totals"]:
        values = [r["totals"][k] for r in records]
        summary[k] = dict(
            mean=round(mean(values), 3),
            rank_mean=round(
                mean(
                    1 + sum(v > r["totals"][k] for v in r["totals"].values())
                    for r in records
                ),
                3,
            ),
            above_public_sum=sum(v > sum(public.values()) for v in values),
            best=sum(r["totals"][k] == max(r["totals"].values()) for r in records),
            ahead_projection=sum(
                r["totals"][k] > r["totals"]["projection"] for r in records
            ),
            range=[min(values), max(values)],
        )
    report = dict(
        weeks=[w["gw"] for w in records[0]["weeks"]],
        seeds=list(seeds),
        model=identity,
        valid=exp["valid"],
        public_averages=public,
        summary=summary,
        risk=risk,
    )
    save(ROOT / "docs/seven-policies.json", json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cached", action="store_true")
    print(run(cached=parser.parse_args().cached)["summary"])
