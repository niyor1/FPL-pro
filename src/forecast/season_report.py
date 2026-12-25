"""Paired forecasts. Resample whole gameweeks to keep players and methods together."""

from collections import Counter, defaultdict
from itertools import combinations

import numpy as np

from src.core import CFG, require

METHODS = {
    "baseline": "baseline",
    "adjusted": "adjusted",
    "boosted": "prediction",
    "two_stage": "two_stage",
}

DRAWS = 50_000


def fallbacks(rows):
    by_feature = defaultdict(Counter)
    for row in rows:
        for feature, reason in row["fallbacks"].items():
            by_feature[feature][reason] += 1
    return dict(by_feature)


def totals(rows, key):
    errors = np.array([r[key] - r["actual"] for r in rows])
    return [len(rows), np.abs(errors).sum(), errors @ errors]


def metrics(rows, methods=METHODS):
    require(rows, "Empty evaluation population")
    result = dict(n=len(rows))
    for name, key in methods.items():
        n, absolute, squared = totals(rows, key)
        result[name] = dict(mae=float(absolute / n), rmse=float(np.sqrt(squared / n)))
    return result


def weekly_totals(batch, fields=METHODS):
    active = [r for r in batch if r["active"]]
    require(active, "No available players with minutes")
    groups = defaultdict(list)
    for row in active:
        groups[row.get("features", row)["position"]].append(row)
    methods = {}
    for name, key in fields.items():
        picks = [
            r
            for group in groups.values()
            for r in sorted(group, key=lambda r: (-r[key], r["id"]))[:5]
        ]
        methods[name] = [
            *totals(batch, key),
            *totals(active, key),
            len(picks),
            sum(r["actual"] for r in picks),
        ]
    return methods


def aggregate(sums):
    n, absolute, squared, active, active_abs, active_sq, picks, points = sums.T
    return dict(
        all_mae=absolute / n,
        all_rmse=np.sqrt(squared / n),
        active_mae=active_abs / active,
        active_rmse=np.sqrt(active_sq / active),
        top_five=points / picks,
    )


def paired(weeks, draws, seed, methods=METHODS):
    # The first row evaluates the observed sample once. Each other row is a
    # bootstrap draw of weeks with replacement, expressed as multiplicities.
    n = len(weeks)
    counts = np.random.default_rng(seed).multinomial(n, np.full(n, 1 / n), size=draws)
    weights = np.vstack([np.ones(n), counts])
    estimates = {
        name: aggregate(weights @ np.asarray([week[name] for week in weeks]))
        for name in methods
    }
    comparisons = {}
    for b, a in combinations(methods, 2):
        result = {}
        for metric, values in estimates[a].items():
            delta = values - estimates[b][metric]
            result[metric] = dict(
                delta=float(delta[0]),
                ci95=np.quantile(delta[1:], [0.025, 0.975]).tolist(),
            )
        comparisons[f"{a}_minus_{b}"] = result
    return dict(
        unit="gameweek", weeks=n, draws=draws, seed=seed, comparisons=comparisons
    )


def stage_metrics(rows):
    scheduled = [r for r in rows if r["fixtures"]]
    played = [r for r in scheduled if r["appeared"]]
    require(scheduled and played, "Missing appearance observations")
    return dict(
        scheduled=len(scheduled),
        played=len(played),
        brier=float(np.mean([(r["p_play"] - r["appeared"]) ** 2 for r in scheduled])),
        mean_probability=float(np.mean([r["p_play"] for r in scheduled])),
        observed=len(played) / len(scheduled),
        conditional_mae=float(
            np.mean([abs(r["points_if_play"] - r["actual"]) for r in played])
        ),
    )


def report(rows, *, draws=DRAWS, seed=CFG["seed"]):
    groups = defaultdict(list)
    for row in rows:
        groups[row["gw"]].append(row)
    require(groups, "No forecasts")
    weeks = {g: weekly_totals(groups[g]) for g in sorted(groups)}
    picks = sum(week["baseline"][-2] for week in weeks.values())
    return dict(
        stages=stage_metrics(rows),
        all_players=metrics(rows),
        available_with_minutes=metrics([r for r in rows if r["active"]]),
        top_five_per_position={
            name: sum(week[name][-1] for week in weeks.values()) / picks
            for name in METHODS
        },
        picks_per_method=picks,
        fallbacks=fallbacks(rows),
        bootstrap=paired(list(weeks.values()), draws, seed),
        by_week={
            g: dict(
                **metrics(groups[g]),
                fallbacks=fallbacks(groups[g]),
                top_points={name: v[-1] for name, v in week.items()},
            )
            for g, week in weeks.items()
        },
    )
