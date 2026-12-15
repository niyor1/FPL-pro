"""Recompute all challenge answers independently and protect evaluation inputs."""

from collections import Counter

from src.eval.challenge import COUNTS, cases, manifest, prompt
from src.eval.scale import sample


def test_challenge_cases():
    rows = cases()
    info = manifest(rows)
    assert info["counts"] == COUNTS
    assert len(rows) == 1000
    assert (
        info["sha256"]
        == "ad76c797030a3d022cee87dbfbe2c3ca783a21312ebf92e79f2553b0083ebf8f"
    )
    assert info["templates"] == 18
    assert min(info["answer_positions"].values()) >= 180
    assert Counter(r["category"] for r in sample(rows, 10)) == {
        k: n // 10 for k, n in COUNTS.items()
    }
    for row in rows:
        assert prompt(row) == prompt(row | {"answer": "redacted"})
        data = row["facts"]
        players = row["options"]
        assert len({p["id"] for p in players}) == len(players)
        answer = row["answer"]
        match row["category"]:
            case "missing":
                assert len(data) == 2 and answer == "UNKNOWN"
            case "ambiguous":
                assert (
                    sum(p["name"] == data["selected_name"] for p in players) > 1
                    and answer == "AMBIGUOUS"
                )
            case "arithmetic" | "counterfactual":
                assert int(answer) >= 0
                assert (
                    int(answer) + data["cost"] + data.get("change", 0)
                    == data["sale"] + data["bank"]
                )
            case "constraint":
                assert [
                    p["id"]
                    for p in players
                    if p["price"] <= data["budget"]
                    and p["position"] == data["open_position"]
                    and p["club_count_after_sale"] + 1 <= 3
                    and not p["owned"]
                ] == [int(answer)]
            case "injury":
                assert [p["id"] for p in players if p["status"] == "fit"] == [
                    int(answer)
                ]
            case "multiweek" | "conflict" | "comparison":
                scores = {
                    p["id"]: sum(p["weeks"]) - p["hit"]
                    if "weeks" in p
                    else p[data.get("authoritative", "projected")]
                    for p in players
                }
                assert all(
                    scores[int(answer)] > score
                    for i, score in scores.items()
                    if i != int(answer)
                )
            case _:
                raise AssertionError("Unexpected category")


def test_open_ended_evidence_checks():
    from src.eval.reasoning import check
    from src.eval.improvements import wrapped_value

    first = dict(id=3, xp=4.2, bank=10, form=1)
    case = dict(cards=[first, first | dict(id=2, xp=3.9)])
    good = "Buy #3. Compared with #2, gap=0.3 and bank=10."
    assert check(case, good)["all_numeric_checks"]
    for bad in [
        good + " 4 goals.",
        good + " gap=0.3",
        good.replace("#2", "#5"),
        good.replace("10", "11"),
    ]:
        assert not check(case, bad)["all_numeric_checks"]
    assert wrapped_value('```json\n{"answer":42}\n```') == "42"
    assert wrapped_value('{"wrong":42,"right":15}') != "42"
