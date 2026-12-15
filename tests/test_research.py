import numpy as np
import pytest

from src.backtesting.planning import score
from src.forecast.events import calibration, check_scoring, simulate, target
from src.ingest.previous import reconcile


def test_archive_rejects_revised_unmatched_and_duplicate_scores():
    people = {18: dict(player_code="1542", position="Defender")}
    row = dict(
        gw=38,
        id=18,
        minutes=90,
        starts=1,
        goals_scored=0,
        assists=0,
        event_points=6,
        total_points=6,
    )
    assert reconcile([row], people)[1542]["total_points"] == 6
    for data in ([row, row], [row | dict(total_points=7)], [row | dict(id=19)], []):
        with pytest.raises(ValueError):
            reconcile(data, people)


@pytest.mark.parametrize(
    "pos,n,dc", [(1, 18, 0), (2, 9, 0), (2, 10, 1), (3, 11, 0), (3, 12, 1), (4, 12, 1)]
)
def test_official_scoring_reconciles(pos, n, dc):
    player = dict(element_type=pos)
    stats = dict(
        starts=0,
        minutes=32,
        goals_scored=0,
        assists=0,
        clean_sheets=0,
        defensive_contribution=n,
        total_points=1 + dc * 2,
    )
    row = dict(
        stats=stats,
        explain=[
            dict(
                stats=[
                    dict(identifier="minutes", points=1),
                    dict(identifier="defensive_contribution", points=2 * dc),
                ]
            )
        ],
    )
    assert target(player, stats)["defensive"] == dc
    assert target(player, stats)["sub"] == 1
    check_scoring(player, row)
    stats["total_points"] += 1
    with pytest.raises(ValueError):
        check_scoring(player, row)


def test_simulation_obeys_appearance_and_position():
    p = {
        k: np.array([1.0, 0.0])
        for k in ("start", "sixty", "goal", "assist", "clean", "defensive")
    }
    p["sub"] = np.zeros(2)
    assert simulate(p, np.array([2, 3]), 10).tolist() == [17, 0]
    assert calibration(np.array([0.0, 1.0]), np.array([0, 1]))["ece10"] == 0
    with pytest.raises(ValueError):
        calibration(np.array([1.01]), np.ones(1))


@pytest.mark.parametrize("chip,points", [(None, 12), ("bench", 16), ("triple", 13)])
def test_replay_counts_captain_chip_and_hit_once(chip, points):
    week = dict(
        xi=list(range(1, 12)), captain=1, gw=1, ins=[15], outs=[0], hit=4, chip=chip
    )
    result = score(range(15), dict(weeks=[week]), {1: dict.fromkeys(range(1, 16), 1)})
    assert result["net"] == points - 4


def test_review_is_blind_and_rejects_wrong_versions():
    from src.core import digest
    from src.eval.review import form, score

    player = dict(id=4, xp=4.2, form=3, xg=1, points=33, bank=2)
    r = [
        dict(
            id="abc",
            options=["better form", "higher xG"],
            evidence=dict(weeks=1, choice=player, runner_up=player | dict(id=5)),
        )
    ]
    key = {"abc": {"teacher": 1, "control": 2}}
    page = form(r)
    assert "teacher" not in page and "control" not in page
    response = dict(survey=digest(r), ratings=dict(abc=1))
    assert score(r, key, response)["preferred"] == dict(teacher=1, control=0)
    for change in [dict(survey="bad"), dict(ratings={}), dict(ratings=dict(abc=True))]:
        with pytest.raises(ValueError):
            score(r, key, response | change)


def test_prospective_readiness_and_pairing(tmp_path):
    from datetime import datetime, timezone

    from src.core import save
    from src.eval.prospective import pending

    f = tmp_path / "input.json"
    save(
        f,
        dict(
            captured="2027-01-01T01:00:00+00:00", deadline="2027-01-02T01:00:00+00:00"
        ),
    )
    opts = (dict(weeks=[20, 21]), {20: f})
    assert pending(*opts, datetime(2027, 1, 1, tzinfo=timezone.utc)) == [20, 21]
    assert pending(*opts, datetime(2027, 1, 3, tzinfo=timezone.utc)) == [21]
