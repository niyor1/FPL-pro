"""Local experiment ledger. Inputs and aggregate metrics only, no private squad data."""

import resource
import sqlite3
import subprocess
import sys
import time
from contextlib import closing, contextmanager
from hashlib import sha256

from src.core import CFG, OUT, ROOT, encode, now

DB = OUT / "history.sqlite3"


def source():
    try:
        git = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        git = None
    h = sha256()
    for path in sorted(
        [
            *(ROOT / "src").rglob("*.py"),
            *(ROOT / "configs").glob("*.yaml"),
            ROOT / "requirements.lock",
        ]
    ):
        h.update(str(path.relative_to(ROOT)).encode())
        h.update(path.read_bytes())
    return dict(commit=git, code_hash=h.hexdigest())


@contextmanager
def connection():
    DB.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(DB, timeout=15)) as db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS runs (
           id INTEGER PRIMARY KEY, kind TEXT NOT NULL, started TEXT NOT NULL,
           state TEXT NOT NULL, metadata TEXT NOT NULL, seconds REAL,
           peak_mib REAL, results TEXT)""")
        with db:
            yield db


@contextmanager
def experiment(kind, **settings):
    metadata = {
        **source(),
        "seed": settings.get("training_seed", CFG["seed"]),
        "settings": settings,
    }
    with connection() as db:
        rid = db.execute(
            "INSERT INTO runs(kind,started,state,metadata) VALUES(?,?,'running',?)",
            (kind, now().isoformat(), encode(metadata)),
        ).lastrowid
    start = time.monotonic()
    results = {}
    status = "failed"
    try:
        yield results
        status = "complete"
    except BaseException as exc:
        results["error"] = type(exc).__name__
        raise
    finally:
        # Process high-water mark. Excludes any separately served Ollama model.
        who = resource.RUSAGE_CHILDREN if kind == "train" else resource.RUSAGE_SELF
        peak = resource.getrusage(who).ru_maxrss / (
            1024**2 if sys.platform == "darwin" else 1024
        )
        with connection() as db:
            db.execute(
                "UPDATE runs SET state=?,seconds=?,peak_mib=?,results=? WHERE id=?",
                (
                    status,
                    round(time.monotonic() - start, 4),
                    round(peak, 2),
                    encode(results),
                    rid,
                ),
            )


if __name__ == "__main__":
    with connection() as db:
        for row in db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 20"):
            print(encode(dict(row)))
