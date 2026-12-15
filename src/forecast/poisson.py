"""Partial event-based benchmark under Poisson scoring and conceding assumptions."""

from math import exp, log


def expected(player, profile):
    pos = player["element_type"]
    goal_points = (0, 10, 6, 5, 4)[pos]
    clean_points = (0, 4, 4, 1, 0)[pos]
    # Two full-match equivalents of shrinkage, especially for short appearances.
    per90 = (
        goal_points * float(player["expected_goals"])
        + 3 * float(player["expected_assists"])
    ) / (player["minutes"] / 90 + 2)
    total = 0.0
    for f in profile["fixtures"]:
        apps = f["start"] + f["sub"]
        total += apps + f["sixty"]
        total += per90 * f["minutes"] / 90 * f["team_xg"] / 1.5
        total += clean_points * f["sixty"] * f["clean_sheet"]
        if pos in (1, 2) and apps > 0:
            # For N ~ Poisson(lambda), E[floor(N/2)] = (lambda - P(N odd))/2.
            intensity = -log(f["clean_sheet"]) * f["minutes"] / (90 * apps)
            total -= apps * (intensity - (1 - exp(-2 * intensity)) / 2) / 2
    return round(total, 3)
