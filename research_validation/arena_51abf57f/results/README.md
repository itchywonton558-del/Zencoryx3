# Replay result lineage

- `replay.first-run.json` preserves the first evaluation (`generated_at=2026-12-18T23:22:59Z`). Its input hashes were ticks `f4f11bbb751e925fee5605432bca37c6116384d1a460fe6b119741f281996c27` and resolutions `2abf4ebc270d926fe536f5fe76d75de78b699e262773be5b5d5cffe30c25b590`.
- `replay.pre-ticks-refresh.json` preserves the evaluation at `generated_at=2026-12-18T23:32:59Z`, after the resolutions refresh. Its ticks hash was `f4f11bbb751e925fee5605432bca37c6116384d1a460fe6b119741f281996c27`; its resolutions hash was `477b84c4bd88ce7eb487bbd2356aa9ecf6df37b99425c01a96a080f744382c62`.
- `replay.json` is the current evaluation after `main` appended ticks. Its generated timestamp is `2026-12-18T23:51:44Z`; its ticks SHA-256 is `9c8edcb5c2ab011a3cf9559959def736426db84a787f64bee1b85f660b9bdb6e` (20,066 rows, 12,794 tickers), and its resolutions SHA-256 remains `477b84c4bd88ce7eb487bbd2356aa9ecf6df37b99425c01a96a080f744382c62`.
- The frozen protocol and all signal, execution, fold, stress, and settlement thresholds are unchanged. The refreshed inputs produced the same 82 entries and one verified recorded settlement row. These are input refreshes, not new prospective pre-registration or strategy tuning.
- Every result remains `RECORDED-REPLAY`, `publishable=false`, `trading_authorized=false`, and `decision=NO_BET`.

Reproduce from the repository root with the repository Python requirements installed:

```bash
python3 -m unittest tests.test_research_validation_51abf57f -v
python3 -m research_validation.arena_51abf57f
cd research_validation/arena_51abf57f && sha256sum -c protocol.json.sha256
```
