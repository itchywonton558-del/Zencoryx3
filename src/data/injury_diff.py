"""Diff consecutive injury reports to detect status changes (T03).

Reports are stored per league in data/injuries/<league>/ with retrieval
timestamps (see fetchers.fetch_injury_report).  This module parses whatever
structured rows are present (JSON) or falls back to raw-text diff for PDFs
extracted elsewhere, and emits status changes:
  {player, prev_status, new_status, changed_at, source_url}
"""
from __future__ import annotations

import json
import os
import re
from typing import Dict, List, Optional


def _load(path: str) -> dict:
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:5] == b"%PDF-":
        return {"format": "pdf", "text": raw.decode("latin-1", errors="ignore")}
    try:
        return {"format": "json", "data": json.loads(raw)}
    except Exception:  # noqa: BLE001
        return {"format": "raw", "text": raw.decode("utf-8", errors="ignore")}


def _players_from(report: dict) -> Dict[str, str]:
    """Extract {player: status} from JSON reports; best-effort from text."""
    out: Dict[str, str] = {}
    data = report.get("data")
    if isinstance(data, dict):
        for key in ("injuries", "rows", "players"):
            items = data.get(key)
            if isinstance(items, list):
                for it in items:
                    name = it.get("player") or it.get("playerName") or it.get("name")
                    status = it.get("status") or it.get("designation") or \
                        it.get("injuryStatus")
                    if name and status:
                        out[str(name).strip()] = str(status).strip()
                if out:
                    return out
    text = report.get("text", "")
    # "Player Name (TEAM) - OUT" style lines
    for m in re.finditer(r"([A-Z][a-zA-Z'\.\- ]{3,40})\s*(?:\([A-Z]{2,3}\))?\s*[-–:]\s*"
                         r"(OUT|DOUBTFUL|QUESTIONABLE|PROBABLE|DAY TO DAY|"
                         r"SUSPENDED|AVAILABLE)", text):
        out[m.group(1).strip()] = m.group(2).strip()
    return out


def diff_reports(prev_path: str, curr_path: str) -> List[dict]:
    prev = _players_from(_load(prev_path))
    curr = _players_from(_load(curr_path))
    changes = []
    for player, status in curr.items():
        old = prev.get(player)
        if old is None:
            continue
        if old != status:
            changes.append({
                "player": player, "prev_status": old, "new_status": status,
                "changed_at": os.path.basename(curr_path),
                "prev_file": os.path.basename(prev_path),
            })
    for player, old in prev.items():
        if player not in curr:
            changes.append({
                "player": player, "prev_status": old,
                "new_status": "REMOVED_FROM_REPORT",
                "changed_at": os.path.basename(curr_path),
                "prev_file": os.path.basename(prev_path),
            })
    return changes


def diff_latest_dir(league_dir: str) -> List[dict]:
    """Diff the two most recent stored reports in a league directory."""
    if not os.path.isdir(league_dir):
        return []
    files = sorted(f for f in os.listdir(league_dir)
                   if not f.endswith((".meta.json", "latest.json"))
                   and not f.endswith(".bin"))
    if len(files) < 2:
        return []
    prev, curr = files[-2], files[-1]
    changes = diff_reports(os.path.join(league_dir, prev),
                           os.path.join(league_dir, curr))
    out_path = os.path.join(league_dir, "changes_latest.json")
    with open(out_path, "w") as f:
        json.dump({"prev": prev, "curr": curr, "changes": changes}, f,
                  indent=2, sort_keys=True)
    return changes
