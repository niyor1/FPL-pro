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
    prior = {10: {p["id"]: p | {"minutes": p["minutes"] - 33}}}
    row = season.frame(s, prior)[0]
    assert row["features"]["last_minutes"] == 33
    p.update(event_points=900, ep_next=100)
    assert season.frame(s, prior)[0] == row
    with pytest.raises(ValueError, match="Missing player outcomes"):
        season.labelled([row], {})
    row["fixtures"] = 0
    with pytest.raises(ValueError, match="blank gameweek"):
        season.labelled([row], {p["id"]: dict(points=1, minutes=0)})
    with threadpool_limits(limits=1):
        model = season.fit(
            [
                row | dict(actual=6, fixtures=2, appeared=1),
                row | dict(actual=0, appeared=0),
            ]
        )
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
            yield (
                s,
                {
                    p["id"]: dict(points=int(g >= 11) * 9, minutes=90)
                    for p in s["players"]
                },
            )

    monkeypatch.setattr(season, "season", data)
    s = snapshot(16)
    path = tmp_path / "snapshot.json"
    save(path, s)
    with threadpool_limits(limits=1):
        meta, held_out = season.train()
        assert {r["gw"] for r in held_out} == {11, 12}
        assert all(r["prediction"] == 0 for r in held_out if r["gw"] == 11)
        assert any(r["prediction"] > 0 for r in held_out if r["gw"] == 12)
        assert all(r["two_stage"] == 0 for r in held_out if r["gw"] == 11)
        assert any(r["two_stage"] > 0 for r in held_out if r["gw"] == 12)
        assert meta["conditional_rows"] == meta["fit_rows"]
        model, saved = season.trained_model()
        assert meta == saved
        season.rank_latest({16: path}, model, saved)
    ranked = read(tmp_path / "2026-gw16.json")
    assert len(ranked["players"]) == len(s["players"])
    assert ranked["snapshot"] == s["raw_sha256"]
    assert ranked["fallbacks"]["last_minutes"]["missing_capture"] == len(s["players"])
    assert all("adjusted" in p for p in ranked["players"])
    with monkeypatch.context() as patch:
        patch.setattr(season, "FEATURE_VERSION", meta["feature_version"] + 1)
        with pytest.raises(ValueError, match="Retrain"):
            season.trained_model()
    # Simulate a feature computation edit with no change to names or version.
    original = season.model_inputs()
    monkeypatch.setattr(
        season, "model_inputs", lambda: original | {"feature_code": "changed"}
    )
    with pytest.raises(ValueError, match="Retrain"):
        season.trained_model()


def test_matching_prior_values_and_new_players():
    player = dict(
        id=1,
        minutes=92,
        starts=1,
        total_points=4,
        expected_goals=0.15,
        expected_assists=0.02,
        expected_goals_conceded=1.05,
    )
    prior = {1: {k: str(v) for k, v in player.items()}}
    deadlines.check_previous([player, dict(id=2, minutes=0)], prior)
    with pytest.raises(ValueError, match="expected_goals_conceded"):
        deadlines.check_previous([player | dict(expected_goals_conceded=1.5)], prior)


def schedule(gw, h, a, finished=True):
    return dict(
        team_h=h,
        team_a=a,
        event=gw,
        finished=finished,
        team_h_difficulty=3,
        team_a_difficulty=3,
    )


def small_snapshot():
    s = snapshot(5)
    s["players"] = [
        s["players"][0]
        | dict(
            id=i,
            code=i + 200,
            team=t,
            expected_goals=xg,
            expected_goals_conceded=xgc,
            minutes=180,
            status="a",
        )
        for i, (t, xg, xgc) in enumerate(
            [(1, 2, 11), (1, 1, 22), (2, 6, 11), (3, 1, 33), (4, 2, 44)], 1
        )
    ]
    s["fixtures"] = [
        schedule(1, 1, 2),
        schedule(1, 3, 4),
        schedule(4, 1, 3),
        schedule(4, 2, 4),
        schedule(5, 1, 2, False),
        schedule(5, 3, 1, False),
    ]
    return s


def test_double_opponents_and_team_rates():
    s = small_snapshot()
    two = season.frame(s, {})
    x = two[0]["features"]
    assert x["team_xg"] == x["team_xgc"] == 1.5
    assert x["opponent_xg"] == (3.0 + 0.5) / 2
    assert x["opponent_xgc"] == (0.5 + 1.5) / 2
    assert x["home"] == 0.5
    assert two[-1]["adjusted"] == two[-1]["baseline"] == 0
    # The two fixtures are adjusted independently, without altering the snapshot.
    single = [
        season.frame(s | dict(fixtures=s["fixtures"][:-2] + [f]), {})[0]
        for f in s["fixtures"][-2:]
    ]
    assert single[0]["adjusted"] < single[0]["baseline"]
    assert single[1]["adjusted"] > single[1]["baseline"]
    assert two[0]["adjusted"] == pytest.approx(
        sum(r["adjusted"] for r in single), abs=0.0011
    )
    assert s == small_snapshot()
    for f in s["fixtures"][-2:]:
        f.update(team_h_difficulty=5, team_a_difficulty=5)
    changed = season.frame(s, {})[0]
    assert changed["baseline"] != two[0]["baseline"]
    assert changed["adjusted"] == two[0]["adjusted"]


def test_no_future_strength_or_results():
    s = small_snapshot()
    orig = season.frame(s, {})
    s["fixtures"].append(schedule(6, 1, 3, False))
    assert season.frame(s, {}) == orig
    s["fixtures"][-1]["finished"] = True
    with pytest.raises(ValueError, match="Result in forecast window"):
        season.frame(s, {})


def test_recent_minutes_count_matches_and_record_fallbacks():
    s = small_snapshot()
    p = s["players"][0]
    s["fixtures"].append(schedule(4, 1, 4))
    old = {1: p | dict(minutes=30)}
    row = season.frame(s, {4: old})[0]
    assert row["features"]["last_minutes"] == 75
    assert row["features"]["recent_minutes"] == row["features"]["minutes"] == 60
    assert row["fallbacks"] == {"recent_minutes": "missing_capture"}
    assert season.frame(s, {4: {}})[0]["fallbacks"]["last_minutes"] == "new_player"
    old[1]["team"] = 4
    assert season.frame(s, {4: old})[0]["fallbacks"]["last_minutes"] == "changed_team"
    old[1]["code"] = 5555
    with pytest.raises(ValueError, match="identity"):
        season.frame(s, {4: old})


def test_no_fixture_uses_season_rate_and_invalid_deltas_are_visible():
    s = small_snapshot()
    p = s["players"][0]
    prior = {4: {1: p | dict(minutes=500)}}
    assert (
        season.frame(s, prior)[0]["fallbacks"]["last_minutes"] == "inconsistent_minutes"
    )
    s["fixtures"][2]["event"] = 3
    row = season.frame(s, prior)[0]
    assert row["features"]["last_minutes"] == 90
    assert row["fallbacks"]["last_minutes"] == "no_matches"


def test_reject_previous_capture_recorded_after_current(tmp_path):
    current = snapshot(9)
    old = snapshot(8)
    paths = {g: tmp_path / f"{g}.json" for g in (8, 9)}
    save(paths[9], current)
    save(paths[8], old | dict(captured=current["captured"]))
    with pytest.raises(ValueError, match="Invalid previous"):
        season.current(9, paths)


def test_paired_intervals_use_weekly_draws_and_pooled_errors():
    rows = []
    for g, n in [(11, 6), (12, 12)]:
        for i in range(n):
            rows.append(
                dict(
                    gw=g,
                    id=i,
                    active=True,
                    features=dict(position=1),
                    baseline=0,
                    adjusted=0,
                    prediction=int(i == 5),
                    two_stage=0,
                    fixtures=1,
                    appeared=1,
                    p_play=1.0,
                    points_if_play=0,
                    fallbacks={},
                    actual=10 if i == 5 and g == 11 else 0,
                )
            )
    result = season.report(rows, draws=1000, seed=4)
    assert result == season.report(rows, draws=1000, seed=4)
    assert result["picks_per_method"] == 10
    paired = result["bootstrap"]["comparisons"]
    assert paired["adjusted_minus_baseline"]["active_rmse"] == dict(
        delta=0, ci95=[0, 0]
    )
    delta = paired["boosted_minus_baseline"]
    assert delta["top_five"] == dict(delta=1, ci95=[0, 2])
    assert delta["active_rmse"]["delta"] == pytest.approx(
        (82 / 18) ** 0.5 - (100 / 18) ** 0.5
    )
    assert result["top_five_per_position"] == dict(
        baseline=0, adjusted=0, boosted=1, two_stage=0
    )


def test_appearance_is_minutes_and_double_points_are_weekly():
    # Two minutes-positive players (one scores zero) and two non-appearances.
    row = season.frame(small_snapshot(), {})[0]
    inputs = [row | dict(id=i) for i in range(4)]
    labels = {
        i: dict(points=pts, minutes=m)
        for i, (pts, m) in enumerate([(8, 150), (0, 1), (0, 0), (-1, 0)])
    }
    training = season.labelled(inputs, labels)
    assert [r["appeared"] for r in training] == [1, 1, 0, 0]
    with threadpool_limits(limits=1):
        model = season.fit(training)
        pred, blank = season.predict(model, [row, row | dict(fixtures=0)])
    assert pred["p_play"] == pytest.approx(0.5)
    assert pred["points_if_play"] == pytest.approx(4)
    assert pred["two_stage"] == 2
    assert blank["two_stage"] == blank["p_play"] == blank["points_if_play"] == 0
    with pytest.raises(ValueError, match="Invalid minutes"):
        season.labelled([row], {row["id"]: dict(minutes=-1, points=0)})
