"""Closed-loop replay harness (backlog EVAL-01) on synthetic snapshots and results."""

import math
from datetime import datetime, timedelta

import pytest

from src.backtesting.closed_loop import (
    expected_points,
    paired,
    poisson_floor_half,
    policy,
    replay,
    score,
    summary,
)
from src.backtesting.league import roster
from src.core import ROOT, index, read
from src.ingest.run import normalise
from src.optimiser.rules import check_move

WEEKS = [1, 2, 3]


def record(pos, minutes=90, goals=0, assists=0, conceded=0, xg=0.0, xa=0.0, xgc=0.0):
    clean = int(minutes >= 60 and conceded == 0 and pos != 4)
    points = dict(
        minutes=2 if minutes >= 60 else (1 if minutes else 0),
        goals_scored=goals * {1: 10, 2: 6, 3: 5, 4: 4}[pos],
        assists=3 * assists,
        clean_sheets=clean * {1: 4, 2: 4, 3: 1, 4: 0}[pos],
        goals_conceded=-(conceded // 2) if pos <= 2 else 0,
    )
    values = dict(
        minutes=minutes,
        goals_scored=goals,
        assists=assists,
        clean_sheets=clean,
        goals_conceded=conceded,
    )
    parts = [
        dict(identifier=k, points=v, value=values[k], points_modification=0)
        for k, v in points.items()
        if v or k == "minutes"
    ]
    return dict(
        stats=dict(
            minutes=minutes,
            total_points=sum(points.values()),
            expected_goals=f"{xg:.2f}",
            expected_assists=f"{xa:.2f}",
            expected_goals_conceded=f"{xgc:.2f}",
        ),
        explain=[dict(fixture=1, stats=parts)] if minutes else [],
    )


@pytest.fixture
def season():
    b = read(ROOT / "examples/benchmark.json")
    names = sorted({p["team"] for p in b["players"]})
    for p in b["players"]:
        p["team"] = names.index(p["team"]) + 1
    teams = [dict(id=i + 1, short_name=n) for i, n in enumerate(names)]
    deadline = {g: datetime(2026, 8, 13) + timedelta(days=7 * g) for g in range(1, 6)}
    snapshots, results = {}, {}
    for g in WEEKS:
        boot = dict(
            teams=teams,
            elements=b["players"],
            events=[
                dict(id=k, is_next=k == g, deadline_time=f"{d:%Y-%m-%dT10:00:00Z}")
                for k, d in deadline.items()
            ],
        )
        fixtures = [
            dict(
                id=g * 100 + i,
                event=g,
                team_h=i + 1,
                team_a=(i + 1) % len(teams) + 1,
                team_h_difficulty=3,
                team_a_difficulty=3,
                finished=False,
                started=False,
            )
            for i in range(len(teams))
        ]
        captured = deadline[g].replace(tzinfo=datetime.now().astimezone().tzinfo)
        snapshots[g] = normalise(boot, fixtures, captured - timedelta(days=1), "test")
        results[g] = {
            p["id"]: record(
                p["element_type"],
                goals=int((p["id"] + g) % 7 == 0),
                xg=((p["id"] * g) % 5) / 10,
                xa=((p["id"] + g) % 4) / 10,
                xgc=1.0,
                conceded=(p["id"] + g) % 3,
            )
            for p in b["players"]
        }
    squad = b["squad"]
    start = dict(
        purchases=[[p["id"], p["selling_price"]] for p in squad["picks"]],
        bank=squad["bank"],
        free_transfers=1,
    )
    return snapshots, results, start


def test_poisson_floor_half_matches_closed_form():
    for rate in (0.0, 0.4, 1.3, 3.0):
        exact = (rate - (1 - math.exp(-2 * rate)) / 2) / 2
        assert poisson_floor_half(rate) == pytest.approx(exact, abs=1e-9)


def test_expected_points_replaces_only_luck():
    actual = record(2, goals=1, conceded=0, xg=0.3, xa=0.1, xgc=0.5)
    assert actual["stats"]["total_points"] == 2 + 6 + 4
    want = 2 + 6 * 0.3 + 3 * 0.1 + 4 * math.exp(-0.5) - poisson_floor_half(0.5)
    assert expected_points(2, actual) == pytest.approx(want)
    # A forward who did not play keeps the actual zero.
    assert expected_points(4, record(4, minutes=0)) == 0.0
    # Under 60 minutes there is no clean sheet to expect.
    sub = record(3, minutes=30, xg=0.2, xgc=0.4)
    assert expected_points(3, sub) == pytest.approx(1 + 5 * 0.2)


def test_expected_points_detects_rule_changes():
    changed = record(4, goals=1)
    changed["explain"][0]["stats"][1]["points"] = 5
    with pytest.raises(ValueError, match="Scoring rule changed"):
        expected_points(4, changed)


def test_hold_policy_scores_xi_only_and_rolls_transfers(season):
    snapshots, results, start = season
    run = replay(snapshots, results, policy("hold"), start, WEEKS)
    assert run["aborted"] is None
    assert [w["free"] for w in run["rows"]] == [1, 2, 3]
    assert all(w["moves"] == 0 and w["hit"] == 0 for w in run["rows"])
    from src.backtesting.decisions import lineup
    from src.forecast.model import project

    s = snapshots[1]
    players = index(s["players"])
    line = lineup(players, {i for i, _ in start["purchases"]}, project(s, 1), 1)
    assert run["rows"][0]["points"] == score(players, line, results[1])["points"]


@pytest.mark.parametrize("name", ["rolling:2:1:1.5:0.9", "joint:2:2", "best:2:1"])
def test_planner_policies_stay_legal_and_roll_state(season, name):
    snapshots, results, start = season
    run = replay(snapshots, results, policy(name), start, WEEKS)
    rows = run["rows"]
    assert run["aborted"] is None and len(rows) == len(WEEKS)
    for now, after in zip(rows, rows[1:]):
        assert after["free"] == min(5, max(0, now["free"] - now["moves"]) + 1)
        assert now["hit"] == 4 * max(0, now["moves"] - now["free"])


def test_selling_price_uses_half_the_rise(season):
    snapshots, _, start = season
    players = index(snapshots[1]["players"])
    i, _ = start["purchases"][0]
    now = players[i]["now_cost"]
    state = start | dict(
        purchases=[[i, now - 3]] + start["purchases"][1:], bank=start["bank"]
    )
    picks = {p["id"]: p["selling_price"] for p in roster(players, state)["picks"]}
    assert picks[i] == now - 3 + 1
    # The replay's budget check uses that price.
    bank, _ = check_move(players, roster(players, state), [], [])
    assert bank == start["bank"]


def test_stops_when_a_held_player_leaves(season):
    snapshots, results, start = season
    i, _ = start["purchases"][0]
    snapshots[2] = snapshots[2] | dict(
        players=[p for p in snapshots[2]["players"] if p["id"] != i]
    )
    run = replay(snapshots, results, policy("hold"), start, WEEKS)
    assert run["aborted"] == 2 and len(run["rows"]) == 1


def test_rejects_snapshot_captured_after_deadline(season):
    snapshots, results, start = season
    snapshots[1] = snapshots[1] | dict(captured="2026-12-31T00:00:00+00:00")
    with pytest.raises(ValueError, match="after its deadline"):
        replay(snapshots, results, policy("hold"), start, WEEKS)


def run(name, seed, points):
    rows = [
        dict(gw=g, points=p, xpoints=p / 2, hit=0, moves=0, free=1)
        for g, p in enumerate(points, 1)
    ]
    return dict(policy=name, seed=seed, rows=rows, aborted=None)


def test_paired_differences_interval_and_power():
    runs = [
        run("a", 0, [3, 5, 4]),
        run("b", 0, [1, 5, 2]),
        run("a", 1, [2, 2, 6]),
        run("b", 1, [2, 4, 2]),
        run("a", 2, [9, 9, 9]) | dict(aborted=2),
    ]
    c = paired(runs, "a", "b", draws=2000)
    # Week means of a − b over squads 0 and 1: +1, −1, +3.
    assert c["weekly"] == [1, -1, 3]
    assert c["total"] == 3 and c["squads"] == 2 and c["ahead"] == 2
    lo, hi = c["interval"]
    assert -3 <= lo <= c["total"] <= hi <= 9
    sd = 2.0
    assert c["weekly_sd"] == sd
    assert c["power_weeks"] == {"1": math.ceil((2.8 * sd) ** 2), "2": 8}
    assert paired(runs, "a", "b", "xpoints", draws=200)["total"] == 1.5
    table = summary(runs)
    assert table["a"]["squads"] == 2 and table["a"]["points"] == 11


@pytest.mark.parametrize("bad", ["greedy:4:1", "joint:4", "rolling:4:1:1:1:1"])
def test_rejects_unknown_policies(bad):
    with pytest.raises(ValueError):
        policy(bad)


def test_policy_presets_and_custom_specs():
    assert policy("hold") is None
    assert policy("joint:6:2") == ("joint", 6, 2, 0.0, 1.0)
    assert policy("rolling:4:1:1.5") == ("rolling", 4, 1, 1.5, 1.0)
    assert policy("rolling-4") == ("rolling", 4, 1, 0.0, 1.0)
