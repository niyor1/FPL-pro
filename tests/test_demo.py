from collections import Counter
from random import Random

from src.advisor import advise
from src.core import index
from src.forecast.rolling import history_before
from src.generation.scenarios import sample
from src.ingest.demo import demo_snapshot


def test_demo_is_repeatable_and_isolated(monkeypatch):
    demo = demo_snapshot()
    assert demo == demo_snapshot()
    assert demo["source"] == "demo"
    monkeypatch.setattr("src.forecast.rolling.DATA", None)
    assert history_before(demo) == {}
    assert all(p["id"] > 1_000_000 for p in demo["players"])
    for gw in range(demo["gw"], demo["gw"] + 8):
        teams = Counter(
            f[side]
            for f in demo["fixtures"]
            if f["event"] == gw
            for side in ("team_h", "team_a")
        )
        assert teams == {int(team): 1 for team in demo["teams"]}


def test_demo_renders_weekly_plan_and_manual_shortlist():
    demo = demo_snapshot()
    squad, out = sample(index(demo["players"]), Random(44), 3)
    result = advise(demo, squad, horizon=8, limit=1, schedule={})
    weeks = result["comparison"]["plan"]["weeks"]
    assert [w["gw"] for w in weeks] == list(range(16, 24))
    assert all(len(w["ins"]) == len(w["outs"]) <= 1 for w in weeks)
    assert len(advise(demo, squad, out)["options"]) >= 2
