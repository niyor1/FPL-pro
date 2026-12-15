"""Research only. Check explicit claims in original prose without displaying it as advice."""

import re
from decimal import Decimal

from src.core import OUT, digest, encode, save
from src.generation.scenarios import cases
from src.tracking import experiment


def question(case):
    return (
        "Recommend the player with highest xp from the supplied FPL options. Break ties by higher form, higher bank, then smaller ID. "
        "Write a short original explanation of the trade-off with the runner-up. "
        "Begin with Buy #ID. Mention the runner-up as #ID. "
        "Include the projected points difference as gap=N and the winner's bank in integer tenths as bank=N. "
        "Do not add other numbers or outside facts. Options " + encode(case["cards"])
    )


def check(case, text):
    top, other = sorted(
        case["cards"], key=lambda r: (-r["xp"], -r["form"], -r["bank"], r["id"])
    )[:2]
    ids = re.findall(r"#(\d+)\b", text)
    lead = re.match(r"\s*Buy #(\d+)\b", text, re.I)
    gap = Decimal(str(top["xp"])) - Decimal(str(other["xp"]))

    def claim(label, target):
        matches = re.findall(
            rf"\b{label}\s*=\s*(-?\d+(?:\.\d+)?)(?![\w%]|\.\d)", text, re.I
        )
        return len(matches) == 1 and Decimal(matches[0]) == target

    extra = re.sub(r"#\d+|\b(?:gap|bank)\s*=\s*-?\d+(?:\.\d+)?", "", text, flags=re.I)
    flags = dict(
        winner=bool(lead and int(lead[1]) == top["id"]),
        pair=set(ids) == {str(top["id"]), str(other["id"])},
        margin=claim("gap", gap),
        balance=claim("bank", top["bank"]),
        no_extra_numbers=not re.search(r"\d", extra),
    )
    return flags | dict(all_numeric_checks=all(flags.values()))


def evaluate(model, items):
    rows = []
    for c in items:
        if len(c["cards"]) < 2:
            continue
        text = question(c)
        answer, _ = model(text)
        rows.append(dict(prompt=text, output=answer, checks=check(c, answer)))
    summary = {k: sum(r["checks"][k] for r in rows) for k in rows[0]["checks"]}
    return dict(model=model.identity, n=len(rows), summary=summary, rows=rows)


if __name__ == "__main__":
    from src.inference.models import MLX

    tasks = list(cases(2026, [14, 15], 20, seed=8731))
    model = MLX()
    with experiment(
        "reasoning", model=model.identity, inputs=digest(tasks), sample_seed=8731
    ) as run:
        result = evaluate(model, tasks)
        run["metrics"] = result["summary"]
    save(OUT / "reasoning-2026.json", result)
    print(result["summary"])
