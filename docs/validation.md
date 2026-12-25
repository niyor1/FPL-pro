# FPL-pro validation · 15 December 2026

This report describes the 15 December experiments. At that point we recommended the original projection and rolling planner because more complex strategies showed no consistent gain. The [current dashboard](planner.md#weekly-plans) now uses joint planning for up to eight deadlines. See [recent forecast comparisons](experiments.md#phase-2-and-model-analytics) for subsequent research.

[Forecast details](event-models.json) · [Planning replay](planning.json) · [Seven strategies](seven-policies.json) · [Adapter replication](replication.json) · [Earlier audit](offline-evaluation.md)

## Does the 27B teacher improve the student?

**There is no consistent improvement across training seeds.** We kept both 500-example datasets, the same 4B base and 100 training updates per run. Each adapter saw the same five evaluation batches of 20 comparisons. The 200 displayed player IDs were absent from earlier candidate lists. The [replication report](replication.json) includes weight hashes, token counts, timing, paired differences and the raw label distributions.

| Training seed | Rule labels, raw | Two-order teacher labels, raw | Rule, multiple options | Teacher, multiple options |
|---|---:|---:|---:|---:|
| 42 | 77/100 | 90/100 | 16/16 | 16/16 |
| 73 | 91/100 | 84/100 | 16/16 | 15/16 |
| 109 | 69/100 | 62/100 | 16/16 | 16/16 |

The teacher-trained student passed 236 of 300 raw checks against 237 for the control. There are only 100 distinct cases, so these repetitions share evidence. The per-seed bootstrap intervals describe case variation for fixed weights and exclude training variation. The direction reversing across seeds matters more than the lead on seed 42.

The rule engine rechecked the legality, remaining bank and hit for all 200 alternatives. It bypassed each student on 84 single-option prompts per run and replaced one unsupported multiple-option reply across all six runs. All 600 checked outputs used supported facts. For each training seed, the two students differed on just one final comparison. This does not establish which statement helps a manager more. Each training run took 94–102 seconds and peaked at about 3.3 GiB process RSS. Inference took roughly 21 seconds per 100 prompts on this Mac.

The original students and fixed Python rule produced different statements on three cases in total. Run `python -m src.eval.review` to build the [local blind review form](../src/eval/review.py) at `outputs/reserved-runs/review.html`. It randomises the order without showing the label source. A completed download can be scored with `python -m src.eval.review /path/to/ratings.local.json`. The scorer rejects mismatched versions and counts ties and rejections separately. No human judgments have been collected. Three disagreements are too few for a broad preference claim.

Keep the deterministic check and defer both a larger teacher and expansion beyond 500 examples. The next useful evidence is a larger set of genuine multiple-option decisions with independent ratings and the untouched prospective test.

## Forecasts and playing time

We rebuilt inputs from pre-deadline captures and used only earlier completed folds for fitting. GW6–8 provided initial training. GW9–15 supplied 4,716 player-weeks, including players who did not play. Every team had one fixture per week in this sample. The benchmark checks that assumption and reconciles the official scoring components and defensive awards for all 6,718 player-weeks including training.

| Metric | Existing profile | Fitted model |
|---|---:|---:|
| Starting probability Brier | 0.08847 | 0.08294 |
| Substitute appearance Brier | 0.09049 | 0.08760 |
| Reaching 60 minutes Brier | 0.09172 | 0.08947 |
| Starting during fixture congestion Brier | 0.09137 | 0.08511 |
| Starting among frequent starters Brier | 0.11517 | 0.10822 |
| Minutes mean absolute error | 12.922 | 12.916 |
| Minutes error on the newly completed GW15 | 12.699 | 12.751 |

Lower values are better. Congestion means less than four days between listed league fixtures. Frequent starters had started at least 60% of prior rounds. The classifier estimates starts and then substitute appearances conditional on missing the starting XI. The minutes model uses gradient boosting. Removing previous-season usage increased its error to 13.144 minutes. The overall improvement over the existing profile was under a second per player. Injury and doubt flags received separate tests of playing any minutes in the second and third weeks. The fitted models scored worse than the existing recovery assumptions at both offsets.

The event simulation draws 1,024 outcomes per player. It conditions clean sheets on reaching 60 minutes and other events on appearing. Goal, assist and clean-sheet Brier scores were 0.03116, 0.03130 and 0.07850. The [full results](event-models.json) include predicted and observed rates, ten-bin calibration errors and defensive contribution results by position. These events are rare, and low Brier scores alone do not establish useful player rankings. A player can earn at most one goal and one assist in this simplified simulation. It omits saves, disciplinary deductions, goals conceded, bonus and shared match outcomes.

Across 280 matched forced replacements, the net change against holding averaged **+3.011** for the existing projection, **+2.821** for the Poisson model and **+0.689** for the event simulation. Each policy reselected the XI and captain and paid any hit. The trial starts with a player selected for possible replacement, so the gains do not represent unrestricted manager decisions.

## Planning and strategy

The joint optimiser in this experiment used a mixed-integer programme to choose up to four deadlines together. It keeps every owned player, the three cheapest and eight highest aggregate forecasts per position, and the top three per position each week. It tracks cash, historical selling prices, repurchases, free transfers, hits, formation and one specified chip. The price stress raises future purchases by £0.1m. The solution is optimal only within the candidate pool. The dashboard at the time compared that plan with the two rolling alternatives and picked the highest projected total. The replay scores each strategy separately.

| Three-week strategy | Mean forecast | Mean realised |
|---|---:|---:|
| Hold | 88.96 | 93.00 |
| Rolling, one move per week | 127.11 | 109.58 |
| Joint, one move per week | 127.53 | 106.83 |
| Joint, up to two moves per week | 142.72 | 102.75 |
| Joint, stressed prices | 127.53 | 106.83 |
| Joint, Bench Boost | 130.94 | 113.75 |
| Joint, Triple Captain | 134.30 | 107.17 |

We froze four starts in each of GW7–9, GW10–12 and GW13–15. Prices are scenarios and all weeks use information from the opening deadline. Two-move plans paid 104 points in hits and beat the one-move joint strategy in four of twelve trials. The net deficit of 49 includes changed selections and hit costs. Chips were assumed available in the middle week of each independent trial. Bench Boost contributed 83 extra points and Triple Captain 15 on their selected lineups. This does not measure the opportunity cost of saving a chip for a later double gameweek.

### Six-week virtual league

Each strategy received the same starting squad for each of 24 seeds and made a fresh decision every week from GW10 to GW15. Rank is within the seven strategies for that seed. Tied policies share the higher rank.

| Policy | Mean points | Mean rank | Starts beating projection |
|---|---:|---:|---:|
| Projection | 249.04 | 2.42 | — |
| Risk filter | 249.04 | 2.42 | 0 |
| Local 4B choice among legal plans | 248.50 | 2.67 | 0 |
| Rolling multi-week | 247.54 | 3.04 | 12 |
| Season points | 243.25 | 4.25 | 9 |
| Boosted trees | 242.75 | 4.75 | 7 |
| Form | 235.58 | 5.21 | 6 |

The local model returned 144 valid option IDs. The [official feed](https://fantasy.premierleague.com/api/bootstrap-static/) reported weekly average entry scores of 55, 35, 46, 43, 48 and 55, totalling 282. Only one projection start beat that sum. Human teams may use chips and automatic substitutions and select their own starting players. These simulated teams began with a potential replacement and did not use chips, automatic substitutes or vice-captain fallback. A matched human comparison and global rank remain unavailable.

The nominal 80% gain interval covered 72.08% of 240 scenarios. On GW15, 28 of 40 fell inside the original range and 32 inside the range widened using previous errors. This is only one additional deadline. Keep calibrated probabilities out of live advice until further prospective results arrive.

## Data provenance

The [pinned FPL-Core-Insights archive](https://github.com/olbauday/FPL-Core-Insights/tree/b28e81730669470d04b8450335049403d4db29b2/data/2025-2026) contributed 38 dated deadlines, 841 players and 29,978 historical player-week outcomes. All cumulative points reconcile to the event totals. The script checks eight high-minute players across positions against official FPL history. It maps 480 GW6 players by player code, including 11 who changed position. See [archive hashes and counts](previous-season.json).

The archive's snapshot times conflict with final results. We use only completed 2025/26 season minutes and starts as prior features. We exclude its weekly prices, injuries and projections. This is a two-season usage comparison with one season of verified pre-deadline forecasts. We kept scoring labels separate and checked the [2025/26 scoring changes](https://www.premierleague.com/en/news/4373187/whats-new-for-202526-changes-in-fantasy-premier-league), [2026/27 defensive awards](https://www.premierleague.com/en/news/4713244) and [chip reset after GW19](https://www.premierleague.com/en/news/4362085/how-and-when-to-use-your-chips-in-202526-fantasy). The chip controls rely on the manager's supplied history.

## Reproduction

Use the [full Apple Silicon environment](experiments.md#environment) for the model experiments. Install `ruff==0.14.10` and Node.js for the final checks. The prospective status command requires the original local adapters. The historical tests require local GW6–15 snapshots and final results, plus a GW16 capture after GW15 finalisation for the public averages. The first command fetches the three pinned CSVs and eight official player summaries if missing. Others use local files.

```bash
python -m src.ingest.previous
python -m src.forecast.events
python -m src.backtesting.planning
python -m src.backtesting.extended --cached
python -m src.eval.offline_report
python -m src.eval.replicate --cached --seeds 42 73 109
python -m src.eval.review
python -m src.eval.prospective
bash scripts/checks.sh
```

Omit `--cached` on the seven-policy command for new local MLX decisions. The [original teacher experiment](teacher.md) provides the four matched datasets and base adapters. The reserved-player audit requires the exact original GW16 input and logs. Run `bash scripts/replicate.sh` with those files and the pinned 4B model to train the additional adapters and score all three seeds. It preserves completed checkpoints and refuses to overwrite partial directories. The existing experiment ledger records training wall time and peak process RSS. That memory measurement excludes separate services and does not measure energy.

The [prospective plan](../configs/final-evaluation.yaml) reserves GW20–23, after the GW16 forecast windows. The [lock file](../configs/final-lock.json) pins the original adapters, protocol and generation code. After all four deadlines and verified captures are present, `python -m src.eval.prospective --run` runs the primary comparison and writes `docs/prospective.json`. The status command performs no inference. No results from those deadlines were available for this report.
