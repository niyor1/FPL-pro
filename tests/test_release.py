"""Verify the public distribution without using local data, models or Git."""

import re
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts.release import ROOT, build, check_checkout, sources
from src.core import CFG, digest, read
from src.eval.prospective import locked_source
from src.eval.reserve import final_protocol


def test_frozen_sources_match_evaluation_protocol():
    lock = read(ROOT / "configs/final-lock.json")
    assert digest(final_protocol()) == lock["plan"]
    assert CFG["revision"] == lock["revision"]
    for name, checksum in lock["code"].items():
        assert sha256(locked_source(name).read_bytes()).hexdigest() == checksum


def test_local_documentation_links_ship():
    files = set(sources(ROOT))
    directories = {parent for file in files for parent in file.parents}
    for name in files:
        page = ROOT / name
        if name.suffix == ".md":
            links = re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf-8"))
        elif name.suffix == ".html" and "prototypes" in name.parts:
            links = re.findall(
                r'(?:href|src)="([^"]+)"', page.read_text(encoding="utf-8")
            )
        else:
            continue
        for link in links:
            if link.startswith(("http:", "https:")):
                continue
            path, _, anchor = link.partition("#")
            target = (page.parent / path).resolve() if path else page
            destinations = directories if path.endswith("/") else files
            assert target.relative_to(ROOT) in destinations, (name, link)
            if anchor and target.suffix == ".md":
                text = target.read_text(encoding="utf-8")
                headings = re.findall(r"^#+ (.+)$", text, re.MULTILINE)
                anchors = set(re.findall(r'<a\s+id="([^"]+)"', text))
                anchors.update(
                    re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                    for h in headings
                )
                assert anchor in anchors, (name, link)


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
        "docs/reviews/full-project-review/screenshots/private.png",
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


def test_clean_release_requires_only_tracked_files(tmp_path, monkeypatch):
    status = ""

    def git(cmd, *, cwd, text):
        assert cwd == tmp_path and text
        if cmd[1] == "status":
            return status
        assert cmd[1:] == ["ls-files", "-z"]
        return "src/core.py\0"

    monkeypatch.setattr("scripts.release.subprocess.check_output", git)
    files = [Path("src/core.py")]
    check_checkout(tmp_path, files)
    with pytest.raises(ValueError, match="Untracked release file"):
        check_checkout(tmp_path, [*files, Path("scripts/ignored.py")])
    status = " M src/core.py"
    with pytest.raises(ValueError, match="clean checkout"):
        check_checkout(tmp_path, files)
