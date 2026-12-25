# Project status

25 December 2026 · [Roadmap](ROADMAP.md) · [Release notes](CHANGELOG.md) · [Earlier work log](docs/archive/progress-2026-12-15.md)

## 0.2.0 source release candidate

The dashboard plans up to eight deadlines together. The [analytics view](docs/experiments.md#phase-2-and-model-analytics) compares ten forecasts with holding. Aggregate reports ship in the ZIP. Personal squads, historical captures, local rankings, model weights and the forward-test ledger stay on the host.

- The local Python 3.12 checks cover 212 tests, dependency consistency, Ruff, shell and JavaScript syntax, the offline benchmark and reproducible packaging.
- Chromium exercised the planner and analytics on desktop and mobile layouts, using the offline demo and a saved GW17 capture. Public team import used a simulated response.
- The frozen protocol and adapter checks passed. The separate GW20–23 comparison remains pending. See [validation](docs/validation.md) for the scope of the historical evidence.
- This is a local candidate. Publication still needs a reviewed clean commit and [CI checks](.github/workflows/checks.yml) on that commit. Use the [release procedure](docs/releasing.md) to verify the ZIP and checksum.

## Next checks

- [ ] Smoke-test the [private deployment](docs/deployment.md) on the chosen host. Confirm a data refresh and restart, then check the planner and analytics through the tunnel.
- [ ] Run the [manual shortlist regression](ROADMAP.md) against the GW13 case and report how often the team-level choice changes.
- [ ] Collect independent, blinded ratings of explanation usefulness.
- [ ] Evaluate the frozen GW20–23 comparison as eligible snapshots become available. Preserve the protocol, model revision, code and adapter hashes in [the lock](configs/final-lock.json).
