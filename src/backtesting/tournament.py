"""Paired historical comparison. No live league, manager accounts or future labels."""

from src.backtesting.league import choose, decide, initial, roster, standings
from src.backtesting.risk import moves, simulate
from src.core import CFG, OUT, digest, encode, index, read, require, save
from src.forecast.model import scores
from src.ingest.run import history, load
from src.optimiser.timeline import timeline
from src.tracking import experiment


def assisted(model, players, values, state, gw):
    hold = choose(players, state, values, gw, force=([], []))
    options = [hold]
    for metric in [values, {i: float(p["form"]) for i, p in players.items()}]:
        move = choose(players, state, metric, gw)
        if move["ins"] and all(
            r["ins"] != move["ins"] or r["outs"] != move["outs"] for r in options
        ):
            options.append(
                choose(players, state, values, gw, force=(move["outs"], move["ins"]))
            )
    rows = []
    for n, option in enumerate(options):
        rows.append(
            dict(
                option=n,
                projected=option["lineup"]["utility"],
                bank_tenths=option["after"]["bank"],
                moves=len(option["ins"]),
                incoming_form=[float(players[i]["form"]) for i in option["ins"]],
            )
        )
    prompt = (
        "Choose one legal FPL plan for this week. Maximise projected XI points. Prefer fewer transfers in a tie. Return the option number only. "
        + encode(rows)
    )
    answer, _ = model(prompt)
    valid = answer.strip() in {str(i) for i in range(len(options))}
    choice = options[int(answer.strip())] if valid else hold
    return choice | dict(model=dict(prompt=prompt, reply=answer, valid=valid))


def tournament(replay, model, *, seed=42):
    require(replay["horizon"] == 1, "Requires a one-week replay")
    season = replay["season"]
    paths = history(season)
    results = []
    previous = None
    extra = {}
    prior = {}
    for fold in replay["folds"]:
        gw = fold["gw"]
        train = [g for g in fold["train"] if g < gw and g in prior]
        if len(train) >= 3:
            s = load(paths[gw])
            require(
                s["raw_sha256"] == fold["snapshot"],
                "Rebuild replay after snapshot changes",
            )
            players = index(s["players"])
            start = (
                initial(players, seed=seed, position=seed % 4 + 1)
                if previous is None
                else None
            )
            baseline = decide(s, previous, start=start)
            previous = baseline
            if not extra:
                extra = {k: start for k in ("boosted", "multi", "risk", "assisted")}
            values = scores(s, 1)
            other = {}
            other["boosted"] = choose(
                players,
                extra["boosted"],
                {int(k): v for k, v in fold["boosted"].items()},
                gw,
            )
            next_move = timeline(
                s, roster(players, extra["multi"]), min(3, 39 - gw), 1
            )["plan"]["weeks"][0]
            other["multi"] = choose(
                players,
                extra["multi"],
                values,
                gw,
                force=(next_move["outs"], next_move["ins"]),
            )
            proposal = choose(players, extra["risk"], values, gw)
            hold = choose(players, extra["risk"], values, gw, force=([], []))
            gain = proposal["lineup"]["utility"] - hold["lineup"]["utility"]
            risk = simulate(
                gain, [prior[g] for g in train], f"{CFG['seed']}/league/{gw}"
            )
            other["risk"] = (
                proposal if risk["improve"] >= 0.55 and risk["average"] > 0 else hold
            ) | dict(risk=risk)
            other["assisted"] = assisted(model, players, values, extra["assisted"], gw)
            extra = {k: v["after"] for k, v in other.items()}
            results.append(
                baseline | dict(choices=baseline["choices"] | other, train=train)
            )
        prior[gw] = list(moves(fold))
    require(results, "Insufficient warmup weeks")
    require(
        len({digest(row["before"]) for row in results[0]["choices"].values()}) == 1,
        "Starting squad mismatch",
    )
    return dict(
        decisions=results,
        model=model.identity,
        valid_replies=sum(r["choices"]["assisted"]["model"]["valid"] for r in results),
        **standings(results, season),
    )


if __name__ == "__main__":
    from src.inference.models import MLX

    model = MLX()
    replay = read(OUT / "replay-2026-1.json")
    with experiment(
        "tournament", model=model.identity, replay_hash=digest(replay)
    ) as run:
        result = tournament(replay, model)
        run["metrics"] = result["totals"]
    save(OUT / "tournament-2026.json", result)
    print(result["totals"], result["valid_replies"], "valid responses")
