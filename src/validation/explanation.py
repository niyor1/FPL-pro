"""Constrain user-facing prose to verified statements about the current decision."""

from src.core import encode


def evidence(case):
    best = case["best"]
    alternatives = sorted(
        (r for r in case["cards"] if r["id"] != best["id"]),
        key=lambda r: (-r["xp"], -r["form"], -r["bank"], r["id"]),
    )
    facts = [
        f"Player {best['id']} has {best['points']} season points, form of {best['form']} and {best['xg']} xG.",
        f"Buying player {best['id']} leaves £{best['bank'] / 10:.1f}m in the bank.",
    ]
    if alternatives:
        alt = alternatives[0]
        gap = round(best["xp"] - alt["xp"], 3)
        if gap > 0:
            facts.append(
                f"Player {best['id']} leads player {alt['id']} by {gap} projected points."
            )
        else:
            facts.append(f"Player {alt['id']} has the same projected points.")
        if alt["bank"] > best["bank"]:
            facts.append(
                f"Player {alt['id']} would leave £{(alt['bank'] - best['bank']) / 10:.1f}m more in the bank."
            )
        for key, label in [
            ("xg", "season xG"),
            ("form", "form"),
            ("points", "season points"),
        ]:
            if alt[key] > best[key]:
                facts.append(
                    f"Player {alt['id']} has higher {label} ({alt[key]} versus {best[key]})."
                )
    return facts


def explain_prompt(case):
    return (
        "Explain a verified FPL transfer. Return ONLY JSON with keys id, bank, points, form, xg, xp, reason. "
        "Copy the six numeric fields exactly from the choice. For reason copy ONE entire sentence verbatim "
        "from evidence. Prefer a trade-off in favour of the alternative, otherwise use the projected lead. "
        "No markdown.\nChoice "
        + encode(case["best"])
        + "\nEvidence "
        + encode(evidence(case))
    )


def output_schema(base):
    return {
        **base,
        "properties": {**base["properties"], "reason": {"type": "string"}},
        "required": [*base["required"], "reason"],
    }


def reference(case):
    facts = evidence(case)
    return {**case["best"], "reason": facts[-1]}
