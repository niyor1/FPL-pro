"""Shared storage conventions. Prices are always integer tenths of a million."""

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "configs/default.yaml").read_text())
DATA = ROOT / "data"
OUT = ROOT / "outputs"


def now():
    return datetime.now(timezone.utc)


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, delete=False, encoding="utf-8"
    ) as f:
        try:
            f.write(value if isinstance(value, str) else encode(value) + "\n")
        except BaseException:
            Path(f.name).unlink(missing_ok=True)
            raise
    os.replace(f.name, path)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def index(rows):
    result = {p["id"]: p for p in rows}
    require(len(rows) == len(result) > 0, "Missing or duplicate ID")
    return result
