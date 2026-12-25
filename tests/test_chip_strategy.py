"""Chip timing, cross-half availability and the no-chip comparison."""

from itertools import product
from random import Random

import pytest

from src.advisor import advise
from src.core import index
from src.forecast.model import project
from src.generation.scenarios import sample
from src.ingest.demo import demo_snapshot
from src.optimiser import joint
from src.optimiser.plan import DECAY, FT_VALUE
from src.optimiser.timeline import CHIPS, chip_options, timeline


@pytest.fixture
def case():
    snapshot = demo_snapshot()
    squad, _ = sample(index(snapshot["players"]), Random(44), 3)
    return snapshot, squad


def test_auto_matches_exhaustive_schedules_after_hits_and_reserve(case):
    snapshot, squad = case
    players = index(snapshot["players"])
    squad["free_transfers"] = 0
    for pick in squad["picks"]:
        pick["selling_price"] -= 2
    weekly = project(snapshot, 2)
    config = dict(stress=True, ft_value=FT_VALUE, decay=DECAY)
    cost = 2

    def score(plan):
        weeks = plan["weeks"]
        return (
            sum(
                DECAY**i * (w["net"] + w["hit"]) - w["hit"] - cost * bool(w["chip"])
                for i, w in enumerate(weeks)
            )
            + FT_VALUE * weeks[-1]["free_next"]
        )

    scores = []
    for first, second in product((None, *CHIPS), repeat=2):
        if first and first == second:
            continue
        plan = joint.optimise(
            players, squad, weekly, 1, {16: first, 17: second}, **config
        )
        scores.append(score(plan))
    result = timeline(snapshot, squad, 2, 1, "auto", chip_value=cost, **config)
    assert result["chip_strategy"]["complete"]
    assert score(result["plan"]) == pytest.approx(max(scores), abs=0.001)


def test_recommendation_compares_replanned_transfers_and_preserves_squad(case):
    snapshot, squad = case
    squad["used_this_half"] = ["wildcard", "triple", "bench"]
    result = advise(
        snapshot, squad, horizon=2, schedule=dict(chip="auto", chip_value=0)
    )
    comparison = result["comparison"]
    baseline = advise(snapshot, squad, horizon=2, schedule={})["comparison"]["plan"]
    strategy = comparison["chip_strategy"]
    assert strategy["no_chip_net"] == baseline["net_points"]
    assert strategy["gain"] == pytest.approx(
        comparison["plan"]["net_points"] - baseline["net_points"]
    )
    assert strategy["gain"] > 0
    weeks = comparison["plan"]["weeks"]
    assert [w["chip"] for w in weeks].count("freehit") == 1
    owned = {p["id"] for p in squad["picks"]}
    for w in weeks:
        active = (owned - set(w["outs"])) | set(w["ins"])
        assert active == set(w["xi"] + w["bench"])
        if w["chip"] == "freehit":
            assert not w["hit"] and w["free_next"] == w["free"]
        else:
            owned = active


def test_chip_value_matters_only_if_chip_survives_window(case):
    snapshot, squad = case
    squad["used_this_half"] = ["freehit", "wildcard", "bench"]
    for gw, value, chip in [
        (16, 50, None),
        (16, 0, "triple"),
        (19, 50, "triple"),
        (38, 50, "triple"),
    ]:
        snap = snapshot | {
            "gw": gw,
            "fixtures": [
                f | {"event": gw} for f in snapshot["fixtures"] if f["event"] == 16
            ],
        }
        result = timeline(snap, squad, 1, 1, "auto", chip_value=value)
        week = result["plan"]["weeks"][0]
        assert week["chip"] == chip
        if chip:
            assert week["net"] == pytest.approx(
                week["projected"] + project(snap, 1)[week["captain"]][gw] - week["hit"]
            )
        else:
            assert result["chip_strategy"]["gain"] == 0


def test_chips_refresh_and_free_hits_cannot_be_consecutive(case):
    snapshot, squad = case
    assert "freehit" not in chip_options(range(1, 3), set(), False, 0)[1]
    assert "freehit" not in chip_options(range(20, 22), set(), True, 0)[20]
    reset = chip_options(range(19, 21), set(CHIPS), False, 7)
    assert reset[19] == {} and reset[20] == dict.fromkeys(CHIPS, 7)
    snapshot["gw"] = 19
    players = index(snapshot["players"])
    weekly = project(snapshot, 2)
    for name in ("freehit", "bench"):
        options = {g: {name: 0} for g in (19, 20)}
        plan = joint.optimise(players, squad, weekly, 1, {}, chip_options=options)
        count = sum(w["chip"] == name for w in plan["weeks"])
        assert count == (1 if name == "freehit" else 2)


def test_no_chips_or_timeout_returns_ordinary_plan(case, monkeypatch):
    snapshot, squad = case
    expected = timeline(snapshot, squad, 2, 1, planner="joint")["plan"]
    used = squad | {"used_this_half": list(CHIPS)}
    result = timeline(snapshot, used, 2, 1, "auto")
    assert not result["chip_strategy"]["available"]
    assert result["plan"] == expected
    solve = joint.optimise

    def interrupt(*args, **kwargs):
        if kwargs.get("chip_options"):
            raise joint.NoFeasiblePlan()
        return solve(*args, **kwargs)

    monkeypatch.setattr(joint, "optimise", interrupt)
    result = timeline(snapshot, squad, 2, 1, "auto")
    assert result["chip_strategy"]["timed_out"]
    assert not result["chip_strategy"]["complete"]
    assert result["plan"] == expected


@pytest.mark.parametrize("value", [-1, True, 51, "0", float("nan")])
def test_invalid_chip_value(case, value):
    snapshot, squad = case
    with pytest.raises(ValueError, match="chip value"):
        timeline(snapshot, squad, chip="auto", chip_value=value)
