"""Read-only transfer advice. All numeric claims displayed come from checked rows."""

import argparse
import json
import re
from pathlib import Path
from random import Random

from src.core import CFG, ROOT, encode, index, read, require
from src.forecast.model import project
from src.generation.scenarios import sample, scenario
from src.ingest.run import latest, load
from src.optimiser.plan import compare
from src.optimiser.rules import check_move, rank, validate
from src.questions import resolve_question
from src.validation.claims import assess, prompt


def money(v):
    return f"£{v / 10:.1f}m"


def shortlist(players, squad, out, scores):
    rows, excluded = rank(players, squad, out, scores)
    options = []
    for row in rows:
        p = players[row["id"]]
        bank, hit = check_move(players, squad, [out], [p["id"]])
        require(row["bank_after"] == bank, "Invalid balance")
        options.append(
            row
            | dict(
                name=p["web_name"],
                team=p["team"],
                cost=p["now_cost"],
                points=p["total_points"],
                form=float(p["form"]),
                xg=float(p["expected_goals"]),
                xa=float(p["expected_assists"]),
                hit=hit,
            )
        )
    return dict(out=out, options=options, excluded=excluded)


def explain(players, squad, result, forecast=True):
    rows = result["options"]
    if not rows:
        return "No eligible replacement. Review the budget, club limits and availability filter."
    best = rows[0]
    out = result["out"]
    sold = next(p["selling_price"] for p in squad["picks"] if p["id"] == out)
    title = "projected points" if forecast else "season points"
    lines = [
        f"Replace {players[out]['web_name']} ({out}) with {best['name']} ({best['id']}).",
        f"{best['score']:.2f} {title}. Season totals include {best['points']} points, {best['xg']:.2f} xG and {best['xa']:.2f} xA.",
        f"Bank {money(squad['bank'])} + sale {money(sold)} − cost {money(best['cost'])} = {money(best['bank_after'])}. Transfer hit {best['hit']} points.",
    ]
    if len(rows) > 1:
        runner = rows[1]
        margin = best["score"] - runner["score"]
        if margin == 0:
            lines.append(
                f"Tied with {runner['name']}. Ties use form, remaining cash and then player ID."
            )
        else:
            lines.append(f"Ahead of {runner['name']} by {margin:.3f} {title}.")
        if runner["xg"] > best["xg"]:
            lines.append(f"{runner['name']} has higher season xG ({runner['xg']:.2f}).")
    return " ".join(lines)


def advise(s, squad, out, horizon=4, limit=1, model=None, include_plan=True):
    require(squad.get("season", s["season"]) == s["season"], "Squad season mismatch")
    players = index(s["players"])
    validate(players, squad)
    weekly = project(s, horizon)
    score = {i: round(sum(v.values()), 3) for i, v in weekly.items()}
    result = shortlist(players, squad, out, score)
    result.update(
        season=s["season"],
        gw=s["gw"],
        deadline=s["deadline"],
        captured=s["captured"],
        snapshot=s["raw_sha256"],
        horizon=horizon,
        explanation=explain(players, squad, result),
        evidence_source="template",
    )
    for option in result["options"]:
        option["weekly"] = weekly[option["id"]]
    if model and result["options"]:
        task = scenario(s, players, squad, out, score, horizon, Random(CFG["seed"]))
        try:
            raw, _ = model(prompt(task, "explain"))
            checks = assess(task, raw, "explain")
            if checks["success"]:
                statement = json.loads(raw)["reason"]

                def name(match):
                    pid = int(match.group(1))
                    return f"{players[pid]['web_name']} ({pid})"

                result["model_reason"] = re.sub(r"[Pp]layer (\d+)", name, statement)
            result["model_checks"] = checks
            result["evidence_source"] = (
                "verified model" if checks["success"] else "template fallback"
            )
        except (RuntimeError, TimeoutError, OSError) as exc:
            result.update(
                evidence_source="template fallback", model_error=type(exc).__name__
            )
    if include_plan:
        result["comparison"] = compare(players, squad, weekly, limit)
        if result["options"] and limit:
            result["forced_comparison"] = compare(
                players, squad, weekly, 1, out, result["options"][0]["id"]
            )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--benchmark", action="store_true")
    parser.add_argument("--squad", type=Path)
    targets = parser.add_mutually_exclusive_group()
    targets.add_argument("--out", type=int)
    targets.add_argument(
        "--ask", help="For example, Who should I replace Willock with for 3 weeks?"
    )
    parser.add_argument("--horizon", type=int, default=None)
    parser.add_argument("--limit", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--model", choices=["mlx", "ollama", "teacher"])
    parser.add_argument("--adapter", type=Path)
    args = parser.parse_args()
    if args.benchmark:
        case = read(ROOT / "examples/benchmark.json")
        players = index(case["players"])
        result = shortlist(
            players,
            case["squad"],
            case["out"],
            {i: p["total_points"] for i, p in players.items()},
        )
        result["explanation"] = explain(players, case["squad"], result, False)
    else:
        s = load(args.snapshot or latest())
        players = index(s["players"])
        if args.horizon is None:
            args.horizon = min(4, 39 - s["gw"])
        if args.squad:
            squad = read(args.squad)
            out = squad.get("out")
        else:
            squad, out = sample(players, Random(44), 3)
            if not args.json:
                print("Illustrative simulated squad")
        if args.ask:
            out, args.horizon = resolve_question(s, squad, args.ask, args.horizon)
        require(
            args.out is not None or out is not None,
            "Specify --out or include out in the squad",
        )
        require(
            not args.adapter or args.model == "mlx", "Use --model mlx with an adapter"
        )
        from src.eval.run import engine

        model = engine(args.model, args.adapter) if args.model else None
        try:
            result = advise(
                s,
                squad,
                args.out if args.out is not None else out,
                args.horizon,
                args.limit,
                model,
            )
        finally:
            if model:
                model.close()
        result["simulated"] = not bool(args.squad)
    if args.json:
        print(encode(result))
        return
    if "gw" in result:
        print(
            f"GW{result['gw']} · {result['horizon']} weeks · captured {result['captured']} · {result['evidence_source']}"
        )
    print(result["explanation"])
    if "model_reason" in result:
        print("Verified model evidence ·", result["model_reason"])
    for row in result["options"][:5]:
        print(
            f"{row['id']:>4}  {row['name']:<20} {row['score']:7.3f}   bank {money(row['bank_after'])}"
        )
    for key in ["forced_comparison", "comparison"]:
        if key not in result:
            continue
        c = result[key]
        plan = c["plan"]

        def names(ids):
            return ", ".join(f"{players[i]['web_name']} ({i})" for i in ids)

        action = (
            f"Sell {names(plan['outs'])} / buy {names(plan['ins'])}"
            if plan["ins"]
            else "Hold"
        )
        label = "Required sale" if key == "forced_comparison" else "Whole squad"
        print(
            f"{label} · {action} · {c['gain']:+.3f} projected vs hold including {plan['hit']} hit points"
        )


if __name__ == "__main__":
    main()
