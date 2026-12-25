"""Build a deterministic source ZIP from the public parts of this checkout."""

from hashlib import sha256
from pathlib import Path
from re import fullmatch
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
# Local JSON, training runs, captures and private configuration never need globbing.
FILES = """
.gitattributes .gitignore .github/workflows/checks.yml LICENSE VERSION
README.md CHANGELOG.md ROADMAP.md PROGRESS.md CONTRIBUTING.md
requirements.txt requirements.lock requirements/planner.txt requirements/dev.txt
requirements/research.txt benchmarks/prompt.txt examples/benchmark.json examples/squad.json
deploy/fpl-pro.service
configs/deadlines-2025.json configs/horizon-2025.json configs/default.yaml configs/lora.yaml configs/final-evaluation.yaml configs/final-lock.json
src/web/index.html src/web/app.js src/web/style.css src/eval/review.html
src/web/analytics.html src/web/analytics.js src/web/analytics.css docs/phase2.json docs/analytics.png
docs/dashboard.png docs/event-models.json docs/improvements.json docs/metrics.json docs/forecast-league.json docs/horizon.json
docs/offline-evaluation.json docs/planning.json docs/previous-season.json docs/points-2025.json
docs/replication.json docs/seven-policies.json docs/teacher-holdout.json docs/teacher.json
""".split()
# Ship the public review attachments without sweeping in unrelated local files.
REVIEW_ASSETS = """
backlog.json
prototypes/common.js
prototypes/concept-1-minimal.html
prototypes/concept-2-advanced.html
prototypes/concept-3-progressive.html
prototypes/data.js
prototypes/index.html
prototypes/proto.css
screenshots/demo-tablet-820-above-fold.png
screenshots/prototype-concept-1-minimal-mobile.png
screenshots/prototype-concept-2-advanced-desktop.png
screenshots/prototype-concept-3-progressive-desktop.png
screenshots/prototype-concept-3-progressive-mobile.png
screenshots/real-desktop-1920-above-fold.png
screenshots/real-laptop-1366-full.png
screenshots/real-laptop-1366-manual-full.png
screenshots/real-mobile-390-above-fold.png
screenshots/real-mobile-390-full.png
""".split()
FILES.extend(f"docs/reviews/full-project-review/{name}" for name in REVIEW_ASSETS)
PATTERNS = (
    "src/**/*.py",
    "tests/*.py",
    "benchmarks/*.py",
    "scripts/*.py",
    "scripts/*.sh",
    "docs/**/*.md",
)


def sources(root):
    files = {root / name for name in FILES}
    for pattern in PATTERNS:
        files.update(root.glob(pattern))
    for path in sorted(files):
        name = path.relative_to(root)
        if (
            any(part.startswith(".") for part in name.parts)
            and name.as_posix() not in FILES
        ):
            continue
        if ".local." in path.name:
            continue
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f"Missing or linked release file: {name}")
        yield name


def build(root=ROOT):
    root = root.resolve()
    version = (root / "VERSION").read_text().strip()
    if not fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Expected VERSION to contain major.minor.patch")
    prefix = f"fpl-pro-{version}"
    target = root / "outputs/releases" / f"{prefix}.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    files = list(sources(root))
    with ZipFile(target, "w") as archive:
        for name in files:
            # ZipInfo fixes the timestamp. Normalise modes regardless of the local umask.
            entry = ZipInfo(f"{prefix}/{name.as_posix()}")
            entry.create_system = 3
            entry.external_attr = (0o100755 if name.suffix == ".sh" else 0o100644) << 16
            archive.writestr(entry, (root / name).read_bytes(), ZIP_DEFLATED)
    checksum = sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".zip.sha256").write_text(f"{checksum}  {target.name}\n")
    return target


if __name__ == "__main__":
    print(build())
