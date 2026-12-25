"""Synthetic multi-week forecasts, immutable deadline decisions and paired scoring."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from src.backtesting import horizon_league as replay
from src.backtesting import horizon_live as live
from src.backtesting import league
from src.backtesting.forecast_league import decision
from src.core import digest, read, save
from src.forecast import horizon
from src.ingest.demo import demo_snapshot
from src.optimiser.rules import QUOTAS
from src.tracking import connection


def test_fixture_revisions_do_not_backdate_or_count_a_reschedule_twice(monkeypatch):
    pinned = read(horizon.SCHEDULE)
    assert sum(len(v) for v in pinned.values()) == 105
    for origin, values in pinned.items():
        assert list(map(int, values)) == list(horizon.targets(int(origin)))[1:]

    def fake(target, rev, name, future):
        assert (
            future
            and name == "fixtures"
            and rev == dict(sha="origin", fixtures=pinned["33"][str(target)])
        )
        if target == 34:
            return [
                dict(
                    gameweek="34",
                    home_team="90",
                    away_team="43",
                    finished="False",
                    home_score="",
                    away_score="",
                )
            ]
        return []

    monkeypatch.setattr(horizon, "archived", fake)
    s = dict(gw=33, revision="origin", fixtures=[dict(event=33, team_h=90, team_a=43)])
    # GW36's deadline correction must not be added at GW33 either.
    assert horizon.extend(s, pinned) == s


def test_lead_changes_only_future_opponents_and_formula_availability():
    s = demo_snapshot()
    for p in s["players"]:
        p.update(starts=1, expected_goals_conceded=3.0)
    p = s["players"][0]
    p.update(status="s", chance_of_playing_next_round=0, total_points=20)
    rows = horizon.batches(s, {})
    assert list(rows) == [16, 17, 18, 19]
    assert rows[16][0]["adjusted"] == 0 and rows[17][0]["adjusted"] > 0
    assert (
        rows[16][0]["features"]["availability"]
        == rows[19][0]["features"]["availability"]
        == 0
    )
    for key in ("recent_minutes", "minutes", "points", "form", "team_xg"):
        assert rows[16][0]["features"][key] == rows[19][0]["features"][key]
    s["fixtures"] = [f for f in s["fixtures"] if f["event"] != 19]
    new = horizon.batches(s, {})
    assert new[17] == rows[17] and new[19][0]["fixtures"] == 0
    assert list(horizon.targets(37)) == [37, 38]


def test_training_waits_for_the_target_and_inference_handles_blanks():
    row = dict(
        id=1, features={"feature": 1}, fixtures=1, adjusted=1, baseline=1, active=True
    )
    pending = {6: {1: [row], 4: [row]}, 7: {2: [row]}}
    training = defaultdict(list)
    horizon.mature(pending, training, 6, {1: dict(points=9)})
    assert set(pending) == {7} and set(training) == {1, 4}
    assert training[4][0]["actual"] == 9
    with pytest.raises(ValueError, match="Unfinished"):
        horizon.fit(training[4], 6)

    class Tree:
        def predict(self, x):
            return np.array([3.0])

    models = {k: Tree() for k in (1, 2, 3)}
    frames = {g: [row | dict(fixtures=n)] for g, n in zip((36, 37, 38), (1, 0, 2))}
    assert horizon.predict(models, frames)[0]["direct"] == [3, 0, 6]


def test_only_completed_windows_contribute_to_total_error():
    row = dict(id=1, active=True, direct=[1, 2, 3, 4], adjusted=[2, 2, 2, 2])
    forecasts = {g: [row] for g in (7, 8)}
    results = {g: {1: g - 6} for g in range(7, 11)}
    assert "total" not in replay.errors(forecasts, {7: results[7]})
    scored = replay.errors(forecasts, results)
    assert scored["total"] == dict(
        n=1, direct=dict(mae=0, rmse=0), adjusted=dict(mae=2, rmse=2)
    )
    assert scored["1"]["n"] == 2 and scored["4"]["n"] == 1


def example():
    players = []
    for position, n in QUOTAS.items():
        for _ in range(n + int(position == 4)):
            i = len(players) + 1
            players.append(
                dict(id=i, now_cost=50, team=i, element_type=position, status="a")
            )
    start = dict(purchases=[[i, 50] for i in range(1, 16)], bank=250, free_transfers=1)
    rows = [
        dict(
            id=p["id"],
            active=True,
            baseline=1,
            adjusted=[1] * 4,
            direct=[1, 8, 8, 8] if p["id"] == 16 else [1] * 4,
        )
        for p in players
    ]
    return players, start, rows


def test_future_upside_can_change_todays_purchase_but_not_todays_score():
    players, start, rows = example()
    projections = replay.projections(17, rows)

    def plan(method):
        return decision(
            2026, 17, {p["id"]: p for p in players}, projections[method], start
        )[1]

    short, long = plan("direct_1"), plan("direct_4")
    assert short["ins"] == [] and long["ins"] == [16]
    assert long["projected"] == short["projected"] == 12


@pytest.fixture
def upcoming(monkeypatch, tmp_path):
    players, start, rows = example()
    clock = datetime(2026, 12, 23, tzinfo=timezone.utc)
    s = dict(
        gw=17,
        season=2026,
        players=players,
        raw_sha256="raw",
        captured=clock.isoformat(),
        deadline=(clock + timedelta(hours=1)).isoformat(),
    )
    monkeypatch.setattr(live, "DATA", tmp_path)
    monkeypatch.setattr(live, "REPORT", tmp_path)
    monkeypatch.setattr(live, "FLAG", tmp_path / "horizon-2026.enabled")
    monkeypatch.setattr(live, "SQUADS", 1)
    monkeypatch.setattr(live, "now", lambda: clock)
    monkeypatch.setattr(live, "protocol", lambda: {"model": "a"})
    monkeypatch.setattr(live, "history", lambda year: {s["gw"]: 1})
    monkeypatch.setattr(live, "context", lambda g, paths: (s, {}))
    monkeypatch.setattr(live, "trained", lambda: ({}, {}))
    monkeypatch.setattr(live, "batches", lambda s, prior: rows)
    monkeypatch.setattr(live, "predict", lambda model, frames: frames)
    monkeypatch.setattr(live, "starts", lambda s: [start])
    monkeypatch.setattr(replay, "DATA", tmp_path)
    return s, clock


def test_forward_is_immutable_and_scored_only_after_deadline(
    upcoming, monkeypatch, tmp_path
):
    s, clock = upcoming
    monkeypatch.setattr(league, "OUT", tmp_path)
    assert not league.scheduled_leagues(2026)
    live.FLAG.touch()
    [(schedule, report)] = league.scheduled_leagues(2026)
    schedule(s)
    row = live.freeze(s | dict(raw_sha256="later"))
    assert row["snapshot"] == "raw"
    result = report(2026)
    assert result["pending"] == [17] and "standings" not in result
    assert result["decisions"][0]["digest"] == digest(row)
    save(
        tmp_path / "raw/2026/results/17.json",
        dict(players=[dict(id=i, stats=dict(total_points=2)) for i in range(1, 17)]),
    )
    assert report(2026) == result
    monkeypatch.setattr(live, "now", lambda: clock + timedelta(days=1))
    final = report(2026)
    assert final["standings"]["direct_4"]["net"] == 24
    assert final["paired"]["direct_4_minus_adjusted_4"]["ci95"] is None
    assert final == report(2026)


def test_forward_rechecks_deadline_after_optimising(upcoming, monkeypatch):
    s, clock = upcoming
    times = iter([clock, clock + timedelta(hours=1)])
    monkeypatch.setattr(live, "now", lambda: next(times))
    with pytest.raises(ValueError, match="pre-deadline"):
        live.freeze(s)
    with connection() as db:
        assert not live.records(db)


def test_missed_week_and_changed_protocol(upcoming, monkeypatch):
    s, _ = upcoming
    live.freeze(s)
    s["gw"] = 19
    second = live.freeze(s)
    assert second["missed"] == [18]
    assert second["squads"][0]["direct_4"]["before"]["free_transfers"] == 2
    monkeypatch.setattr(live, "protocol", lambda: {"model": "changed"})
    s["gw"] = 20
    with pytest.raises(ValueError, match="protocol changed"):
        live.freeze(s)
