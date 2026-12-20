from datetime import datetime, timezone
from random import Random

import pytest

from src.advisor import advise
from src.core import ROOT, encode, index, read
from src.eval.run import evaluate
from src.forecast.model import project, scores
from src.generation.scenarios import scenario
from src.ingest.run import normalise
from src.validation.claims import assess
from src.validation.explanation import reference


@pytest.fixture
def synthetic():
    b = read(ROOT / "examples/benchmark.json")
    names = sorted({p["team"] for p in b["players"]})
    teams = [dict(id=i + 1, short_name=name) for i, name in enumerate(names)]
    for p in b["players"]:
        p["team"] = names.index(p["team"]) + 1
    boot = dict(
        teams=teams,
        elements=b["players"],
        events=[
            dict(id=1, is_next=True, deadline_time="2026-08-20T10:00:00Z"),
            dict(id=2, is_next=False, deadline_time="2026-08-27T10:00:00Z"),
        ],
    )
    fixtures = [
        dict(
            id=i + 1,
            event=1,
            team_h=i + 1,
            team_a=(i + 1) % len(teams) + 1,
            team_h_difficulty=3,
            team_a_difficulty=3,
            finished=False,
            started=False,
        )
        for i in range(len(teams))
    ]
    return boot, fixtures, b["squad"]


def snap(data):
    return normalise(*data[:2], datetime(2026, 8, 19, tzinfo=timezone.utc), "test")


def test_deadline(synthetic):
    with pytest.raises(ValueError, match="deadline"):
        normalise(
            *synthetic[:2], datetime(2026, 8, 20, 10, tzinfo=timezone.utc), "test"
        )
    synthetic[1][0]["started"] = True
    with pytest.raises(ValueError, match="started"):
        snap(synthetic)


def test_bad_id(synthetic):
    synthetic[0]["elements"][0]["id"] = 102
    with pytest.raises(ValueError, match="duplicate"):
        snap(synthetic)


def test_double_blank(synthetic):
    s = snap(synthetic)
    points = project(s, 2)
    assert points[130] == {1: 0, 2: 0}
    assert points[120][1] > 0 and points[120][2] == 0
    half = project(
        s
        | {
            "fixtures": [
                f
                for f in s["fixtures"]
                if f["team_h"] == index(s["players"])[120]["team"]
            ]
        },
        2,
    )
    assert abs(points[120][1] - 2 * half[120][1]) < 0.002
    with pytest.raises(ValueError):
        project(s, 39)


def test_prose_checks(synthetic):
    s = snap(synthetic)
    c = scenario(s, index(s["players"]), synthetic[2], 130, scores(s, 1), 1, Random(10))
    approved = reference(c)
    assert assess(c, encode(approved), "explain")["success"]
    assert not assess(c, encode(approved | {"reason": "Scored 48 goals."}), "explain")[
        "success"
    ]
    assert not assess(c, encode(approved | {"form": -42}), "explain")["success"]
    r = advise(s, synthetic[2], 130, 1, model=lambda _: (encode(approved), {}))
    assert r["evidence_source"] == "verified model"
    assert r["forced_comparison"]["plan"]["ins"] == [r["options"][0]["id"]]
    r = advise(s, synthetic[2], 130, 1, model=lambda _: ("bad", {}), include_plan=False)
    assert r["evidence_source"] == "template fallback"
    assert "model_reason" not in r


def test_resumable_log(synthetic, tmp_path):
    s = snap(synthetic)
    c = scenario(s, index(s["players"]), synthetic[2], 130, scores(s, 1), 1, Random(10))
    log = tmp_path / "eval.jsonl"
    first = evaluate(None, [c], "context", log)
    with log.open("a") as handle:
        handle.write('{"interrupted":')
    second = evaluate(None, [c], "context", log)
    assert first == second
    assert log.read_text().count("\n") == 1


def test_questions(synthetic):
    from src.questions import resolve_question

    s = snap(synthetic)
    squad = synthetic[2]
    assert resolve_question(
        s, squad, "Who should I replace Omar Easton with for 3 weeks?", 4
    ) == (130, 3)
    assert resolve_question(s, squad, "Replace #130", 4) == (130, 4)
    with pytest.raises(ValueError):
        resolve_question(s, squad, "Replace an unknown player", 4)
    with pytest.raises(ValueError):
        resolve_question(s, squad, "Invent a statistic", 4)


def test_corrupt_source(synthetic):
    synthetic[0]["elements"][0]["form"] = "nan"
    with pytest.raises(ValueError, match="form"):
        snap(synthetic)


def test_benchmark_parser():
    from benchmarks.run import score

    case = read(ROOT / "examples/benchmark.json")
    parsed = score("OUT: 130\nIN: 120\nBANK_AFTER: 38\nREASONING: Foo", case)
    assert parsed["rank_correct"] and parsed["bank_correct"]
    assert not score("OUT: 130\nIN: 125\nBANK_AFTER: 46", case)["feasible"]
    assert not score("OUT: 130\nOUT: 130\nIN: 120\nBANK_AFTER: 38", case)["parsed"]


def test_report_pairs(synthetic, tmp_path):
    from src.eval.report import load_run

    s = snap(synthetic)
    c = scenario(s, index(s["players"]), synthetic[2], 130, scores(s, 1), 1, Random(10))
    path = tmp_path / "test.jsonl"
    evaluate(None, [c], "explain", path)
    m, answers = load_run(path.with_suffix(".summary.json"))
    assert len(answers) == 1 and m["passed"] == 1 and m["incorrect"] == 0


def test_capture_replay(tmp_path, synthetic, monkeypatch):
    from src.ingest import run

    monkeypatch.setattr(run, "DATA", tmp_path)
    t = datetime(2026, 8, 19, tzinfo=timezone.utc)
    path = run.capture(*synthetic[:2], t, "test")
    assert run.latest() == path and run.history(2026) == {1: path}
    assert run.load(path) == snap(synthetic)
    assert run.capture(*synthetic[:2], t, "test") == path
    synthetic[0]["elements"][0]["now_cost"] += 1
    with pytest.raises(ValueError, match="collision"):
        run.capture(*synthetic[:2], t, "test")


def test_order_and_removal(synthetic):
    from src.eval.stress import variants

    s = snap(synthetic)
    original, reverse, removed = variants(
        scenario(s, index(s["players"]), synthetic[2], 130, scores(s, 1), 1, Random(10))
    )
    assert original["best"] == reverse["best"]
    assert original["cards"] == reverse["cards"][::-1]
    assert original["best"] not in removed["cards"]
    assert removed["best"]["xp"] == max(r["xp"] for r in removed["cards"])


def test_counterfactual_shift(synthetic):
    s = snap(synthetic)
    base = advise(s, synthetic[2], 130, 1, include_plan=False)
    richer = advise(s, synthetic[2] | {"bank": 14}, 130, 1, include_plan=False)
    assert base["options"][0]["id"] == richer["options"][0]["id"]
    assert base["options"][0]["bank_after"] + 1 == richer["options"][0]["bank_after"]


def test_training_guard(tmp_path):
    from src.core import save
    from src.train.run import train

    save(tmp_path / "manifest.json", {"accepted": 1, "train_hash": "incorrect"})
    save(tmp_path / "train.jsonl", {"messages": []})
    with pytest.raises(ValueError, match="manifest"):
        train(tmp_path, tmp_path / "bad", 1)


def test_virtual_league(synthetic, monkeypatch, tmp_path):
    from src.backtesting import league
    from src.core import save

    s = snap(synthetic)
    monkeypatch.setattr(league, "DATA", tmp_path)
    monkeypatch.setattr(league, "OUT", tmp_path)
    monkeypatch.setattr(league, "now", lambda: datetime.fromisoformat(s["captured"]))
    monkeypatch.setattr(
        league,
        "initial",
        lambda players: dict(
            purchases=[
                [p["id"], players[p["id"]]["now_cost"]] for p in synthetic[2]["picks"]
            ],
            bank=5,
            free_transfers=5,
        ),
    )
    first = league.freeze(s)
    assert league.freeze(s | {"raw_sha256": "other"}) == first
    assert league.report(2026)["pending"] == [1]
    for choice in first["choices"].values():
        assert choice["before"] == first["choices"]["form"]["before"]
        assert choice["after"]["free_transfers"] == 5
        assert len(choice["lineup"]["xi"]) == 11
    save(
        tmp_path / "raw/2026/results/1.json",
        dict(
            players=[dict(id=p["id"], stats=dict(total_points=2)) for p in s["players"]]
        ),
    )
    assert set(league.report(2026)["totals"].values()) == {24}
    with pytest.raises(ValueError, match="Missing weekly"):
        league.freeze(s | {"gw": 3})
    monkeypatch.setattr(league, "now", lambda: datetime.fromisoformat(s["deadline"]))
    with pytest.raises(ValueError, match="deadline"):
        league.freeze(s | {"gw": 2})
    assert len(league.report(2026)["decisions"]) == 1
    monkeypatch.setattr(league, "now", lambda: datetime.fromisoformat(s["captured"]))
    resumed = league.freeze(s | {"gw": 3}, resume=True)
    assert resumed["missed"] == [2]
    report = league.report(2026)
    assert report["missed"] == [2] and report["pending"] == [3]
    assert set(report["totals"].values()) == {24}
    for policy, choice in resumed["choices"].items():
        assert (
            choice["before"]["purchases"]
            == first["choices"][policy]["after"]["purchases"]
        )
    assert [league.sale(price, 50) for price in (47, 50, 51, 52, 55)] == [
        47,
        50,
        50,
        51,
        52,
    ]


@pytest.mark.parametrize("chip", ["freehit", "wildcard", "bench", "triple", None])
def test_timeline_chips(synthetic, chip):
    from src.optimiser.timeline import timeline

    s = snap(synthetic)
    s["gw"] = 2
    for f in s["fixtures"]:
        f["event"] = 2
    squad = synthetic[2] | dict(free_transfers=2)
    result = timeline(s, squad, 2, 1, chip, 2, True)
    first, last = result["plan"]["weeks"]
    assert last["net"] == 0 and last["free"] == first["free_next"]
    assert result["plan"]["net"] == max(result["totals"])
    if chip in ("freehit", "wildcard"):
        assert first["free_next"] == 2 and first["hit"] == 0
        if chip == "freehit":
            assert first["bank_next"] == squad["bank"]
            assert set(last["xi"]) <= {p["id"] for p in squad["picks"]}
    else:
        assert first["free_next"] == 3 - len(first["ins"])
    if chip == "triple":
        assert first["net"] == pytest.approx(
            first["projected"] + project(s, 2)[first["captain"]][2]
        )
    if chip == "bench":
        ids = ({p["id"] for p in squad["picks"]} - set(first["outs"])) | set(
            first["ins"]
        )
        assert first["net"] == pytest.approx(
            first["projected"]
            + sum(project(s, 2)[i][2] for i in ids - set(first["xi"]))
        )


def test_timeline_invalid(synthetic):
    from src.optimiser.timeline import timeline

    with pytest.raises(ValueError, match="GW1"):
        timeline(snap(synthetic), synthetic[2], 2, 1, "freehit", 1)
    with pytest.raises(ValueError, match="chip week"):
        timeline(snap(synthetic), synthetic[2], 2, 1, "bench", 4)


def test_assisted_invalid_falls_back_to_hold(synthetic):
    from src.backtesting.tournament import assisted

    s = snap(synthetic)
    players = index(s["players"])
    state = dict(
        purchases=[[p["id"], p["selling_price"]] for p in synthetic[2]["picks"]],
        bank=5,
        free_transfers=1,
    )
    result = assisted(lambda _: ("99", {}), players, scores(s, 1), state, 1)
    assert not result["model"]["valid"]
    assert result["outs"] == result["ins"] == []


def test_tradeoff_advisor(synthetic):
    from src.validation.tradeoff import eligible

    s = snap(synthetic)
    task = scenario(
        s, index(s["players"]), synthetic[2], 130, scores(s, 1), 1, Random(10)
    )
    valid = eligible(task)[0]

    def student(text):
        assert "verified metrics" not in text
        return encode(dict(metric=valid)), {}

    student.tradeoff = True
    result = advise(s, synthetic[2], 130, 1, model=student, include_plan=False)
    assert result["evidence_source"] == "verified model"
    assert result["model_checks"]["metric"] == valid
    assert "Player " not in result["model_reason"]

    def bad_student(text):
        return '{"metric":"made up"}', {}

    bad_student.tradeoff = True
    fallback = advise(s, synthetic[2], 130, 1, model=bad_student, include_plan=False)
    assert fallback["evidence_source"] == "template fallback"
    assert "model_reason" not in fallback and "made up" not in fallback["explanation"]
    assert fallback["rule_reason"] == result["model_reason"]
    assert fallback["options"] == result["options"]


def test_paired_league_without_private_data(synthetic, tmp_path, monkeypatch):
    from src.backtesting import paired
    from src.core import save

    s = snap(synthetic)
    path = tmp_path / "snapshot.json"
    save(path, s)
    monkeypatch.setattr(paired, "history", lambda season: {1: path})
    monkeypatch.setattr(paired, "DATA", tmp_path)
    monkeypatch.setattr(paired, "OUT", tmp_path)
    with pytest.raises(ValueError, match="consecutive"):
        paired.benchmark(weeks=[1, 3], seeds=[42])
    save(
        tmp_path / "raw/2026/results/1.json",
        dict(
            players=[dict(id=p["id"], stats=dict(total_points=2)) for p in s["players"]]
        ),
    )
    report = paired.benchmark(weeks=[1], seeds=[42, 43])
    runs = read(tmp_path / "paired-league.json")["runs"]
    assert runs[0]["start"] != runs[1]["start"]
    for run in runs:
        for rows in run["decisions"].values():
            assert rows[0]["move"]["before"] == run["start"]
    for r in report["policies"].values():
        assert r["means"] == dict(
            points=24, hold=24, gain=0, captain_bonus=2, immediate_gain=0
        )
        assert r["transfers"]["draws"] == r["transfers"]["transfers"]
    assert paired.benchmark(weeks=[1], seeds=[42, 43]) == report


def test_immediate_gain_uses_current_squad_and_deducts_hits():
    from src.backtesting.paired import evaluate

    def line(captain):
        return dict(gw=1, xi=[captain], captain=captain)

    row = dict(
        gw=1, move=dict(lineup=line(1), hit=4, ins=[1]), stay=line(2), hold=line(3)
    )
    result = evaluate([row], {1: {1: 7, 2: 6, 3: 1}})
    assert result == dict(
        points=10,
        hold=2,
        gain=8,
        captain_bonus=7,
        transfers=1,
        wins=0,
        draws=0,
        losses=1,
        immediate_gain=-2,
    )


@pytest.mark.parametrize("chip", [None, "triple", "bench", "wildcard", "freehit"])
def test_joint_planner_replays_squad_and_prices(synthetic, chip):
    from src.optimiser.timeline import timeline
    from src.optimiser.rules import check_move

    s = snap(synthetic)
    s["gw"] = 2
    for f in s["fixtures"]:
        f["event"] = 2
    squad = synthetic[2] | dict(free_transfers=1)
    result = timeline(s, squad, 2, 1, chip, 2 if chip else None, True, True)
    a, b = result["joint"]["weeks"]
    assert result["plan"]["net"] == max(result["totals"] + [result["joint"]["net"]])
    bank, penalty = check_move(index(s["players"]), squad, a["outs"], a["ins"])
    assert bank == a["bank"]
    assert a["hit"] == (0 if chip in ("wildcard", "freehit") else penalty)
    assert a["free_next"] == b["free"]
    if chip == "freehit":
        assert a["bank_next"] == squad["bank"]
        assert set(b["xi"]) <= {p["id"] for p in squad["picks"]}
    assert len(a["xi"]) == 11 and a["captain"] in a["xi"]
    assert b["net"] == 0


def test_joint_chip_reset_and_history(synthetic):
    from src.optimiser.timeline import timeline

    s = snap(synthetic) | dict(gw=19)
    squad = synthetic[2] | dict(used_this_half=["bench"])
    with pytest.raises(ValueError, match="already used"):
        timeline(s, squad, 2, 1, "bench", 19)
    assert timeline(s, squad, 2, 1, "bench", 20)["plan"]["weeks"][1]["chip"] == "bench"
    with pytest.raises(ValueError, match="consecutive"):
        timeline(
            s | dict(gw=20),
            squad | dict(chip_history=[dict(gw=19, chip="freehit")]),
            2,
            1,
            "freehit",
            20,
        )
    # The joint planner now covers up to eight deadlines.
    assert len(timeline(s, squad, 5, 1, joint=True)["plan"]["weeks"]) == 5


def test_followup_single_week_net_matches_total(synthetic):
    result = advise(snap(synthetic), synthetic[2] | dict(free_transfers=0), 130, 1)
    for row in result["options"][:10]:
        assert row["scenario"]["early_gain"] == row["gain"]
        assert row["hit"] == 4
        assert row["scenario"]["missed_gain"] <= row["gain"]


@pytest.mark.parametrize(
    "limit,values,expected,hit",
    [
        (2, {}, set(), 0),
        (2, {120: 15}, {120}, 0),
        (1, {120: 15, 108: 12}, {120}, 0),
        (2, {120: 15, 108: 12}, {120, 108}, 4),
        (2, {120: 15, 108: 3}, {120}, 0),
    ],
)
def test_automatic_plan_chooses_sales_and_respects_cap(
    synthetic, monkeypatch, limit, values, expected, hit
):
    from src.optimiser.rules import check_move

    snapshot = snap(synthetic)
    players = index(snapshot["players"])
    squad = synthetic[2] | dict(out=130)
    weekly = {i: {1: values.get(i, 1)} for i in players}
    monkeypatch.setattr("src.advisor.project", lambda *_: weekly)
    result = advise(
        snapshot,
        squad,
        horizon=1,
        limit=limit,
        model=lambda _: pytest.fail("Must not call model"),
    )
    comparison = result["comparison"]
    plan = comparison["plan"]
    assert result["out"] is None and not result["options"]
    assert "forced_comparison" not in result
    assert set(plan["ins"]) == expected
    assert len(plan["outs"]) == len(expected) <= limit
    assert comparison["gain"] >= 0 and plan["hit"] == hit
    assert check_move(players, squad, plan["outs"], plan["ins"]) == (
        plan["bank_after"],
        hit,
    )
    assert squad["bank"] + result["sales"] - result["purchases"] == plan["bank_after"]


@pytest.mark.parametrize("chip", [None, "freehit", "triple", "bench"])
def test_weekly_advice_carries_roster_and_bank(synthetic, chip):
    s = snap(synthetic)
    s["gw"] = 2
    for fixture in s["fixtures"]:
        fixture["event"] = 2
    squad = synthetic[2] | dict(free_transfers=1)
    settings = dict(chip=chip, chip_gw=2 if chip else None, stress=True, joint=True)
    result = advise(s, squad, horizon=2, limit=1, schedule=settings)
    comparison = result["comparison"]
    plan = comparison["plan"]
    first, second = plan["weeks"]
    assert plan["ins"] == first["ins"] and plan["outs"] == first["outs"]
    assert first["chip"] == chip
    assert first["free_next"] == second["free"]
    assert plan["hit"] == first["hit"] + second["hit"]
    assert (
        first["bank"]
        == plan["bank_after"]
        == squad["bank"] + result["sales"] - result["purchases"]
    )
    assert second["bank"] == first["bank_next"]
    assert plan["net_points"] == pytest.approx(first["net"] + second["net"])
    assert comparison["gain"] == pytest.approx(
        plan["net_points"] - comparison["hold"]["net_points"]
    )
    original = {r["id"] for r in squad["picks"]}
    active = (original - set(first["outs"])) | set(first["ins"])
    assert set(first["xi"] + first["bench"]) == active
    assert len(first["bench"]) == len(second["bench"]) == 4
    assert not second["ins"]
    assert set(second["xi"] + second["bench"]) == (
        original if chip == "freehit" else active
    )
