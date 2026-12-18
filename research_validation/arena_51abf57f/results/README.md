# Replay result lineage

- `replay.first-run.json` preserves the first evaluation (`generated_at=2026-12-18T23:22:59Z`). Its input hashes were ticks `f4f11bbb751e925fee5605432bca37c6116384d1a460fe6b119741f281996c27` and resolutions `2abf4ebc270d926fe536f5fe76d75de78b699e262773be5b5d5cffe30c25b590`.
- `replay.json` is the current evaluation after `main` refreshed the committed resolutions input at `2026-12-18T23:25:27Z`. Its resolutions SHA-256 is `477b84c4bd88ce7eb487bbd2356aa9ecf6df37b99425c01a96a080f744382c62`; the ticks hash is unchanged.
- The frozen protocol and all signal, execution, fold, stress, and settlement thresholds are unchanged. The refreshed input produced the same 82 entries and one verified graded row. This is an input refresh, not new prospective pre-registration or strategy tuning.
- Both files remain `RECORDED-REPLAY`, `publishable=false`, `trading_authorized=false`, and `decision=NO_BET`.

Reproduce from the repository root with the repository Python requirements installed:

```bash
python3 -m unittest tests.test_research_validation_51abf57f -v
python3 -m research_validation.arena_51abf57f
cd research_validation/arena_51abf57f && sha256sum -c protocol.json.sha256
```
