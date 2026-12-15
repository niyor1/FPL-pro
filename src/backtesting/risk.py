"""Estimate one-week gain distributions from earlier realised transfer errors."""

from random import Random
from statistics import mean

import numpy as np

from src.core import CFG, OUT, digest, read, require, save
from src.tracking import experiment


def moves(fold):
    for pick in fold["picks"]:
        selected = pick["selected"]["projection"]
        decisions = pick["decisions"]
        yield decisions[selected] if selected in decisions else decisions[str(selected)]


def simulate(gain, past, seed, draws=2000):
    """Sample a week uniformly, then an error from its nearest gain quartile."""
    require(len(past) >= 3, "Insufficient prior weeks")
    rng = Random(seed)
    groups = []
    for week in past:
        rows = sorted(week, key=lambda r: abs(r["projected_gain"] - gain))
        groups.append(
            [
                r["realised_gain"] - r["projected_gain"]
                for r in rows[: max(1, len(rows) // 4)]
            ]
        )
    simulated = [gain + rng.choice(rng.choice(groups)) for _ in range(draws)]
    return dict(
        low=float(np.quantile(simulated, 0.1)),
        high=float(np.quantile(simulated, 0.9)),
        average=mean(simulated),
        improve=mean(v > 0 for v in simulated),
    )


def evaluate(replay, draws=2000):
    require(replay["horizon"] == 1, "Only one-week outcomes supported")
    rows = []
    previous = {}
    for fold in replay["folds"]:
        gw = fold["gw"]
        train = [g for g in fold["train"] if g < gw and g in previous]
        if len(train) >= 3:
            past = [previous[g] for g in train]
            base = mean(r["realised_gain"] > 0 for week in past for r in week)
            # Re-estimate interval width only from previously scored, completed
            # weeks. Retain the raw interval for a paired coverage audit.
            errors = [
                max(
                    r["forecast"]["low"] - r["actual"],
                    r["actual"] - r["forecast"]["high"],
                )
                for r in rows
                if r["gw"] in train
            ]
            pad = (
                max(0.0, float(np.quantile(errors, 0.8, method="higher")))
                if errors
                else None
            )
            for n, m in enumerate(moves(fold)):
                forecast = simulate(
                    m["projected_gain"], past, f"{CFG['seed']}/{gw}/{n}", draws
                )
                decisions = dict(
                    conservative=forecast["low"] > 0,
                    balanced=forecast["average"] > 0,
                    aggressive=forecast["high"] > 0,
                    positive_projection=m["projected_gain"] > 0,
                    always=True,
                )
                rows.append(
                    dict(
                        gw=gw,
                        case=n,
                        train=train,
                        base=base,
                        forecast=forecast,
                        decisions=decisions,
                        padding=pad,
                        actual=m["realised_gain"],
                    )
                )
        previous[gw] = list(moves(fold))
    require(rows, "Need at least four scored weeks")
    policies = {}
    for policy in rows[0]["decisions"]:
        gains = [r["actual"] if r["decisions"][policy] else 0 for r in rows]
        policies[policy] = dict(
            moves=sum(r["decisions"][policy] for r in rows),
            gain=round(mean(gains), 3),
            losses=sum(g < 0 for g in gains),
        )
    summary = dict(
        n=len(rows),
        weeks=sorted({r["gw"] for r in rows}),
        draws=draws,
        brier=round(
            mean((r["forecast"]["improve"] - (r["actual"] > 0)) ** 2 for r in rows), 4
        ),
        base_brier=round(mean((r["base"] - (r["actual"] > 0)) ** 2 for r in rows), 4),
        coverage80=round(
            mean(
                r["forecast"]["low"] <= r["actual"] <= r["forecast"]["high"]
                for r in rows
            ),
            4,
        ),
        policies=policies,
    )
    adjusted = [r for r in rows if r["padding"] is not None]
    if adjusted:

        def covered(r, pad):
            return (
                r["forecast"]["low"] - pad <= r["actual"] <= r["forecast"]["high"] + pad
            )

        summary["adjustment"] = dict(
            n=len(adjusted),
            weeks=sorted({r["gw"] for r in adjusted}),
            raw=mean(covered(r, 0) for r in adjusted),
            adjusted=mean(covered(r, r["padding"]) for r in adjusted),
            mean_added_width=round(mean(2 * r["padding"] for r in adjusted), 3),
        )
    return dict(summary=summary, rows=rows)


if __name__ == "__main__":
    replay = read(OUT / "replay-2026-1.json")
    with experiment("risk", replay_hash=digest(replay), draws=2000) as run:
        result = evaluate(replay)
        run["metrics"] = result["summary"]
    save(OUT / "risk-2026.json", result)
    print(result["summary"])
