"""Verify the public distribution without using local data, models or Git."""

import re
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from scripts.release import ROOT, build, sources
from src.core import CFG, digest, read
from src.eval.reserve import final_protocol


def test_frozen_sources_match_evaluation_protocol():
    lock = read(ROOT / "configs/final-lock.json")
    assert digest(final_protocol()) == lock["plan"]
    assert CFG["revision"] == lock["revision"]
    for name, checksum in lock["code"].items():
        assert sha256((ROOT / f"src/{name}.py").read_bytes()).hexdigest() == checksum


def test_local_documentation_links_ship():
    files = set(sources(ROOT))
    for name in files:
        if name.suffix != ".md":
            continue
        page = ROOT / name
        for link in re.findall(r"\]\(([^)]+)\)", page.read_text()):
            if link.startswith(("http:", "https:")):
                continue
            path, _, anchor = link.partition("#")
            target = (page.parent / path).resolve() if path else page
            assert target.relative_to(ROOT) in files, (name, link)
            if anchor and target.suffix == ".md":
                headings = re.findall(r"^#+ (.+)$", target.read_text(), re.MULTILINE)
                assert anchor in {
                    re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                    for h in headings
                }, (name, link)


def test_archive_is_reproducible_and_excludes_local_state(tmp_path):
    checkout = tmp_path / "working"
    for name in sources(ROOT):
        path = checkout / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / name).read_bytes())
    for name in (
        ".env",
        "configs/secrets.yaml",
        "data/raw/capture.json",
        "outputs/session.log",
        "docs/private.local.json",
        "adapters/model.safetensors",
        "scripts/debug.local.py",
        "examples/personal.json",
        "docs/.hidden/notes.md",
    ):
        path = checkout / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("private")
    archive = build(checkout)
    with ZipFile(archive) as bundle:
        assert bundle.testzip() is None
        assert {Path(p).relative_to(archive.stem) for p in bundle.namelist()} == set(
            sources(ROOT)
        )
        bundle.extractall(tmp_path)
    copy = build(tmp_path / archive.stem)
    assert copy.read_bytes() == archive.read_bytes()
    checksum = sha256(archive.read_bytes()).hexdigest()
    assert (
        archive.with_suffix(".zip.sha256").read_text()
        == f"{checksum}  {archive.name}\n"
    )
