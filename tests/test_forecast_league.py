"""Synthetic squad tests with identical prices, forecasts and transfers across methods."""

import pytest

from src.backtesting import forecast_league as league
from src.backtesting.league import roster
from src.core import digest, read, save
from src.optimiser.rules import QUOTAS, validate


def setup_squad():
    players = {}
    bought = []
    for pos, quota in QUOTAS.items():
        for _ in range(quota):
            i = len(players) + 1
            players[i] = dict(id=i, now_cost=50, team=i, element_type=pos, status="a")
            bought.append([i, 50])
    for i in (16, 17):
        players[i] = dict(id=i, now_cost=50, team=i, element_type=4, status="a")
    return players, dict(purchases=bought, bank=250, free_transfers=1)


def values(players, g):
    return {i: {g: float(i if i >= 16 else 1)} for i in players}


def test_hit_captain_and_top_up():
    players, start = setup_squad()
    after, line, held = league.decision(2025, 15, players, values(players, 15), start)
    assert line["ins"] == [16, 17] and len(line["outs"]) == 2
    assert line["hit"] == 4 and line["captain"] == 17
    assert line["free_next"] == after["free_transfers"] == 5
    assert all(i < 16 for i in held["xi"])
    assert line["bank"] == 250
    assert len(validate(players, roster(players, after))) == 15
    normal, _, _ = league.decision(2026, 15, players, values(players, 15), start)
    assert normal["free_transfers"] == 1


def test_club_change_can_hold_but_purchase_must_repair():
    players, start = setup_squad()
    for i in (12, 13, 14, 15):
        players[i]["team"] = 1_000
    with pytest.raises(ValueError, match="club limit"):
        roster(players, start)
    same = {i: {22: 1.0} for i in players}
    after, held, _ = league.decision(2025, 22, players, same, start)
    assert not held["ins"] and after["free_transfers"] == 2
    after, line, _ = league.decision(2025, 22, players, values(players, 22), start)
    assert set(line["outs"]) & {12, 13, 14, 15}
    assert roster(players, after)["bank"] == 250


def test_league_never_uses_results_to_select():
    players, start = setup_squad()
    rounds = {
        g: (players, {m: values(players, g) for m in league.METHODS}) for g in (14, 15)
    }
    results = {g: {i: 0 for i in players} for g in rounds}
    before = league.replay(2025, rounds, results, start)
    results[14][17] = 10
    after = league.replay(2025, rounds, results, start)
    assert before["hold"] == after["hold"]
    for name in league.METHODS:
        first, second = after[name]
        assert first["net"] == first["gain"] == 16
        assert second == before[name][1]
        assert not second["ins"]
        assert first["xi"] == before[name][0]["xi"]
        assert first["ins"] == before[name][0]["ins"]
    assert start == setup_squad()[1]
    summary = league.summarize([after, after])
    assert summary["paired"]["two_stage_minus_baseline"]["ci95"] == [0, 0]
    assert summary["standings"]["two_stage"]["net"] == 16
    assert summary["standings"]["two_stage"]["wins_vs_hold"] == 2


def test_replay_requires_matching_snapshots_and_predictions(tmp_path, monkeypatch):
    snapshots = {}
    forecasts = []
    for g in range(7, 16):
        snapshots[g] = tmp_path / f"{g}.json"
        save(
            snapshots[g],
            dict(
                season=2026,
                gw=g,
                players=[dict(id=1)],
                captured="2026-01-01",
                deadline="2026-01-02",
            ),
        )
        forecasts.append(
            dict(id=1, gw=g, actual=2, **{key: 0 for key in league.METHODS.values()})
        )
    monkeypatch.setattr(league, "REPORT", tmp_path)
    monkeypatch.setattr(league, "history", lambda season: snapshots)
    inputs = dict(captures={7: "example"})
    monkeypatch.setattr(league, "evaluation_inputs", lambda paths: inputs)
    report = dict(
        model=league.model_inputs(),
        retrospective=dict(forecast_digest=digest(forecasts)),
        retrospective_inputs=inputs,
    )
    save(tmp_path / "summary.json", report)
    saved = read(tmp_path / "summary.json")
    save(
        tmp_path / "retrospective.json",
        dict(model=report["model"], forecasts=forecasts),
    )
    _, rounds, _ = league.forecast_weeks(2026, saved)
    assert list(rounds) == list(range(7, 16))
    inputs["captures"][7] = "different"
    with pytest.raises(ValueError, match="Evaluation data changed"):
        league.forecast_weeks(2026, saved)
    forecasts[0]["actual"] = 4
    save(
        tmp_path / "retrospective.json",
        dict(model=report["model"], forecasts=forecasts),
    )
    with pytest.raises(ValueError, match="Forecast inputs changed"):
        league.forecast_weeks(2026, saved)
