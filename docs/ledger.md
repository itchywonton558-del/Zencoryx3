# Sealed pick and settlement ledger

`data/ledger/picks.jsonl` is the publication ledger. Each record binds the exact pick payload, strategy-registration SHA-256, source records/hashes, publication time, and scheduled start; the pick hash is published before start. Each entry also hashes the prior entry, forming a tamper-evident chain. `data/ledger/settlements.jsonl` separately appends an official result-source URL/hash, retrieval/settlement timestamps, resolution, and a reference to the original pick hash. Do not edit a settled pick; append a correction/revision.

The empty ledgers are intentional. No verified pick or result exists. A hash proves content identity, not truth of its source. Source authority, final status, and settlement rule still need independent validation.

## Verify

```sh
python3 tools/ledger.py verify
```

The verifier checks chronological pre-start publication, official HTTPS-domain allowlist, source hashes, pick hashes, chain hashes, settlement references, and settlement timestamps. It does not fetch sources or place orders. The tests use clearly synthetic examples and do not create a real ledger entry.
