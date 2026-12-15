"""Rebuild each saved player table from raw inputs and verify its timestamp and digest."""

import argparse
from datetime import datetime

from src.core import DATA, read, require, save
from src.ingest.run import load, normalise


def verify(upgrade=False):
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
        if upgrade and rebuilt != snapshot:
            # Only append columns. Never hide changes to stored values or raw hashes.
            old_view = rebuilt.copy()
            for table in ("players", "fixtures"):
                old_view[table] = [
                    {key: new[key] for key in old}
                    for old, new in zip(snapshot[table], rebuilt[table], strict=True)
                ]
            require(
                old_view == snapshot, f"Unexpected change to existing data in {path}"
            )
            save(path, rebuilt)
            snapshot = load(path)
        require(rebuilt == snapshot, f"Inconsistent capture {path}")
    return len(paths)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--upgrade",
        action="store_true",
        help="Add new processed fields from verified raw captures",
    )
    print("Verified snapshot pairs", verify(parser.parse_args().upgrade))
