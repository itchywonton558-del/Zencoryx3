# Latest merged-main verification — 2026-12-18

## Scope

Audited the GitHub `main` snapshot at `0b216aeec66ca416a7bee1752e90b637f77fe3e5` without switching the assigned branch. Extracted an isolated archive under ignored `.cache/`; all builds/checks below ran there. This is a repository/CI reproducibility audit, not a live official sports-data check. No external sports endpoint, connector, secret, or trading action was used.

## Verification results

| Check | Result | What it proves / does not prove |
|---|---|---|
| Python suite (`tests/` + `python/tests/`) | **963 passed, 4 skipped, 15 subtests passed** | All tests passed in the isolated snapshot; no live feed accuracy or profitability is implied. |
| `pipeline.cli prereg` | Exit 0 | Frozen registration files were checked by the local command. |
| `pipeline.cli check-site` | **ok**; 40 pages, 35/35 data files parsed, 171 internal links, 18 data links, 0 secret-scan hits, 23 ledger entries verified, 10 preregistrations, gate honesty true | Static/repository checks only; not public deployment verification. |
| `pipeline.cli build` | Exit 0; 12 sources validated; **0 datasets publishable, 0 picks, 0 projections**; 33 flagged items; ledger okay | Correct fail-closed publication state under the committed evidence and current gates. It does not mean a strategy has an edge. |
| Relay Node tests | **15/15 passed** | Unit-level behavior only. |
| `tools/falsify.py --quick` | Exit 0; calibrated-null accepted 0/2 seeds; built report labels gates `fails_closed_underpowered` | Synthetic falsification harness only, not observed sports-market returns. The independent 0.802 power check is simulated at a stated planted edge and is not empirical strategy evidence. |
| Signal Desk unittest suite | **112 passed** | Local tests only. |
| Ledger + source checks | Picks and settlements chains valid (0 entries in those two chains); `tools/check_site.py` passed | Local chain/schema checks only. |
| Site generator | Built 11 pages | Build success, not hosting/deployment confirmation. |
| Headless UI checks | 11 Signal Desk pages and all 40 docs pages rendered; tracker integrity assertions passed; browser ledger SHA-256 recomputation passed | Rendering and local integrity only. |
| Legacy public-artifact staging | 33 pages validated | Local staging, not proof of current GitHub Pages response. |

## Decision-relevant status

- The latest main snapshot's site build publishes **no picks and no projections** because the provenance/freshness gates do not currently permit them. Do not bypass this gate to force a picks list.
- The falsification output explicitly characterizes the research gates as underpowered for reliably detecting a planted edge. A simulation or a tiny positive demo P&L is not evidence of a profitable strategy.
- The committed demo summary in `data/demo/summary.json` reports an insufficient settled sample (4/200) and a small positive net result, but this audit did not independently fetch the account or exchange ledger. Treat those values only as committed snapshot claims, not verified account performance or promotion evidence.
- The previous read-only demo authentication workflow run [50409161282](https://github.com/itchywonton558-del/Zencoryx3/actions/runs/50409161282) succeeded. It authenticated to the demo balance endpoint only; it does not establish a trading edge or current portfolio correctness.

## Provenance and manual-review sources

The GitHub snapshot is the source for the code/test counts above. External content was not retrieved in this audit, so no live score, injury, odds, line, contract-price, or resolution values are asserted as verified. Relevant official-source entry points already referenced by the repository include:

- Kalshi API documentation: https://docs.kalshi.com/
- Kalshi demo Trade API: https://external-api.demo.kalshi.co/trade-api/v2
- NBA schedule: https://www.nba.com/schedule
- NCAA Division I men's basketball: https://www.ncaa.com/sports/basketball-men/d1
- NCAA Division I women's basketball: https://www.ncaa.com/sports/basketball-women/d1

These links are provided for manual review and were not fetched here.

## Follow-up / flagged items

1. Keep the bet surface gated until a fresh, official DraftKings player-prop price is captured with timestamp, line, market/selection, and source URL for the same event as the model.
2. Keep each feed's retrieval/revision timestamps, schema/version, raw-content hash, and official-source URL visible so stale or mismatched injury/game-log inputs cannot silently become picks.
3. Require prospective, out-of-sample paper/demo observations with fees, spread, depth, slippage, and all screened variants before promoting any strategy. Keep 9-of-10 candidates as descriptive signals, not proof of skill.
4. Do not describe the demo account's small settled sample as profit evidence; independently reconcile order IDs, fills, settlement outcomes, and fees against authenticated read-only account data.
5. The account's private key pasted in chat remains compromised. Rotate it and only install the replacement through GitHub Actions secrets; this audit did not access or use any private-key value.
