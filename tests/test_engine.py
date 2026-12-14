import pytest

from src.advisor import explain, shortlist
from src.core import ROOT, encode, index, read
from src.matching.run import match
from src.optimiser.plan import compare
from src.optimiser.rules import check_move, rank, validate
from src.validation.claims import assess, prompt, summary


@pytest.fixture
def data():
    b = read(ROOT / "examples/benchmark.json")
    p = index(b["players"])
    return p, b["squad"], {i: r["total_points"] for i, r in p.items()}


def test_reference(data):
    p, s, sc = data
    r = shortlist(p, s, 130, sc)
    assert [(a["id"], a["bank_after"]) for a in r["options"]] == [
        (120, 38),
        (131, 35),
        (127, 1),
        (124, 11),
    ]
    assert r["options"][0]["club_count"] == 2
    desc = explain(p, s, r, False)
    assert "Carlos Holt" in desc and "£3.8m" in desc and "higher season xG" in desc


@pytest.mark.parametrize(
    "incoming,why",
    [
        (125, "owned"),
        (126, "Unavailable"),
        (117, "funds"),
        (101, "Position"),
        (999, "missing"),
    ],
)
def test_constraints(data, incoming, why):
    p, s, _ = data
    with pytest.raises(ValueError, match=why):
        check_move(p, s, [130], [incoming])


def test_club_cap_and_ties(data):
    p, s, sc = data
    p[120]["team"] = "CRY"
    assert rank(p, s, 130, sc)[0][0]["id"] == 131
    with pytest.raises(ValueError, match="Club"):
        check_move(p, s, [130], [120])
    p[120]["team"] = "MUN"
    sc[131] = sc[120]
    p[131]["form"] = 9
    assert rank(p, s, 130, sc)[0][0]["id"] == 131
    assert rank(dict(reversed(list(p.items()))), s, 130, sc) == rank(p, s, 130, sc)


def test_exact_and_short(data):
    p, s, sc = data
    s["free_transfers"] = 0
    s["bank"] = 12
    assert check_move(p, s, [130], [127]) == (0, 4)
    next(i for i in s["picks"] if i["id"] == 130)["selling_price"] = 77
    with pytest.raises(ValueError, match="funds"):
        check_move(p, s, [130], [127])
    assert rank(p, s, 130, sc)[0][0]["bank_after"] == 36


def test_no_move(data):
    p, s, sc = data
    for player in p.values():
        player["status"] = "i"
    r = shortlist(p, s, 130, sc)
    assert not r["options"] and "No eligible" in explain(p, s, r)


@pytest.mark.parametrize("bad", [True, 1.5, -1, "4"])
def test_invalid_money(data, bad):
    p, s, _ = data
    with pytest.raises(ValueError):
        validate(p, s | dict(bank=bad))


def test_duplicate(data):
    p, s, _ = data
    s["picks"][1] = s["picks"][0]
    with pytest.raises(ValueError):
        validate(p, s)


def test_plan(data):
    p, s, sc = data
    weekly = {i: {1: n, 2: n} for i, n in sc.items()}
    result = compare(p, s, weekly, 2)
    assert result["gain"] >= 0
    for plan in [result["plan"], result["hold"]]:
        assert check_move(p, s, plan["outs"], plan["ins"]) == (
            plan["bank_after"],
            plan["hit"],
        )
        for w in plan["weeks"]:
            assert len(w["xi"]) == 11 and w["captain"] in w["xi"]
    tied = {i: {1: 1} for i in p}
    assert not compare(p, s, tied, 2)["plan"]["ins"]


def test_numeric():
    row = dict(id=120, bank=38, points=67, form=5.9, xg=0.11, xp=7.23)
    c = dict(
        cards=[row],
        best=row,
        gw=1,
        out=130,
        horizon=1,
        squad={"bank": 13, "picks": [{"id": 130, "selling_price": 78}]},
    )
    assert assess(c, encode(row))["success"]
    assert '"cost":53' in prompt(c, "calculate")
    for bad in [
        row | {"id": True},
        row | {"bank": 0},
        row | {"points": 66},
        row | {"foo": 1},
        [row],
        row | {"xg": None},
        row | {"id": 131},
    ]:
        assert not assess(c, encode(bad))["success"]
    for bad in ["wrong", "{}", '{"id":3,"id":2}', '{"xg":NaN}']:
        m = assess(c, bad)
        assert not m["success"]
        assert summary([dict(metrics=m, seconds=0)])["coverage"] < 1


def test_matching():
    snap = {
        "raw_sha256": "x",
        "teams": {"1": "ABC"},
        "players": [
            dict(team=1, web_name="Groß", id=1),
            dict(team=1, web_name="José", id=2),
        ],
    }
    rows = [
        dict(name=n, team="ABC") for n in ["Gross", "José", "Jose", "Grosss", "Unknown"]
    ]
    result = match(snap, rows)
    assert result["counts"] == {"exact": 1, "review": 3, "unmatched": 1}
    assert result["rows"][0]["id"] == 1


def test_club_limit_on_input(data):
    p, s, _ = data
    p[130]["team"] = "CRY"
    with pytest.raises(ValueError, match="club limit"):
        validate(p, s)


def test_invalid_transfer_id(data):
    p, s, _ = data
    with pytest.raises(ValueError, match="transfer ID"):
        check_move(p, s, [130], [120.0])


def test_brute_force_matches_solver(data):
    p, s, sc = data
    weekly = {i: {1: float(n)} for i, n in sc.items()}

    def best_lineup(ids):
        # Independent exhaustive check, including captain doubling.
        from collections import Counter
        from itertools import combinations

        options = []
        for xi in combinations(ids, 11):
            pos = Counter(p[i]["element_type"] for i in xi)
            if pos[1] == 1 and pos[2] >= 3 and pos[3] >= 2 and pos[4] >= 1:
                options.append(sum(sc[i] for i in xi) + max(sc[i] for i in xi))
        return max(options)

    owned = {r["id"] for r in s["picks"]}
    predicted = compare(p, s, weekly, 1, 130)["plan"]
    brute = max(
        best_lineup((owned - {130}) | {r["id"]}) for r in rank(p, s, 130, sc)[0]
    )
    assert predicted["net_points"] == brute
