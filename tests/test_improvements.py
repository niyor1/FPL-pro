from datetime import date

import pytest

from src.forecast.availability import availability, expected_return


def test_next_round_and_uncertain_recovery():
    player = dict(status="i", chance_of_playing_next_round=0)
    assert availability(player, 0, {}, 2026) == 0
    assert availability(player, 3, {}, 2026) == pytest.approx(0.5)
    assert availability(player, 3, {}, 2026, "constant") == 0
    assert (
        availability(dict(status="d", chance_of_playing_next_round=50), 1, {}, 2026)
        == 0.75
    )
    assert availability(dict(status="u"), 3, {}, 2026) == 0


def test_dated_return_and_double_fixture():
    player = dict(
        status="s", news="Suspended until 2 Jan", chance_of_playing_next_round=0
    )
    assert expected_return(player, 2026) == date(2027, 1, 2)
    assert availability(player, 0, dict(kickoff_time="2026-12-30T18:00:00Z"), 2026) == 0
    assert availability(player, 0, dict(kickoff_time="2027-01-03T14:00:00Z"), 2026) == 1
    assert (
        expected_return(dict(news="Knee injury - Expected back 29 Feb"), 2026) is None
    )
    player.update(status="i", news="Expected back 28 Dec")
    assert availability(player, 1, dict(kickoff_time="2026-12-27T15:00:00Z"), 2026) == 0
    assert (
        availability(player, 2, dict(kickoff_time="2026-12-28T15:00:00Z"), 2026) == 0.5
    )


def test_no_hindsight_and_hits():
    from src.backtesting.decisions import compare_move, summarize
    from src.core import ROOT, index, read
    from src.optimiser.plan import compare

    case = read(ROOT / "examples/benchmark.json")
    p = index(case["players"])
    squad = case["squad"] | {"free_transfers": 0}
    weekly = {
        i: {1: float(v["total_points"]), 2: float(v["form"])} for i, v in p.items()
    }
    actual = {gw: {i: 0 for i in p} for gw in [1, 2]}
    before = compare_move(p, squad, 130, 120, weekly, actual)
    assert before["realised_gain"] == -4
    assert before["projected_gain"] == compare(p, squad, weekly, 1, 130, 120)["gain"]
    actual[1][120] = 100
    after = compare_move(p, squad, 130, 120, weekly, actual)
    assert before["move"] == after["move"] and before["hold"] == after["hold"]
    assert after["realised_gain"] == 96
    assert summarize([before, after])["wins"] == 1


def test_run_ledger(tmp_path, monkeypatch):
    from src import tracking

    monkeypatch.setattr(tracking, "DB", tmp_path / "test.sqlite")
    with tracking.experiment("test", sample=4) as run:
        run["score"] = 1
    with pytest.raises(ValueError):
        with tracking.experiment("bad"):
            raise ValueError("private details")
    with tracking.connection() as db:
        rows = db.execute("SELECT * FROM runs ORDER BY id").fetchall()
        assert [r["state"] for r in rows] == ["complete", "failed"]
        assert "private details" not in rows[1]["results"]
        assert rows[0]["seconds"] >= 0
        if tracking.resource is not None:
            assert rows[0]["peak_mib"] > 0


def test_run_ledger_without_resource(monkeypatch):
    from src import tracking

    monkeypatch.setattr(tracking, "resource", None)
    with tracking.experiment("test"):
        pass
    with tracking.connection() as db:
        row = db.execute("SELECT * FROM runs").fetchone()
        assert row["state"] == "complete" and row["peak_mib"] is None


def test_public_team_import(monkeypatch):
    from src.core import ROOT, read
    from src.ingest import team

    b = read(ROOT / "examples/benchmark.json")
    s = {
        "season": 2026,
        "deadline": "2099-08-14T11:00:00Z",
        "gw": 2,
        "players": b["players"],
    }
    response = {
        "entry_history": {"event": 1, "bank": 7},
        "picks": [{"element": p["id"]} for p in b["squad"]["picks"]],
    }

    def mock(url):
        if url.endswith("bootstrap-static/"):
            return {"events": [{"is_next": True, "deadline_time": s["deadline"]}]}
        assert url.endswith("/entry/45/event/1/picks/")
        return response

    monkeypatch.setattr(team, "fetch", mock)
    t = team.public_team(s, 45)
    assert t["free_transfers"] is None and t["source_gw"] == 1 and len(t["picks"]) == 15
    response["active_chip"] = "3xc"
    assert team.public_team(s, 45)["chip_history"] == [dict(gw=1, chip="triple")]
    response["active_chip"] = "freehit"
    with pytest.raises(ValueError, match="Free Hit"):
        team.public_team(s, 45)
    with pytest.raises(ValueError):
        team.public_team(s, True)


def test_minutes_and_future_leakage():
    from src.forecast.rolling import build

    s = dict(
        season=2026,
        gw=3,
        players=[
            dict(id=1, team=1, status="a", minutes=90, starts=1, expected_goals=1)
        ],
        fixtures=[
            dict(
                id=i,
                event=i,
                team_h=1,
                team_a=2,
                finished=i < 3,
                kickoff_time=f"2026-09-0{i}T15:00:00Z",
            )
            for i in range(1, 5)
        ],
    )

    def row(i, value):
        return {
            1: dict(
                explain=[{"fixture": i}],
                stats=dict(
                    minutes=90, starts=1, expected_goals=value, expected_assists=0.1
                ),
            )
        }

    past = {1: row(1, 0.4), 2: row(2, 0.6)}
    profile = build(s, 2, past)[1]
    assert profile == build(s, 2, past | {3: row(3, 999)})[1]
    assert profile["xg90"] == 0.5 and profile["npxg90"] is None
    for f in profile["fixtures"]:
        assert f["start"] + f["sub"] <= 1.00001
        assert 0 <= f["sixty"] <= 1
        assert 0 <= f["minutes"] <= 90
        assert f["congested"]
    s["fixtures"][1]["finished"] = False
    assert build(s, 2, past)[1]["samples"] == 1


def test_poisson_blank_and_double():
    from src.forecast.poisson import expected

    player = dict(element_type=2, minutes=270, expected_goals=0, expected_assists=0)
    fixture = dict(start=1, sub=0, sixty=1, minutes=90, team_xg=1.5, clean_sheet=1)
    assert expected(player, dict(fixtures=[])) == 0
    assert expected(player, dict(fixtures=[fixture] * 2)) == 12
    assert expected(player, dict(fixtures=[fixture | {"clean_sheet": 0.3}])) < 3.2


def test_risk_uses_only_finished_earlier_folds():
    from src.backtesting.risk import evaluate

    def fold(gw, actual):
        return dict(
            gw=gw,
            train=list(range(1, gw)) + [gw + 1],
            picks=[
                dict(
                    selected={"projection": 1},
                    decisions={"1": dict(projected_gain=2, realised_gain=actual)},
                )
            ],
        )

    report = dict(horizon=1, folds=[fold(i, 1) for i in range(1, 5)])
    result = evaluate(report, draws=10)
    assert result["rows"][0]["train"] == [1, 2, 3]
    report["folds"][-1] = fold(4, -50)
    updated = evaluate(report, draws=10)
    assert updated["rows"][0]["forecast"] == result["rows"][0]["forecast"]
    assert updated["summary"]["policies"]["balanced"]["gain"] == -50
    report["folds"].append(fold(5, 0))
    padded = evaluate(report, draws=10)
    assert padded["rows"][0]["padding"] is None
    assert padded["rows"][1]["padding"] == 51
    report["folds"][-1] = fold(5, 1000)
    assert evaluate(report, draws=10)["rows"][1]["padding"] == 51
    with pytest.raises(ValueError):
        evaluate(report | {"horizon": 4})


def test_shot_joins_and_publication_time(monkeypatch, tmp_path):
    from src.ingest import shots
    from src.core import digest, save

    results = {1: dict(explain=[{"fixture": 5}], stats=dict(expected_goals=0.98))}
    row = dict(player_id="1.0", match_id="prem1", total_shots="2.0")
    first = dict(
        player_id="1", match_id="prem1", shot_index="1", situation="penalty", xg="0.78"
    )
    second = first | dict(shot_index="2", situation="corner", xg="0.20")
    data = shots.join(results, [row], [first, second])
    assert data == {"1": dict(fixture=5, xg=0.2)}
    assert shots.join(results, [row], [first, second | dict(player_id="")]) == {}
    assert shots.join(results, [row], [first]) == {}
    with pytest.raises(ValueError, match="Duplicate shot"):
        shots.join(results, [row], [first, first])
    monkeypatch.setattr(shots, "DATA", tmp_path)
    save(
        shots.directory(2026) / "1/verified.json",
        dict(
            results_hash=digest(results),
            verified=data,
            published="2026-08-20T00:00:00Z",
        ),
    )
    shots.enrich(dict(season=2026, captured="2026-08-19T10:00:00Z"), 1, results)
    assert "non_penalty_expected_goals" not in results[1]["stats"]
    shots.enrich(dict(season=2026, captured="2026-08-20T10:00:00Z"), 1, results)
    assert results[1]["stats"]["non_penalty_expected_goals"] == 0.2
