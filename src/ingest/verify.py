"""Rebuild each saved player table from raw inputs and verify its timestamp and digest."""

from datetime import datetime

from src.core import DATA, read, require
from src.ingest.run import load, normalise


def verify():
    paths = sorted((DATA / "processed").glob("*/gw*.json"))
    require(paths, "No captures to verify")
    for path in paths:
        snapshot = load(path)
        raw = DATA / "raw" / path.parent.name / path.stem
        rebuilt = normalise(
            read(raw / "bootstrap-static.json"),
            read(raw / "fixtures.json"),
            datetime.fromisoformat(snapshot["captured"]),
            snapshot["source"],
        )
        require(rebuilt == snapshot, f"Inconsistent capture {path}")
    return len(paths)


if __name__ == "__main__":
    print("Verified snapshot pairs", verify())
