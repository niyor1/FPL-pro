"""Score minutes and appearance forecasts without conditioning on who played."""

from statistics import mean

from src.core import DATA, OUT, index, read, require, save
from src.forecast.rolling import build
from src.ingest.run import history, load


def audit(season):
    folds = []
    for gw, path in history(season).items():
        scorefile = DATA / "raw" / str(season) / "results" / f"{gw}.json"
        if not scorefile.exists():
            continue
        features = build(load(path), 1)
        actual = index(read(scorefile)["players"])
        pairs = [
            (r["fixtures"][0], actual[i]["stats"])
            for i, r in features.items()
            if len(r["fixtures"]) == 1 and i in actual
        ]
        if not pairs:
            continue
        metrics = dict(
            minutes_mae=mean(abs(f["minutes"] - y["minutes"]) for f, y in pairs)
        )
        for k, truth in [
            ("start", lambda y: y["starts"] > 0),
            ("sub", lambda y: y["starts"] == 0 and y["minutes"] > 0),
            ("sixty", lambda y: y["minutes"] >= 60),
        ]:
            metrics[k + "_brier"] = mean((f[k] - truth(y)) ** 2 for f, y in pairs)
        folds.append(dict(gw=gw, count=len(pairs), metrics=metrics))
    require(folds, "No completed snapshots with results")
    return dict(
        folds=folds,
        summary={
            k: round(mean(r["metrics"][k] for r in folds), 4)
            for k in folds[0]["metrics"]
        },
    )


if __name__ == "__main__":
    r = audit(2026)
    save(OUT / "minutes-2026.json", r)
    print(r["summary"])
