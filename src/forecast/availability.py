"""Pre-deadline availability scenarios. Rates are assumptions, not fitted probabilities."""

import re
from datetime import date

RETURN = re.compile(
    r"(?:expected back|suspended until) (\d{1,2}) ([A-Za-z]{3})\b", re.I
)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def expected_return(player, season):
    match = RETURN.search(player.get("news") or "")
    if not match:
        return None
    day, month = match.groups()
    try:
        m = MONTHS.index(month.lower()) + 1
        return date(season + (m <= 6), m, int(day))
    except ValueError:
        return None


def appearance(p):
    if p["status"] not in ("a", "d"):
        return 0.0
    chance = p.get("chance_of_playing_next_round")
    if chance is None:
        return 0.5 if p["status"] == "d" else 1.0
    return min(1.0, max(0.0, chance / 100))


def availability(p, offset, fixture, season, policy="recovery"):
    """Apply next-round evidence first. Known dates can distinguish two fixtures in one GW."""
    initial = appearance(p)
    if policy == "constant" or p["status"] not in ("a", "d", "i", "s"):
        return initial
    back = expected_return(p, season)
    kickoff = fixture.get("kickoff_time")
    if back and kickoff and p["status"] in ("s", "i"):
        day = date.fromisoformat(kickoff[:10])
        if day < back:
            return 0.0
        if p["status"] == "s":
            return 1.0
        # A projected return date is uncertain. An explicit next-round zero still wins.
        if offset == 0 and p.get("chance_of_playing_next_round") == 0:
            return 0.0
        return min(1.0, 0.5 + (day - back).days / 28)
    if offset == 0:
        return initial
    if p["status"] == "s":
        return 1.0
    # Remaining absence probability halves each week for a doubt and every three for an injury.
    half_life = 3 if p["status"] == "i" else 1
    return 1 - (1 - initial) * 0.5 ** (offset / half_life)
