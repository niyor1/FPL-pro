"""Offline regressions for the 2025/26 one-week model."""

import pytest
from threadpoolctl import threadpool_limits

from src.core import read, save
from src.forecast import season
from src.ingest import deadlines
from src.ingest.demo import demo_snapshot


def test_pinned_weeks_and_input_guards(tmp_path, monkeypatch):
    manifest = read(deadlines.MANIFEST)
    assert set(map(int, manifest)) == set(range(1, 39))
    rev = manifest["2"]
    with pytest.raises(ValueError, match="after deadline"):
        deadlines.load_week((2, rev, rev["commit_time"]))
    monkeypatch.setattr(deadlines, "CACHE", tmp_path)
    save(tmp_path / rev["sha"] / "playerstats.csv", "altered")
    with pytest.raises(ValueError, match="digest mismatch"):
        deadlines.archived(2, rev, "playerstats")
    with pytest.raises(ValueError, match="Prior minutes"):
        deadlines.check_previous([dict(id=1, minutes=180)], {1: dict(minutes=90)})


@pytest.mark.parametrize(("g", "label"), [(11, 11), (12, 11)])
def test_dated_player_data(g, label, monkeypatch):
    person = dict(player_id="1", player_code="33", team_code="5", position="Forward")
    stats = dict(
        id="1",
        chance_of_playing_next_round="",
        now_cost="7.2",
        form="4.1",
        status="a",
        starts="5",
        minutes="480",
        total_points="24",
        expected_goals="1.4",
        expected_assists="0.5",
        expected_goals_conceded="4.2",
        event_points="999",
    )
    data = dict(
        fixtures=[],
        players=[person],
        playerstats=[stats | dict(gw=label), dict(gw=label - 1)],
    )
    monkeypatch.setattr(deadlines, "archived", lambda g, r, name: data[name])
    _, [p] = deadlines.load_week(
        (g, {"commit_time": "2025-10-02T09:00:00Z"}, "2025-10-02T10:00:00Z")
    )
    assert (p["team"], p["element_type"], p["now_cost"]) == (5, 4, 72)
    assert p["chance_of_playing_next_round"] is None
    assert "event_points" not in p


def test_fixture_corrections_and_future_results():
    row = dict(
        gameweek="31",
        home_team="43",
        away_team="31",
        home_score="",
        away_score="",
        finished="False",
    )
    assert deadlines.fixtures(31, [row]) == []
    assert len(deadlines.fixtures(33, [])) == 3
    assert deadlines.fixtures(36, [])[0]["team_a"] == 31
    with pytest.raises(ValueError, match="upcoming fixture"):
        deadlines.fixtures(31, [row | dict(home_score="0")])


def snapshot(g):
    s = demo_snapshot()
    s["gw"] = g
    for p in s["players"]:
        p.update(starts=3, expected_goals_conceded=4.0)
    for f in s["fixtures"]:
        f["finished"] = f["event"] < g
    return s


def test_targets_cannot_enter_features_and_blank_is_zero():
    s = snapshot(11)
    p = s["players"][0]
    prior = {10: {p["id"]: {"minutes": p["minutes"] - 33}}}
    row = season.frame(s, prior)[0]
    assert row["features"]["last_minutes"] == 33
    p.update(event_points=900, ep_next=100)
    assert season.frame(s, prior)[0] == row
    with pytest.raises(ValueError, match="Missing player outcomes"):
        season.labelled([row], {})
    row["fixtures"] = 0
    with pytest.raises(ValueError, match="blank gameweek"):
        season.labelled([row], {p["id"]: 1})
    with threadpool_limits(limits=1):
        model = season.fit([row | dict(actual=6, fixtures=2), row | dict(actual=0)])
        assert [
            r["prediction"]
            for r in season.predict(model, [row | dict(fixtures=n) for n in (0, 1, 2)])
        ] == [0, 3, 6]


def test_training_and_inference_are_separate(tmp_path, monkeypatch):
    monkeypatch.setattr(season, "MODEL", tmp_path / "points.joblib")
    monkeypatch.setattr(season, "REPORT", tmp_path)
    monkeypatch.setattr(season, "PARAMETERS", season.PARAMETERS | dict(max_iter=3))

    def data():
        for g in range(2, 13):
            s = snapshot(g)
            yield s, {p["id"]: int(g >= 11) * 9 for p in s["players"]}

    monkeypatch.setattr(season, "season", data)
    s = snapshot(16)
    path = tmp_path / "snapshot.json"
    save(path, s)
    with threadpool_limits(limits=1):
        meta, held_out = season.train()
        assert {r["gw"] for r in held_out} == {11, 12}
        assert all(r["prediction"] == 0 for r in held_out if r["gw"] == 11)
        assert any(r["prediction"] > 0 for r in held_out if r["gw"] == 12)
        model, saved = season.trained_model()
        assert meta == saved
        season.rank_latest({16: path}, model, saved)
    ranked = read(tmp_path / "2026-gw16.json")
    assert len(ranked["players"]) == len(s["players"])
    assert ranked["snapshot"] == s["raw_sha256"]
