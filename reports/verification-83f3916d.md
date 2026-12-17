# Verification report — session arena-83f3916d

Generated: 2026-12-17T15:51:41Z · branch `arena/83f3916d-zencoryx3`

Independent line-by-line audit of every published table row in `docs/data/*.json`,
a repository-wide secret scan, ledger + pre-registration hash re-verification, and the
pipeline site check. Rows without an official source link are **not filled in** — they are
counted and flagged, per the standing rule (blank + UNVERIFIED, never infer).

## 1. Row-level source-link audit

| Class | Rows | Meaning |
|---|---|---|
| sourced (official host) | 1401 | row carries an allowlisted official source URL |
| sourced (non-allowlist host) | 1 | URL present but host not on the official allowlist — review |
| flagged (blank + UNVERIFIED/SIMULATED marker) | 20 | compliant: value left blank/marked, never inferred |
| flagged (envelope marker inherited) | 8 | sub-row of an explicitly SIMULATED/UNVERIFIED/GATED envelope (e.g. `data_class` banner) |
| missing (blank, no marker) | 0 | **irregularity**: no source and no flag marker |
| derived series point | 3272 | tick/candle/price point; provenance inherited from its enclosing market record (see `docs/data/sources.json`) |

### Non-allowlist source hosts (flagged for review)

| File | JSON path | URL |
|---|---|---|
| `docs/data/verification.json` | `$.sources[7]` | https://sportsbook.draftkings.com |

## 2. Secret scan

Patterns: PEM private key headers, UUIDs, GitHub tokens, AWS keys. Total findings: **17** (critical: **0**).
Compromised brief-key body present anywhere in repo: **False** (must be `False`; the key pasted in the brief is rotated/never stored).

Severity classes: `critical` = real secret material; `review` = identifier in key/auth context (evidence rows, key-id references — manual review); `info` = format-string code in signers/tests, or bare UUIDs such as order ids used as evidence.

| Pattern | Count |
|---|---|
| uuid_identifier | 7 |
| uuid_key_context | 6 |
| pem_format_code | 4 |

### Findings needing attention

| File | Line | Pattern | Severity | Match |
|---|---|---|---|---|
| `COORDINATION.md` | 1399 | uuid_key_context | review | `01a28248…REDACTED` |
| `COORDINATION.md` | 1399 | uuid_key_context | review | `01a2824b…REDACTED` |
| `LIMITATIONS.md` | 58 | uuid_key_context | review | `6a77cab2…REDACTED` |
| `artifacts/signing_selfcheck.json` | 4 | uuid_key_context | review | `6a77cab2…REDACTED` |
| `docs/limitations.html` | 144 | uuid_key_context | review | `6a77cab2…REDACTED` |
| `tests/conftest.py` | 6 | uuid_key_context | review | `6a77cab2…REDACTED` |

The brief pasted a live-looking Kalshi Ed25519 private key; it is treated as
**compromised** (F-03/X24-37) and must be rotated by the account owner.
Key *ids* and order-id UUIDs recorded above are evidence/identifiers, not secret
material; they remain flagged for manual review per the verification rule.

## 3. Tamper-evident ledger

- Entries: 23 · chain head: `d09a5b2589e1ac58` · recompute ok: **True**

## 4. Pre-registration freeze hashes

- Files checked: 7
  - `S0_null_control.json` ok=True 
  - `S1_nine_of_ten.json` ok=True 
  - `S2_minutes_redistribution.json` ok=True 
  - `S3_b2b_road_fade.json` ok=True 
  - `S4_rho_parlay_2leg.json` ok=True 
  - `S5_disagreement_veto.json` ok=True 
  - `S6_market_anchor_prior.json` ok=True 

## 5. Pipeline site check

- ok: **False** · pages: 26 · secret hits: 0 · ledger ok: True · gate honesty: True

## 6. Sources consulted (this session)

- Repo tree under `/home/user/Zencoryx3` (all `docs/data/*.json`, `docs/*.html`, `prereg/`, `ledger/`)
- `https://github.com/itchywonton558-del/Zencoryx3` (remote state via `git`/`gh`)
- Official sports/Kalshi hosts are **not reachable from this sandbox** (TLS EOF, allowlist);
  every such row is therefore blank/flagged rather than filled — consistent with prior flag F-02.

## 7. Irregularities summary

- Rows missing both source and flag marker: 0 (see table above)
- Non-allowlist source hosts: 1
- Secret scan hits: 17
- Ledger chain ok: True
- Kalshi demo signing cannot run here: no key provisioned (and the chat-pasted key must
  never be used — it is compromised). `pipeline.cli signing-check` reports `no key id`.
