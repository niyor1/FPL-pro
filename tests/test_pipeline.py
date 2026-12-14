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
