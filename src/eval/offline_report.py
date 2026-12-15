"""Regenerate aggregate offline results without training, downloads or inference."""

import json

from src.backtesting.paired import benchmark
from src.core import ROOT, save
from src.eval.offline import audit
from src.eval.reserve import reserve
from src.ingest.verify import verify


def main():
    captures = verify()
    report = dict(comparisons=audit(), reserve=reserve(), league=benchmark())
    path = ROOT / "docs/offline-evaluation.json"
    save(path, json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(f"Verified {captures} captures. Saved {path}")


if __name__ == "__main__":
    main()
