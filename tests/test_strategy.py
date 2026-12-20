"""The planner values a saved free transfer and discounts later weeks (backlog OPT-01)."""

from random import Random

import pytest

from src.advisor import advise
from src.core import ROOT, index, read
from src.generation.scenarios import sample
from src.ingest.demo import demo_snapshot
from src.optimiser.joint import optimise
from src.optimiser.plan import DECAY, FT_VALUE, solve
from src.optimiser.rules import validate

OUT, BUY = 130, 120  # A legal, affordable swap in the benchmark squad.


@pytest.fixture
def case():
    b = read(ROOT / "examples/benchmark.json")
    players = index(b["players"])
    return players, b["squad"] | dict(free_transfers=1)


def flat(players, weeks, edge):
    """Every player projects 1 point a week, except BUY, who adds `edge` per week.

    BUY then starts and captains, so buying BUY for OUT gains 2 × edge a week.
    """
    return {
        i: {g: 1.0 + (edge[t] if i == BUY else 0.0) for t, g in enumerate(weeks)}
        for i in players
    }


@pytest.mark.parametrize("planner", ["solve", "joint"])
@pytest.mark.parametrize("edge,moves", [(0.25, False), (1.0, True)])
def test_small_gain_rolls_the_transfer(case, planner, edge, moves):
    players, squad = case
    weekly = flat(players, [1], [edge])  # Gains 0.5 or 2.0 points this week.
    if planner == "solve":
        bought = solve(players, squad, weekly, 1, ft_value=1.5)["ins"]
    else:
        bought = optimise(players, squad, weekly, 1, {}, ft_value=1.5)["weeks"][0][
            "ins"
        ]
    assert bool(bought) is moves
    if moves:
        assert bought == [BUY]


@pytest.mark.parametrize("planner", ["solve", "joint"])
def test_neutral_strategy_spends_on_any_gain(case, planner):
    players, squad = case
    weekly = flat(players, [1], [0.25])
    if planner == "solve":
        assert solve(players, squad, weekly, 1)["ins"] == [BUY]
    else:
        assert optimise(players, squad, weekly, 1, {})["weeks"][0]["ins"] == [BUY]


def test_decay_makes_a_marginal_hit_unattractive(case):
    players, squad = case
    squad = squad | dict(free_transfers=0)
    weekly = flat(players, [1, 2], [1.05, 1.05])  # +4.2 over two weeks, −4 hit.
    assert solve(players, squad, weekly, 1)["ins"] == [BUY]
    # Discounted: 2.1 + 0.9 × 2.1 = 3.99, below the certain 4-point hit.
    assert solve(players, squad, weekly, 1, decay=0.9)["ins"] == []


def test_reported_totals_stay_undiscounted(case):
    players, squad = case
    weekly = flat(players, [1, 2], [1.0, 1.0])
    neutral = solve(players, squad, weekly, 1)
    tuned = solve(players, squad, weekly, 1, ft_value=1.5, decay=0.9)
    assert tuned["ins"] == neutral["ins"] == [BUY]
    assert tuned["net_points"] == neutral["net_points"]


def test_joint_values_transfers_left_at_the_end(case):
    players, squad = case
    # A 0.5-point edge in week 2 only. Neutral planning spends a transfer on it.
    # Valuing the transfers left after week 2 keeps both, ending with 3 instead of 2.
    weekly = flat(players, [1, 2], [0.0, 0.25])
    neutral = optimise(players, squad, weekly, 1, {})
    assert sum(len(w["ins"]) for w in neutral["weeks"]) == 1
    plan = optimise(players, squad, weekly, 1, {}, ft_value=1.5)
    assert all(w["ins"] == [] for w in plan["weeks"])
    assert plan["weeks"][-1]["free_next"] == 3


@pytest.mark.parametrize(
    "ft_value,decay", [(-1, 1), (5, 1), (True, 1), ("1", 1), (1, 0), (1, 1.1)]
)
def test_rejects_invalid_strategy(case, ft_value, decay):
    players, squad = case
    weekly = flat(players, [1], [0.0])
    with pytest.raises(ValueError):
        solve(players, squad, weekly, 1, ft_value=ft_value, decay=decay)


def test_dashboard_plan_reports_this_week_separately():
    demo = demo_snapshot()
    squad, _ = sample(index(demo["players"]), Random(44), 3)
    validate(index(demo["players"]), squad)
    comparison = advise(demo, squad, horizon=3, limit=1, schedule={})["comparison"]
    plan, hold = comparison["plan"], comparison["hold"]
    assert comparison["strategy"] == dict(ft_value=FT_VALUE, decay=DECAY)
    assert comparison["gain_now"] == round(
        plan["weeks"][0]["net"] - hold["weeks"][0]["projected"], 3
    )
    assert comparison["moves"] == sum(len(w["ins"]) for w in plan["weeks"])
