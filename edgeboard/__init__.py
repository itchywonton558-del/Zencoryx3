"""edgeboard — the daily "beats the price" edge board.

Reads the observed Kalshi sports capture (docs/data/kalshi_sports.json, written
by scripts/kalshi_sports.py on a runner), replays the frozen strategy family
(marketlab's four specs + this package's edgeboard/specs) over the recorded
history, and publishes docs/data/edge_board.json: one row per observed market
with the signals that fire, the measured edge of each signal against the
CURRENT ask, the gate verdicts, and a per-row source URL.

Nothing here invents a price. A field that is absent stays null and the row
carries a blocker. The DraftKings column is blank until a verified DK feed
exists (F-2/F-16). No credentials are read; no order is ever placed.

Publish rule (frozen, deterministic — see build.PUBLISH_RULE):
  a signal row is PUBLISHED only when the capture is fresh, every row check
  passes, the measured expected value at the current ask beats the price by
  >= min_ev_cents, and its strategy passes all gates INCLUDING the Bonferroni
  robustness bound. Otherwise the row is a CANDIDATE (watchlist) or BLOCKED
  with its blockers spelled out.
"""

from __future__ import annotations

SCHEMA = "edge-board/1"
VERSION = "1.0.0"
DATA_CLASS = "OBSERVED-LIVE"

__all__ = ["SCHEMA", "VERSION", "DATA_CLASS"]
