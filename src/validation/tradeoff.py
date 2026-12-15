"""Select one supported comparison. Only Python renders player and financial facts."""

import json
from math import isfinite
from random import Random

from src.core import digest, encode, require
from src.validation.claims import unique

FIELDS = ("bank", "form", "xg", "points")
FALLBACK = "projection"
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"metric": {"type": "string", "enum": [*FIELDS, FALLBACK]}},
    "required": ["metric"],
}


def validate_card(row):
    require(
        type(row) is dict and set(row) == {"id", "xp", *FIELDS},
        "Incomplete or unexpected player evidence",
    )
    require(
        all(type(row[k]) is int for k in ("id", "bank", "points"))
        and row["id"] > 0
        and row["bank"] >= 0,
        "Invalid ID, bank or points",
    )
    require(
        all(
            type(row[k]) in (float, int) and abs(row[k]) < 10**9 and isfinite(row[k])
            for k in ("form", "xg", "xp")
        )
        and row["xg"] >= 0,
        "Invalid player statistic",
    )


def leaders(case):
    require(
        type(case) is dict and isinstance(case.get("cards"), list) and case["cards"],
        "Missing shortlist",
    )
    gw = case.get("gw", 1)
    require(
        type(gw) is int
        and 1 <= gw <= 38
        and type(case.get("horizon")) is int
        and 1 <= case["horizon"] <= 39 - gw,
        "Invalid comparison horizon",
    )
    validate_card(case.get("best"))
    for row in case["cards"]:
        validate_card(row)
    cards = sorted(
        case["cards"], key=lambda p: (-p["xp"], -p["form"], -p["bank"], p["id"])
    )
    require(
        cards and cards[0] == case["best"], "Choice disagrees with ranked shortlist"
    )
    require(len({p["id"] for p in cards}) == len(cards), "Duplicate candidate")
    return cards[0], cards[1] if len(cards) > 1 else None


def eligible(case):
    best, other = leaders(case)
    return tuple(k for k in FIELDS if other and other[k] > best[k]) or (FALLBACK,)


def select(case, raw):
    try:
        response = json.loads(raw, object_pairs_hook=unique)
    except (TypeError, ValueError, RecursionError):
        return None
    if type(response) is not dict or set(response) != {"metric"}:
        return None
    metric = response["metric"]
    return metric if metric in eligible(case) else None


def prompt(case, *, teacher=False, reverse=False):
    best, other = leaders(case)
    text = (
        "Explain this verified FPL choice. Select the runner-up's most useful advantage. "
        "Return only JSON with one key metric. Choose bank (more money left in tenths), "
        "form, xg (season xG), or points (season points) only if strictly higher for the runner-up. "
        "Choose projection only if no advantage exists. xp is forecast points. "
        "Consider flexibility, the size of the difference and the forecast horizon.\n"
        + encode(dict(weeks=case["horizon"], choice=best, runner_up=other))
    )
    if teacher:
        options = list(eligible(case))
        Random(digest(text)).shuffle(options)
        if reverse:
            options.reverse()
        text += "\nSelect one of these verified metrics. Ignore list order. " + encode(
            options
        )
    return text


def render(case, metric):
    require(metric in eligible(case), "Unsupported comparison")
    best, other = leaders(case)
    if not other:
        return f"Player {best['id']} is the only eligible replacement."
    alt = f"Player {other['id']}"
    if metric == "bank":
        return f"{alt} would leave £{(other['bank'] - best['bank']) / 10:.1f}m more in the bank."
    if metric == FALLBACK:
        gap = round(best["xp"] - other["xp"], 3)
        if gap == 0:
            return f"{alt} has the same projected points."
        return (
            f"Player {best['id']} leads player {other['id']} by {gap} projected points."
        )
    label = {"xg": "season xG", "points": "season points", "form": "form"}[metric]
    return f"{alt} has higher {label} ({other[metric]} versus {best[metric]})."


def checked_choice(case, model, *, teacher):
    """Require an order-invariant teacher vote. Student output is checked blind."""
    options = eligible(case)
    if len(options) == 1:
        return dict(success=False, metric=None, reason="single option")
    raw, _ = model(prompt(case, teacher=teacher))
    metric = select(case, raw)
    if metric is None:
        return dict(success=False, metric=None, reason="unsupported answer")
    if teacher:
        other, _ = model(prompt(case, teacher=True, reverse=True))
        if select(case, other) != metric:
            return dict(success=False, metric=None, reason="inconsistent answers")
    return dict(success=True, metric=metric)
