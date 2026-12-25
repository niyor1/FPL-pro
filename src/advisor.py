"""Read-only transfer advice. All numeric claims displayed come from checked rows."""

import argparse
import json
import re
from pathlib import Path
from random import Random

from src.backtesting.decisions import plan as fixed_plan
from src.core import CFG, ROOT, encode, index, read, require
from src.forecast.model import project
from src.forecast.rolling import build
from src.generation.scenarios import sample, scenario
from src.ingest.run import latest, load
from src.optimiser.plan import DECAY, FT_VALUE, PLANNER, compare
from src.optimiser.timeline import timeline
from src.optimiser.rules import check_move, rank, validate
from src.questions import resolve_question
from src.validation import tradeoff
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


def explain(players, squad, result, forecast=True, *, comparison=None):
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
        elif comparison != "projection":
            lines.append(f"Ahead of {runner['name']} by {margin:.3f} {title}.")
        if comparison != "xg" and runner["xg"] > best["xg"]:
            lines.append(f"{runner['name']} has higher season xG ({runner['xg']:.2f}).")
    return " ".join(lines)


def weekly_comparison(snapshot, squad, players, weekly, horizon, limit, settings):
    """Keep the first action, full-window totals and weekly squads on one plan."""
    outcome = timeline(snapshot, squad, horizon, limit, **settings)
    selected = outcome["plan"]
    weeks = selected["weeks"]
    first = weeks[0]
    original = {p["id"] for p in squad["picks"]}
    owned = original
    for step in weeks:
        active = (owned - set(step["outs"])) | set(step["ins"])
        require(
            len(active) == 15 and set(step["xi"]) <= active, "Inconsistent weekly squad"
        )
        step["bench"] = sorted(active - set(step["xi"]))
        if step["chip"] != "freehit":
            owned = active
    plan = dict(
        weeks=weeks,
        ins=first["ins"],
        outs=first["outs"],
        bank_after=first["bank"],
        net_points=selected["net"],
        hit=sum(w["hit"] for w in weeks),
    )
    held = fixed_plan(players, original, weekly)
    hold = dict(
        weeks=held,
        ins=[],
        outs=[],
        bank_after=squad["bank"],
        net_points=outcome["hold"],
        hit=0,
    )
    return dict(
        plan=plan,
        hold=hold,
        gain=outcome["gain"],
        # This gameweek only: the decision the manager commits to now.
        gain_now=round(first["net"] - held[0]["projected"], 3),
        moves=sum(len(w["ins"]) for w in weeks),
        strategy=outcome["strategy"],
        selected=outcome["selected"],
        totals=outcome["totals"],
        stress=outcome["stress"],
        planner=outcome["planner"],
        chip_strategy=outcome["chip_strategy"],
        joint={k: outcome["joint"][k] for k in ("net", "candidates", "optimal", "gap")}
        if outcome["joint"]
        else None,
    )


def advise(
    s,
    squad,
    out=None,
    horizon=4,
    limit=1,
    model=None,
    include_plan=True,
    *,
    schedule=None,
    ft_value=FT_VALUE,
    decay=DECAY,
):
    require(squad.get("season", s["season"]) == s["season"], "Squad season mismatch")
    strategy = dict(ft_value=ft_value, decay=decay)
    if schedule is not None:
        planner = "best" if schedule.get("joint") else PLANNER
        schedule = strategy | dict(planner=planner) | schedule
    players = index(s["players"])
    selling = validate(players, squad)
    weekly = project(s, horizon)
    result = dict(
        season=s["season"],
        gw=s["gw"],
        deadline=s["deadline"],
        captured=s["captured"],
        snapshot=s["raw_sha256"],
        horizon=horizon,
        evidence_source="template",
        out=out,
        limit=limit,
        options=[],
    )
    if include_plan:
        result["alerts"] = [
            dict(
                id=i,
                status=players[i]["status"],
                news=players[i].get("news") or "Check availability",
            )
            for i in sorted(selling)
            if players[i]["status"] != "a"
        ]
    if out is None:
        require(include_plan, "Automatic selection requires a plan")
        comparison = (
            weekly_comparison(s, squad, players, weekly, horizon, limit, schedule)
            if schedule is not None
            else compare(players, squad, weekly, limit, **strategy)
        )
        plan = comparison["plan"]
        count = len(plan["ins"])
        result["comparison"] = comparison
        result["sales"] = sum(selling[i] for i in plan["outs"])
        result["purchases"] = sum(players[i]["now_cost"] for i in plan["ins"])
        result["explanation"] = (
            f"Transfer limit {limit}. The forecast includes captaincy and deducts {plan['hit']} points for transfers."
            if count
            else f"Hold your squad. No legal combination within the limit of {limit} improves projected points after hits"
            + (
                f" by more than the {ft_value:g}-point value of a saved free transfer."
                if ft_value
                else "."
            )
        )
        if schedule is not None:
            moves = sum(len(w["ins"]) for w in plan["weeks"])
            result["explanation"] = (
                f"{moves} transfer{'s' if moves != 1 else ''} over {horizon} gameweek{'s' if horizon != 1 else ''}. "
                f"Projected total includes captaincy and deducts {plan['hit']} points for transfers."
            )
            if schedule["ft_value"] or schedule["decay"] != 1:
                result["explanation"] += (
                    f" When choosing, a saved free transfer counts as {schedule['ft_value']:g} points"
                    f" and each later week counts {round((1 - schedule['decay']) * 100):g}% less."
                )
        return result

    score = {i: round(sum(v.values()), 3) for i, v in weekly.items()}
    result.update(shortlist(players, squad, out, score))
    result["explanation"] = explain(players, squad, result)
    profiles = build(s, horizon)
    result["outgoing_profile"] = profiles[out]
    for option in result["options"][:10]:
        option["profile"] = profiles[option["id"]]
    for option in result["options"]:
        option["weekly"] = weekly[option["id"]]
    if model and result["options"]:
        task = scenario(s, players, squad, out, score, horizon, Random(CFG["seed"]))
        try:
            if getattr(model, "tradeoff", False):
                checks = tradeoff.checked_choice(
                    task, model, teacher=getattr(model, "name", None) == CFG["teacher"]
                )
                metric = checks["metric"]
                # Always supply a verified comparison, even if a learned label is wrong.
                selected = metric or tradeoff.eligible(task)[0]
                statement = tradeoff.render(task, selected)
                result["explanation"] = explain(
                    players, squad, result, comparison=selected
                )
            else:
                raw, _ = model(prompt(task, "explain"))
                checks = assess(task, raw, "explain")
                statement = json.loads(raw)["reason"] if checks["success"] else None
            if statement:

                def name(match):
                    pid = int(match.group(1))
                    return f"{players[pid]['web_name']} ({pid})"

                reason = re.sub(r"[Pp]layer (\d+)", name, statement)
                if checks["success"]:
                    result["model_reason"] = reason
                else:
                    result["rule_reason"] = reason
            result["model_checks"] = checks
            result["evidence_source"] = (
                "verified model"
                if checks["success"]
                else (
                    "verified rule"
                    if checks.get("reason") == "single option"
                    else "template fallback"
                )
            )
        except (RuntimeError, TimeoutError, OSError) as exc:
            result.update(
                evidence_source="template fallback", model_error=type(exc).__name__
            )
    if include_plan:
        owned = {p["id"] for p in squad["picks"]}
        result["outgoing_weekly"] = weekly[out]
        result["comparison"] = compare(players, squad, weekly, limit, **strategy)
        held = fixed_plan(players, owned, weekly)
        for option in result["options"][:10]:
            after = (owned - {out}) | {option["id"]}
            lines = fixed_plan(players, after, weekly)
            first = lines[0]
            pid = option["id"]
            week = first["gw"]
            absent = weekly | {pid: weekly[pid] | {week: 0.0}}
            cover = fixed_plan(players, after, absent)[0]
            option["scenario"] = dict(
                captain=first["captain"],
                captain_hold=held[0]["captain"],
                early_gain=round(
                    first["projected"] - held[0]["projected"] - option["hit"], 3
                ),
                captain_bonus=weekly[first["captain"]][week],
                bench_points=round(
                    sum(weekly[i][week] for i in after - set(first["xi"])), 3
                ),
                cover_captain=cover["captain"],
                cover_in=sorted(set(cover["xi"]) - set(first["xi"])),
                missed_gain=round(
                    cover["projected"] - held[0]["projected"] - option["hit"], 3
                ),
            )
            option["gain"] = round(
                sum(w["projected"] for w in lines)
                - option["hit"]
                - result["comparison"]["hold"]["net_points"],
                3,
            )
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
    targets.add_argument(
        "--auto",
        action="store_true",
        help="Choose all sales and purchases, ignoring any saved sale",
    )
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
            squad, sample_out = sample(players, Random(44), 3)
            out = sample_out if args.model else None
            if not args.json:
                print("Illustrative simulated squad")
        if args.ask:
            out, args.horizon = resolve_question(s, squad, args.ask, args.horizon)
        if args.auto:
            out = None
        elif args.out is not None:
            out = args.out
        require(
            not args.adapter or args.model == "mlx", "Use --model mlx with an adapter"
        )
        from src.inference.factory import engine

        model = (
            engine(args.model, args.adapter) if args.model and out is not None else None
        )
        try:
            result = advise(
                s,
                squad,
                out,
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
    if "rule_reason" in result:
        print("Rule-based comparison ·", result["rule_reason"])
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
