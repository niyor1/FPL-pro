"""Exercise the saved-state and replay boundaries without network or model access."""

from collections import Counter
from datetime import datetime, timezone
from subprocess import CalledProcessError

import pytest

from src.backtesting import league
from src.core import digest, index, read, save
from src.generation import frozen_scenarios, scenarios
from src.ingest import run
from src.ingest.demo import demo_snapshot
from src.optimiser.timeline import chip_state
from src.train import run as training
from src.train.checkpoint import verify_adapter


def test_chip_state_across_reset():
    squad = dict(
        chip_history=[dict(gw=14, chip="triple")],
        used_this_half=["bench"],
        chips_as_of=19,
    )
    assert chip_state(squad, 19) == ({"triple", "bench"}, False)
    squad["chip_history"].append(dict(gw=19, chip="freehit"))
    assert chip_state(squad, 20) == (set(), True)
    assert chip_state(squad, 21) == (set(), False)
    squad["chip_history"].append(dict(gw=20, chip="triple"))
    assert chip_state(squad, 21) == ({"triple"}, False)
    assert chip_state(dict(chips_as_of=20, last_chip="freehit"), 21) == (set(), False)


@pytest.mark.parametrize(
    "history",
    [
        [(14, "triple"), (14, "bench")],
        [(14, "triple"), (16, "triple")],
        [(19, "freehit"), (20, "freehit")],
        [(21, "bench")],
        [(1, "freehit")],
    ],
)
def test_bad_history_rejected(history):
    with pytest.raises(ValueError):
        chip_state(dict(chip_history=[dict(gw=g, chip=c) for g, c in history]), 21)


@pytest.mark.parametrize("weeks", [[14, 15], [6, 7, 8, 9]])
def test_positions_rotate_within_each_week(monkeypatch, weeks):
    from src.forecast.model import scores

    s = demo_snapshot()
    players = index(s["players"])
    for player in players.values():
        player.update(now_cost=50, status="a", can_select=True, minutes=90)
    forecast = {h: scores(s, h) for h in (1, 2, 3, 4)}
    for module in (scenarios, frozen_scenarios):
        monkeypatch.setattr(module, "history", lambda season: {g: g for g in weeks})
        monkeypatch.setattr(
            module,
            "cached",
            lambda g: (s | dict(gw=g, raw_sha256=str(g)), players, forecast),
        )
    args = (2026, weeks, 100)
    rows = list(scenarios.cases(*args))
    observed = Counter((c["gw"], players[c["out"]]["element_type"]) for c in rows)
    assert set(observed) == {(gw, pos) for gw in weeks for pos in range(1, 5)}
    with scenarios.frozen_sampling():
        assert list(scenarios.cases(*args)) == list(frozen_scenarios.cases(*args))
    assert list(scenarios.cases(*args)) == rows
    assert list(scenarios.cases(2026, [weeks[0]], 20)) == list(
        frozen_scenarios.cases(2026, [weeks[0]], 20)
    )


@pytest.fixture
def training_paths(tmp_path, monkeypatch):
    dataset = tmp_path / "dataset"
    row = {"messages": []}
    save(dataset / "train.jsonl", row)
    save(dataset / "manifest.json", dict(accepted=1, train_hash=digest([row])))
    monkeypatch.setattr(training, "checkpoint", lambda: "model")
    return dataset, tmp_path / "adapter"


def test_interrupted_training_is_never_reused(training_paths, monkeypatch):
    data, adapter = training_paths

    def interrupt(cmd, **kwargs):
        (adapter / "adapters.safetensors").write_bytes(b"step 10")
        (adapter / "0000010_adapters.safetensors").write_bytes(b"step 10")
        raise CalledProcessError(1, cmd)

    monkeypatch.setattr(training.subprocess, "run", interrupt)
    monkeypatch.setattr("src.tracking.source", lambda: {})
    with pytest.raises(CalledProcessError):
        training.train(data, adapter, 100)
    with pytest.raises(ValueError, match="Incomplete"):
        training.train(data, adapter, 100, reuse=True)
    # Older runs only have the original manifest.
    source = read(adapter / "source.json")
    del source["completed"]
    save(adapter / "source.json", source)
    with pytest.raises(ValueError, match="Incomplete"):
        verify_adapter(adapter)
    (adapter / "0000100_adapters.safetensors").write_bytes(b"step 100")
    with pytest.raises(ValueError, match="differ"):
        verify_adapter(adapter)
    (adapter / "adapters.safetensors").write_bytes(b"step 100")
    verify_adapter(adapter)


def test_completed_training_reuse_and_tampering(training_paths, monkeypatch):
    data, adapter = training_paths
    calls = []

    def finish(cmd, **kwargs):
        calls.append(cmd)
        assert cmd[cmd.index("--save-every") + 1] == "3"
        (adapter / "adapters.safetensors").write_bytes(b"done")
        (adapter / "0000003_adapters.safetensors").write_bytes(b"done")

    monkeypatch.setattr(training.subprocess, "run", finish)
    monkeypatch.setattr("src.tracking.source", lambda: {})
    training.train(data, adapter, 3)
    assert verify_adapter(adapter)["completed"]["step"] == 3
    training.train(data, adapter, 3, reuse=True)
    assert len(calls) == 1
    with pytest.raises(ValueError, match="mismatch"):
        training.train(data, adapter, 3, reuse=True, seed=99)
    for path in adapter.glob("*.safetensors"):
        path.write_bytes(b"edited")
    with pytest.raises(ValueError, match="changed"):
        training.train(data, adapter, 3, reuse=True)


@pytest.fixture
def scheduled_feed(tmp_path, monkeypatch):
    for module in (league, run):
        monkeypatch.setattr(module, "DATA", tmp_path)
    monkeypatch.setattr(league, "OUT", tmp_path)
    (tmp_path / "league-2026.enabled").touch()
    requests = []
    event = dict(
        id=38,
        is_next=False,
        finished=True,
        data_checked=True,
        deadline_time="2026-08-15T12:00:00Z",
    )
    events = [event]

    def fetch(url):
        requests.append(url)
        if url.endswith("/bootstrap-static/"):
            return dict(events=events)
        if url.endswith("/live/"):
            return dict(
                elements=[dict(id=i, stats=dict(total_points=2)) for i in range(1, 12)]
            )
        raise AssertionError(url)

    monkeypatch.setattr(run, "fetch", fetch)
    return events, requests


def test_final_week_scored_exactly_once(tmp_path, scheduled_feed):
    from src.core import encode

    events, requests = scheduled_feed
    decision = dict(
        gw=38,
        choices={
            "form": dict(lineup=dict(gw=38, xi=list(range(1, 12)), captain=1), hit=4)
        },
    )
    with league.connection() as db:
        league.records(db, 2026)
        db.execute("INSERT INTO league VALUES(?,?,?)", (2026, 38, encode(decision)))
    events[0]["data_checked"] = False
    run.live(due=True)
    report = tmp_path / "league-live-2026.json"
    assert read(report)["pending"] == [38]
    events[0]["data_checked"] = True
    run.live(due=True)
    first = read(report)
    run.live(due=True)
    assert read(report) == first
    assert first["pending"] == [] and first["totals"] == {"form": 20}
    assert len(first["weeks"]) == 1
    assert sum(url.endswith("/event/38/live/") for url in requests) == 1


def test_fresh_capture_still_scores_and_retries_freeze(
    tmp_path, scheduled_feed, monkeypatch
):
    events, requests = scheduled_feed
    s = demo_snapshot()
    clock = datetime(2026, 11, 28, 9, 55, tzinfo=timezone.utc)
    s.update(captured=clock.isoformat(), deadline="2026-11-28T10:00:00Z")
    events.append(
        dict(
            id=16,
            is_next=True,
            finished=False,
            data_checked=False,
            deadline_time=s["deadline"],
        )
    )
    save(tmp_path / "processed/2026/gw16-x.json", s)
    monkeypatch.setattr(run, "now", lambda: clock)
    monkeypatch.setattr(league, "now", lambda: clock)

    def fail(*args, **kwargs):
        raise ValueError("freeze failed")

    monkeypatch.setattr(league, "freeze", fail)
    with pytest.raises(ValueError, match="freeze failed"):
        run.live(due=True)
    assert (tmp_path / "raw/2026/results/38.json").exists()
    assert (tmp_path / "league-live-2026.json").exists()
    assert len(requests) == 2


def test_capture_failure_does_not_block_scoring(tmp_path, scheduled_feed, monkeypatch):
    events, _ = scheduled_feed
    events[0].update(id=1)
    events.append(dict(id=2, is_next=True, finished=False, data_checked=False))

    def fail(boot):
        raise OSError("fixtures unavailable")

    monkeypatch.setattr(run, "capture_live", fail)
    with pytest.raises(OSError, match="fixtures unavailable"):
        run.live(due=True)
    assert (tmp_path / "raw/2026/results/1.json").exists()


def test_scheduled_capture_leaves_disabled_league_alone(tmp_path, scheduled_feed):
    _, requests = scheduled_feed
    (tmp_path / "league-2026.enabled").unlink()
    run.live(due=True)
    assert len(requests) == 1
    assert not (tmp_path / "league-live-2026.json").exists()
