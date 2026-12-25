"""Forecast timing, blended scores, saved comparisons and analytics boundaries."""

import pytest

from src.core import digest, read, save
from src.forecast import phase2
from src.web import analytics


def snapshot(g, mins=720, starts=8, team=1):
    return dict(
        gw=g,
        players=[
            dict(
                id=1,
                code=101,
                team=team,
                minutes=mins,
                starts=starts,
                total_points=32,
                form=3,
            )
        ],
        fixtures=[
            dict(event=t, finished=True, team_h=1, team_a=2) for t in range(1, g)
        ],
    )


def example_row(actual=4):
    return dict(
        id=1,
        active=True,
        baseline=1,
        adjusted=2,
        prediction=4,
        two_stage=6,
        actual=actual,
    )


def test_minutes_and_appearance_profile_uses_only_completed_single_matches():
    s = snapshot(10)
    past = {9: {1: snapshot(9, 720, 8)["players"][0]}}
    unused = phase2.profiles(s, past)[1]
    past[9][1].update(minutes=695)
    sub = phase2.profiles(s, past)[1]
    past[9][1].update(minutes=630, starts=7)
    start = phase2.profiles(s, past)[1]
    assert start["samples"] == 1 and start["start"] > sub["start"]
    assert sub["sub"] > start["sub"] and start["sixty"] > sub["sixty"]
    assert start["scale"] > sub["scale"] > unused["scale"]
    s["fixtures"].append(dict(event=9, finished=True, team_h=1, team_a=3))
    assert phase2.profiles(s, past)[1]["scale"] == 1
    s["fixtures"][-1]["event"] = 10
    with pytest.raises(ValueError, match="Result in forecast"):
        phase2.profiles(s, past)


def test_profile_rejects_identity_change_and_ignores_club_changes():
    s = snapshot(10)
    p = snapshot(9, team=2)["players"][0]
    assert phase2.profiles(s, {9: {1: p}})[1]["samples"] == 0
    with pytest.raises(ValueError, match="identity changed"):
        phase2.profiles(s, {9: {1: p | dict(code=42)}})


def test_fixed_blends_and_formula_controls():
    r = phase2.combine(example_row(), dict(scale=0.5), [0, 0.25, 0.75])
    assert r["minutes_only"] == 0.5 and r["improved"] == 1
    assert [r[k] for k in ("E1", "E2", "E3", "E4")] == [2.5, 5, 3.667, 5.5]
    blank = phase2.combine(
        dict(baseline=0, adjusted=0, prediction=0, two_stage=0),
        dict(scale=1.5),
        [1, 0, 0],
    )
    assert all(blank[k] == 0 for k in phase2.FIELDS.values())


def test_ensemble_fit_never_uses_current_or_retrospective_outcomes():
    snapshots = {g: snapshot(g) for g in (11, 12, 13)}
    batches = {g: [example_row(2)] for g in snapshots}
    first, history, fixed = phase2.enrich(snapshots, batches)
    assert history[11] == phase2.EQUAL
    assert history[12][0] == pytest.approx(1, abs=1e-6)
    assert sum(fixed) == pytest.approx(1) and min(fixed) >= 0
    batches[12][0]["actual"] = 60
    changed, other, _ = phase2.enrich(snapshots, batches)
    assert changed[12][0]["E4"] == first[12][0]["E4"]
    assert other[13] != history[13]
    for batch in batches.values():
        del batch[0]["actual"]
    _, live, _ = phase2.enrich(snapshots, batches, fixed)
    assert all(w == fixed for w in live.values())


def test_saved_phase2_controls_reproduce_original_league():
    report = read(phase2.PUBLIC)
    previous = read(phase2.ROOT / "docs/forecast-league.json")
    assert report["source"] == phase2.source()
    assert report["comparison"] == previous["source"]
    for y in ("2025", "2026"):
        block = report[y]
        for k, old in [
            ("baseline", "baseline"),
            ("C", "boosted"),
            ("D", "two_stage"),
            ("adjusted", "adjusted"),
        ]:
            assert block["standings"][k] == previous[y]["standings"][old]
        for k, v in block["standings"].items():
            assert sum(w["net"][k] for w in block["weekly"].values()) == pytest.approx(
                v["net"]
            )
    assert all(v == report["weights"] for v in report["2026"]["weights"].values())


def test_demo_has_aggregates_only_and_latest_matches_capture(tmp_path, monkeypatch):
    demo = {"source": "demo"}
    assert "forward" not in analytics.route("/analytics/data", demo)
    for path in [
        "/analytics/players",
        "/analytics/replay/2026/7",
        "/analytics/replay/forward/17",
    ]:
        with pytest.raises(ValueError, match="demo"):
            analytics.route(path, demo)
    monkeypatch.setattr(analytics, "LOCAL", tmp_path)
    s = dict(season=2026, gw=17, raw_sha256="current")
    save(
        tmp_path / "latest.json",
        dict(
            snapshot="current",
            season=2026,
            gw=17,
            report=digest(read(analytics.REPORT)),
            players=[],
        ),
    )
    assert analytics.route("/analytics/players", s)["players"] == []
    with pytest.raises(ValueError, match="capture"):
        analytics.route("/analytics/players", s | dict(raw_sha256="new"))
    with pytest.raises(ValueError, match="Unknown analytics"):
        analytics.route("/analytics/replay/../../secrets", s)


def test_replay_detail_requires_matching_digest(tmp_path, monkeypatch):
    monkeypatch.setattr(analytics, "LOCAL", tmp_path)
    save(tmp_path / "2025.json", dict(names={}, runs=[]))
    with pytest.raises(ValueError, match="published scores"):
        analytics.replay("2025", 11)
