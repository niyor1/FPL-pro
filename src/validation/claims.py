"""Machine-checkable evidence. Do not treat formatted JSON as proof of correctness."""

import json
import math

from src.core import encode
from src.validation.explanation import evidence, explain_prompt

FIELDS = ("id", "bank", "points", "form", "xg", "xp")
FACTS = ("points", "form", "xg", "xp")
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        k: {"type": "integer" if k in ("id", "bank", "points") else "number"}
        for k in FIELDS
    },
    "required": list(FIELDS),
}


def prompt(case, mode="context"):
    if mode == "explain":
        return explain_prompt(case)
    task = (
        f"FPL GW{case['gw']}. Replace {case['out']} for {case['horizon']} gameweek(s). "
        "Choose highest projected points (xp), ties by higher form, higher bank, then lower id. "
        "Return ONLY one JSON object copying the winning row exactly. Keys in order: id, bank, points, form, xg, xp. "
        "Bank is the remaining balance in tenths. All listed options are legal. No markdown."
    )
    if mode == "blind":
        return task
    if mode == "calculate":
        squad = case["squad"]
        sale = next(
            p["selling_price"] for p in squad["picks"] if p["id"] == case["out"]
        )
        funds = sale + squad["bank"]
        rows = [
            {
                **{k: v for k, v in row.items() if k != "bank"},
                "cost": funds - row["bank"],
            }
            for row in case["cards"]
        ]
        return (
            task.replace(
                "copying the winning row exactly", "for the winning row"
            ).replace("higher bank", "lower cost")
            + f" Compute bank = {squad['bank']} + {sale} - cost. Omit cost.\n"
            + encode(rows)
        )
    if mode == "fixed":
        task += f" Verified choice: {case['best']['id']}."
    return task + "\n" + encode(case["cards"])


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("Duplicate field")
    return d


def assess(case, raw, mode="context"):
    try:
        obj = json.loads(raw, object_pairs_hook=unique)
        if type(obj) is not dict:
            obj = {}
    except (ValueError, TypeError, RecursionError):
        obj = {}

    def numeric(k):
        v = obj.get(k)
        return (type(v) is int and abs(v) < 10**9) or (
            type(v) is float and math.isfinite(v)
        )

    prose = mode == "explain"
    reason_ok = not prose or obj.get("reason") in evidence(case)
    valid = (
        set(obj) == (set(FIELDS) | ({"reason"} if prose else set()))
        and (not prose or isinstance(obj.get("reason"), str))
        and all(
            numeric(k)
            and (SCHEMA["properties"][k]["type"] == "number" or type(obj[k]) is int)
            for k in FIELDS
        )
    )
    row = next(
        (
            r
            for r in case["cards"]
            if type(obj.get("id")) is int and r["id"] == obj["id"]
        ),
        None,
    )
    bank = bool(row and type(obj.get("bank")) is int and row["bank"] == obj["bank"])
    cited = sum(k in obj for k in FACTS)
    correct = sum(bool(row and numeric(k) and row[k] == obj[k]) for k in FACTS)
    optimal = bool(row and row["id"] == case["best"]["id"])
    return dict(
        reason_ok=reason_ok,
        schema=valid,
        legal=row is not None,
        bank=bank,
        optimal=optimal,
        cited=cited,
        correct=correct,
        gap=round(case["best"]["xp"] - row["xp"], 3) if row else None,
        success=bool(
            reason_ok and valid and bank and optimal and correct == len(FACTS)
        ),
    )


def summary(rows):
    n = len(rows)
    if not n:
        return {"n": 0}
    scores = [r["metrics"] for r in rows]
    cited = sum(m["cited"] for m in scores)
    correct = sum(m["correct"] for m in scores)
    gaps = [m["gap"] for m in scores if m["gap"] is not None]
    return dict(
        n=n,
        **{
            k: round(sum(m[k] for m in scores) / n, 4)
            for k in ["schema", "legal", "bank", "optimal", "success"]
        },
        verified_reason=round(sum(m.get("reason_ok", False) for m in scores) / n, 4)
        if rows[0].get("mode") == "explain"
        else None,
        coverage=round(cited / (n * len(FACTS)), 4),
        numeric_error=round(1 - correct / cited, 4) if cited else None,
        mean_gap=round(sum(gaps) / len(gaps), 4) if gaps else None,
        mean_seconds=round(sum(r["seconds"] for r in rows) / n, 3),
    )
