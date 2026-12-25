# Using the transfer planner

[Installation](../README.md#start-here) · [Research setup](experiments.md) · [Roadmap](../ROADMAP.md)

## Plan with a real snapshot

Run these commands in the activated environment at the project root. Stop any demo on the same port first.

```bash
python -m src.ingest.run
python -m src.web.run
```

Open [the local planner](http://127.0.0.1:8765). It starts with a simulated squad. Edit the player lists, bank and selling prices, or load [an example squad](../examples/squad.json). Leave **Optimise whole squad** selected, choose the maximum transfers per week and the number of gameweeks, then select **Find best plan**. The headline covers the first deadline. **Week-by-week transfer plan** shows every deadline, including holds, free transfers, hit points, next bank and captain. Each pitch preview and bench follows that week's squad. Wildcard and Free Hit override the normal transfer limit. The gain and hit totals cover the entire window.

Switch to **Replace one player** for a specific sale and optional model comparisons. Choose a shortlist row to compare fixtures and expected minutes. **Ask about this recommendation** accepts questions such as “Why not the runner-up?” followed by “Bank?” or “Should I hold?”. Switch between holding and making moves on the pitch. **Save squad** exports JSON. Comparisons stay in this tab unless you opt to keep the latest ten in browser storage. **Clear** removes them.

**Import a public FPL team** reads the last deadline’s picks by team ID. It sends the ID to the public FPL API. Check changes since that deadline, replace the market-price placeholders with your actual selling prices, check the bank and enter your remaining free transfers. A previous Free Hit requires a manual squad. The app never requests a password or submits a move.

The server binds only to 127.0.0.1 and uses the snapshot loaded at startup. Restart after capturing fresh data. Stop it with Ctrl+C. For historical replay pass a processed JSON file with `--snapshot`. The standalone dashboard uses deterministic explanations and requires no model service.

## Command line

The advisor compares moves at the first deadline. For a week-by-week sequence, use the [timeline commands](#weekly-plans) below. The sample squad and player IDs refer to the 2026/27 snapshot.

```bash
python -m src.advisor
python -m src.advisor --auto --squad examples/squad.json --limit 2
python -m src.advisor --squad examples/squad.json --out 460 --horizon 4 --limit 2 --planner joint
python -m src.advisor --squad examples/squad.json --ask 'Who should I replace Willock with for 3 weeks?'
python -m src.advisor --squad examples/squad.json --json
```

Use `--auto` to ignore a previously saved outgoing player. Automatic recommendations use the numerical solver. Optional model explanations apply to single-player comparisons.

A squad has a season, 15 distinct picks with FPL IDs and selling prices, a bank balance, free transfers and an optional outgoing ID. Prices in JSON use integer tenths of £1m. A selling price of 50 means £5.0m. The web form uses £m. When changing an owned player the form defaults to market price, so check the actual selling price. Question support recognises replacement requests using a unique owned display name or #ID and an optional number of weeks.

## Weekly plans

The single-player view ranks replacements by individual projected points and assumes the specified sale. Check the separate XI gain before acting. Click a shortlist row or type “Compare #123” with a shortlisted ID. The chart and follow-up answers use the player named above the question box. A new comparison resets the selection to the first row.

The whole-squad solver allows zero to five transfers now, selects a legal XI and captain for each week, and subtracts four points per extra transfer. A negative gain in the forced view favours holding. The planner only buys selectable players with status `a`. The default joint planner chooses when to act over the whole window. A chip scenario compares the plan with holding the squad without chips, so its gain includes the chip effect.

Use **Chip, price and search options** and **Update weekly plan** to change the scenario. It carries bank and free transfers forward using today's projections. Optionally choose a single chip you still have and raise future purchase prices by £0.1m. Under **Your squad → Chip history and settings**, mark chips already used in this half and indicate a previous Free Hit. The dashboard stores these flags with the gameweek they refer to (`chips_as_of`). A saved squad can also include dated entries such as `"chip_history": [{"gw": 14, "chip": "triple"}]`. The planner preserves these entries and locks the corresponding checkboxes. Correct a mistaken date in the JSON file and reload it. The half resets in GW20, but a GW19 Free Hit still rules out a GW20 Free Hit. Review undated flags in older files before applying chips.

The dashboard plans up to eight deadlines together using a shortlist of candidates. It values a free transfer left at the end at 1.5 points and discounts future projections by 10% each week. Hits count in full. The displayed points totals are undiscounted. An optimal result applies only to that candidate pool and strategy. The planner omits vice-captain fallback and automatic substitutions.

For up to four weeks, **Also run the week-by-week planner** compares the joint plan against rolling plans that allow transfers now or wait one week. It selects the best strategy score. On the command line, `--planner joint` selects joint planning alone, `--planner rolling` runs only the rolling plans and `--planner best` compares both. The timeline CLI defaults to rolling, and `--joint` is shorthand for comparing both.

```bash
python -m src.optimiser.timeline --horizon 4 --limit 2 --planner joint
python -m src.optimiser.timeline --chip triple --chip-gw 17 --stress
```

Choose a chip week inside the current horizon. The command uses a simulated squad unless you supply `--squad`.

### Automatic chip strategy

1. Choose **Optimise whole squad** and a window of one to eight gameweeks. Tick **Recommend chips**. The default plan leaves chips unused until you opt in.
2. In **Chip history and settings**, check used chips and whether you played Free Hit last week. Public team import only reports the last deadline. Confirm the bank, selling prices and free transfers too.
3. Click **Find plan with chips**. The recommendation lists each chip and week, including the captain or scoring bench where applicable. Ask **Chips?** to repeat the advice. The weekly plan and pitch use those same choices.

The planner solves twice with the same squad, projections, transfer limits and price assumptions. **Vs the no-chip plan** compares the two projected totals after hits, allowing each plan to choose different transfers. **Vs hold** compares with keeping the starting squad and playing no chips. The chip comparison includes any changes to transfers, lineups and captaincy.

The [2026/27 chip rules](https://www.premierleague.com/en/news/4679879/whats-happening-with-fpl-chips-in-202627) allow one chip per week and one of each type per half. First-half chips expire after GW19. The solver restores the previous squad after a Free Hit and excludes consecutive Free Hits across the reset. A Wildcard keeps the rebuilt squad. The planner assumes an existing squad and skips both transfer chips in GW1.

**Value of saving each chip** starts at 8 points. This is an adjustable assumption about future opportunities. When a chip could still be used after the window, playing it incurs that cost in the selection score. Chips expiring inside the window cost zero to use. Set the value to 0 to optimise for this window alone, or raise it to save chips for later. The displayed projections exclude this adjustment. Future fixture changes and opportunities beyond the chosen weeks are unknown.

The joint search considers several chips together. The slower rolling comparison is disabled in this mode. A time limit warning means the best plan found may be improved. If the chip search returns no feasible plan in time, the dashboard keeps the ordinary plan and suggests a shorter window. You can still test one fixed chip with **Chip, price and search options**.

The equivalent CLI command is `python -m src.optimiser.timeline --horizon 4 --chip auto --chip-value 8`. For the whole-squad API, send `"chip": "auto"` with an optional `"chip_value"` from 0 to 50, and omit `chip_gw`. The response includes `comparison.chip_strategy` and the chosen chips in `comparison.plan.weeks`.

### Explore a multi-week plan

```bash
python -m src.optimiser.timeline --horizon 3 --joint --stress
```

The dashboard also accepts “Hit?”, “Cover?”, “Chips?”, “Captain?” and “Short vs long?” after a comparison. The cover scenario recalculates the first XI assuming the new player will miss the first gameweek. The chip answer holds the lineup fixed. Use the timeline to optimise with one selected chip.

## Troubleshooting

- **No upcoming deadline**. Live capture needs a unique upcoming gameweek. Use `--demo` or `--snapshot` between seasons.
- **Stale data**. Compare the capture time and deadline in the header. Capture again, restart the server and reload the page.
- **Port busy**. Run `python -m src.web.run --port 8766` and open the matching address. When using SSH, forward that same port at both ends. The dashboard checks the browser origin.
- **Imported squad differs from the app**. Public picks lag the current squad. Review recent transfers, actual selling prices, bank, free transfers and used chips before relying on a plan. Public import includes the chip reported for the last deadline. Enter earlier chip use yourself.
- **Demo file rejected**. Fictional players have separate IDs. Open saved demo squads in demo mode.
