# Project status

15 December 2026 · [Roadmap](ROADMAP.md) · [Release notes](CHANGELOG.md) · [Earlier work log](docs/archive/progress-2026-12-15.md)

## Initial source release · 0.1.0

- [x] Audit the working tree and confirm the original 118 offline tests pass.
- [x] Separate planner setup from research and local MLX training.
- [x] Make the week-by-week dashboard usable with fictional data on first launch.
- [x] Consolidate current guides, historical research and future plans.
- [x] Build a source archive and verify it outside the working tree.

## Waiting for evidence

- [ ] Collect independent, blinded ratings of explanation usefulness.
- [ ] Evaluate the frozen GW20–23 comparison as eligible snapshots become available. Preserve the protocol, model revision, code and adapter hashes in [the lock](configs/final-lock.json).

See [validation](docs/validation.md) for the scope of the historical evidence.

## Verification and publication

- The extracted source passed 123 tests, dependency checks, Ruff, shell and JavaScript syntax checks and the synthetic transfer benchmark on macOS arm64 with Python 3.12.
- Chromium passed the desktop and mobile workflows in demo mode and on the local GW16 dashboard. The demo worked with the planner dependencies alone.
- The release tests verify local documentation links, frozen source hashes, archive exclusions and repeatable builds. The local prospective check confirmed the original adapters and reported GW20–23 pending.
- The [CI workflow](.github/workflows/checks.yml) covers Linux and macOS. Hosted runs are unverified. No tag or public release has been created.
- The [source builder](scripts/release.py) writes the ZIP and SHA-256 under `outputs/releases/`. See the [release procedure](docs/releasing.md) before publishing from a reviewed commit.
