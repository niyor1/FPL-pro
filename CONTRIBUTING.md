# Contributing to FPL-pro

Use Python 3.12, Node.js for the JavaScript syntax check, and Bash. Run commands from the project root.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements/dev.txt
bash scripts/checks.sh
```

This checks dependencies, formatting, lint, shell and JavaScript syntax, the test suite and the offline transfer benchmark. The benchmark should recommend Carlos Holt with £3.8m left. The tests need no live snapshots, accounts or trained adapters.

## Browser checks

Install Playwright in a test environment with `python -m pip install playwright==1.66.1` and `python -m playwright install chromium --only-shell`. Start `python -m src.web.run --demo` and run `python scripts/check_browser.py` in another terminal. Use the same port for both processes. The demo verifies public import is disabled. A server with a real mid-season snapshot also exercises the import form with a mocked API response. Add `--model` only on a server configured for model evidence.

## Changing the project

- Reproduce a defect with fictional players or a minimal test fixture. Include the expected transfer, hit, bank and hold comparison when applicable.
- Keep new decisions legal under the independent rules check. Store prices as integer tenths of £1m. Model outputs must pass validation before display.
- The [prospective protocol](configs/final-evaluation.yaml) reserves GW20–23. Preserve the [locked evaluation sources](configs/final-lock.json) when developing new policies. Avoid tuning on reserved examples.
- Keep personal squads in `*.local.json`. Exclude credentials, captures, generated logs, databases and weights from changes. Review screenshots for team information.
- Update the relevant [guides](docs/README.md), tests and changelog. See the [release procedure](docs/releasing.md) for packaging.

For issue reports include Python version, operating system, the command or dashboard steps and a minimal anonymised example. Avoid posting private team details.
