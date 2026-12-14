"""Audit an optional external CSV (name,team) against one snapshot. No silent joins."""

import argparse
import csv
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from rapidfuzz.fuzz import ratio

from src.core import OUT, require, save
from src.ingest.run import latest, load


def normalize(name):
    return "".join(
        c for c in unicodedata.normalize("NFKD", name.casefold()) if c.isalnum()
    )


def match(snapshot, rows, threshold=85):
    teams = defaultdict(list)
    for p in snapshot["players"]:
        teams[snapshot["teams"][str(p["team"])]].append(p)
    report = []
    for row in rows:
        name = normalize(row["name"])
        require(name, "Empty player name")
        team = row["team"].strip().upper()
        candidates = sorted(
            ((ratio(name, normalize(p["web_name"])), p["id"]) for p in teams[team]),
            reverse=True,
        )
        shortlist = [
            dict(id=i, score=round(s, 2)) for s, i in candidates[:3] if s >= threshold
        ]
        exact = [i for s, i in candidates if s == 100]
        status = (
            "exact" if len(exact) == 1 else ("review" if shortlist else "unmatched")
        )
        report.append(
            dict(
                name=row["name"],
                team=team,
                status=status,
                id=exact[0] if len(exact) == 1 else None,
                candidates=shortlist,
            )
        )
    counts = Counter(r["id"] for r in report)
    for r in report:
        if r["id"] is not None and counts[r["id"]] > 1:
            r.update(status="review", id=None)
    return dict(
        snapshot=snapshot["raw_sha256"],
        counts=dict(Counter(r["status"] for r in report)),
        rows=report,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    with args.csv.open(encoding="utf-8-sig") as handle:
        result = match(load(args.snapshot or latest()), csv.DictReader(handle))
    save(OUT / "matches.json", result)
    print(result["counts"])
