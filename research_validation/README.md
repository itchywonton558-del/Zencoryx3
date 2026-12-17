# Holdout diagnostics — research only

This is a standalone, offline, **non-trading** evaluator. It does not read credentials, generate picks, retrieve data, place orders, or change the site. It returns `publishable: false` and `trading_authorized: false` for every result, including positive results. It must not be plugged into an execution or publication path as a gate.

## Hypothesis and critique

A candidate hypothesis is that a **pre-specified** 9-of-10 player-prop filter combined with a separately estimated probability can outperform executable market prices net of fees in future games. A streak alone is not evidence of an edge: the market may already price the recent form, changing lines make historical clear rates incomparable, and many tested filters invite selection bias. Include missed opportunities and losing/void selections, not only winners. Whether any such strategy is profitable is **unknown**.

Freeze the strategy, input definitions, exact contract/void rules, slippage, date split, and search plan *before* the evaluation period in an independently timestamped, durable publication. Build features and select quotes only from information available before each decision; measure against actual executable quotes or fills and official settlements. Use a later untouched chronological holdout and separate evaluation by sport and market. Monitor leakage, correlated bets and repeated testing; report all tested strategies and account for multiple comparisons. Do not use a closing line as an input to a bet placed earlier; it can be a retrospective benchmark. An estimator disagreement is not itself a proven confidence interval, and a luck filter does not remove luck. Neither test results here nor a simulated return proves profit or causal skill.

## Input and accounting

`python -m research_validation.evaluate rows.json 2025-02-01T00:00:00Z --seed 3`

The input is a JSON **array** of settled binary unit-payout contract rows for one strategy and one evidence class. Each row requires:

| Field | Meaning |
|---|---|
| `pick_id`, `strategy_id`, `game_id` | Nonempty identifiers; `pick_id` unique across the entire input. |
| `prereg_sha256`, `frozen_at` | Lowercase 64-hex digest and timezone-aware ISO timestamp. This utility does not verify the file, timestamp, or external publication. All rows must match. |
| `data_class` | `OBSERVED` or `SIMULATED`; cannot mix within a run. A label is not verification. |
| `price_source`, `result_source` | HTTPS URLs, syntactically checked only, not fetched or validated. |
| `inputs_available_at`, `quote_at`, `decision_at`, `event_start_at`, `settled_at`, `result_observed_at` | Timezone-aware ISO timestamps. Input/quote must be available by decision; freeze < decision < event start ≤ settlement ≤ result observation. |
| `price`, `quantity`, `fee` | Fill price per contract strictly between 0 and 1, positive integer quantity, total nonnegative entry and settlement fees in the same currency units; actual fees must be supplied, no fee formula is assumed. |
| `model_probability`, `market_probability` | Strictly between 0 and 1, known at decision; market probability is a separately supplied benchmark, not inferred from a closing line. |
| `outcome` | `win`, `loss`, or `void`, under the relevant verified contract rule. |

A win pays one unit per contract, a loss pays zero, and a void refunds stake; fees always remain charged. Profit = payout − stake − recorded fees. Void outcomes are excluded from probability scoring but included in profit and ROI. This accounting is deliberately narrow; do not use it for DraftKings decimal/negative odds, pushes with other fee treatment, partial fills not represented by separate rows, or markets with different payouts.

The tool excludes decisions before the supplied holdout start, requires the claimed freeze before that boundary, and computes net ROI, mean Brier score and mean log loss for model and market forecasts. It also computes a seeded percentile bootstrap of ROI by resampling entire UTC **event days**, preserving within-day positions. A single day yields no interval. This is a descriptive sensitivity diagnostic, not a confidence guarantee; few days, cross-day dependence, multiple strategy selection, nonstationarity, missing observations, and an unproven holdout can make it misleading. The cutoff and bootstrap settings must be frozen independently, not chosen after looking at results. There is no statistical promotion rule.

Test with `python -m unittest tests.test_research_validation -v`. Tests use invented fixtures with intentionally invalid example URLs, not official market records. See [review](../reviews/REVIEW_arena-52f6c551.md) for the audit and owner requests.
