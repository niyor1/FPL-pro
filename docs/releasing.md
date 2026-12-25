# Preparing a source release

Use the [development setup](../CONTRIBUTING.md). The [version file](../VERSION) supplies the archive name. The builder reads files from its own project root, including new source files. A candidate may include uncommitted changes. For publication, use `python scripts/release.py --clean` from the reviewed commit. This checks Git status and rejects untracked files even when ignored files match a source glob. CI uses the same option. Compare checksums using the same Python and compression environment.

1. Update the version, [release notes](../CHANGELOG.md), [status](../PROGRESS.md) and [roadmap](../ROADMAP.md). Review `git status --short`, including untracked files, and run `git diff --check`.
2. Run `bash scripts/checks.sh`. This includes local link checks, frozen source checks and a repeated archive build. Where the two original adapters are available, also run `python -m src.eval.prospective` to check their identity and deadline readiness. Keep the original lock unchanged.
3. Run the following commands from the repository root on macOS or Linux for a local candidate. Use the clean option above for the final build.

```bash
python scripts/release.py
name="fpl-pro-$(cat VERSION)"
(cd outputs/releases && shasum -a 256 -c "$name.zip.sha256")
python -m zipfile -l "outputs/releases/$name.zip"
scratch=$(mktemp -d)
python -m zipfile -e "outputs/releases/$name.zip" "$scratch"
cd "$scratch/$name"
python3.12 -m venv "$scratch/env"
source "$scratch/env/bin/activate"
python -m pip install -r requirements/planner.txt
python -m src.advisor --benchmark
python -m src.web.run --demo
```

4. Review the file list for accidental additions. Only public code, guides, examples, configuration and selected aggregate reports belong in the ZIP. The [builder](../scripts/release.py) has explicit lists for assets and data. Check new Python, shell and Markdown files before distribution. Building again replaces the local ZIP and checksum of that version.
5. Verify the weekly dashboard, model analytics and mobile layout using the [browser check](../CONTRIBUTING.md#browser-checks). Stop the server, install `requirements/dev.txt` in the extracted environment and run `bash scripts/checks.sh` again.
6. Confirm the Linux and macOS checks passed for the exact release commit. Compare the ZIP and SHA-256 against the clean, reviewed source. If approved for publication, tag the matching commit and attach both files to the release. The builder does not modify Git or upload anything.

For installation on a private host, see the [deployment guide](deployment.md). The ZIP is a source distribution. It needs Python dependencies installed separately. Historical captures and local adapters are deliberately absent. See the [experiments guide](experiments.md) for prerequisites.
