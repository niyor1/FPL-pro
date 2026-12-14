"""Map supported transfer questions to squad IDs without guessing an ambiguous identity."""

import re

from src.core import index, require


def resolve_question(s, squad, question, default_horizon):
    text = question.strip().strip("?").strip()
    window = re.search(
        r"\s+(?:over|for)\s+(?:the\s+)?(?:next\s+)?(\d+)\s*(?:gameweeks?|gws?|weeks?)$",
        text,
        re.I,
    )
    horizon = default_horizon
    if window:
        horizon = int(window.group(1))
        text = text[: window.start()].strip()
    match = re.fullmatch(
        r"(?:(?:who (?:should|could|can) (?:i|we) (?:buy|sign) (?:in place of|instead of|for))|(?:(?:who )?(?:(?:should|can|could) (?:i|we) )?(?:sell|replace|transfer out))|(?:who (?:can|could|should) replace))\s+(.+?)(?:\s+with)?",
        text,
        re.I,
    )
    require(
        match, "Try “Who should I replace Willock with?” or “Replace #460 for 3 weeks”."
    )
    name = match.group(1).strip().casefold()
    players = index(s["players"])
    ids = [
        p["id"]
        for p in squad["picks"]
        if p["id"] in players
        and name
        in (players[p["id"]]["web_name"].casefold(), str(p["id"]), "#" + str(p["id"]))
    ]
    require(
        len(ids) == 1, "Use the exact squad name or a unique player ID, such as #460."
    )
    return ids[0], horizon
