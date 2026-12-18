"""Run the frozen offline replay diagnostic.

    python -m research_validation.arena_03c44f2c.cli

No flag enables network access, credentials, orders, bet publication, or strategy
promotion. ``--replay-input`` is for reviewing an already captured full replay;
the default rebuilds one from committed local marketlab inputs.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Optional

from . import reporting as reporting_impl
from . import robustness as robustness_impl
from . import site as site_impl
from .reporting import KALSHI_CANDLES_URL, KALSHI_FEES_URL, KALSHI_MARKETS_URL, render_markdown
from .robustness import (PROTOCOL_PATH, PROTOCOL_SIDECAR_PATH, ProtocolError, TradeError,
                         committed_input_paths, evaluate_replay, fingerprint_inputs,
                         fresh_offline_replay, load_protocol)
from .site import render_html

DEFAULT_OUTPUT = Path(__file__).with_name("results") / "robustness.json"
DEFAULT_MARKDOWN = Path(__file__).with_name("results") / "robustness.md"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay-input", type=Path,
                        help="optional captured FULL replay JSON; default: fresh offline replay")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    parser.add_argument("--html", type=Path,
                        help="optional standalone static review page; shared navigation is never edited")
    args = parser.parse_args(argv)
    try:
        destinations = [args.output.resolve(), args.markdown.resolve()]
        if args.html:
            destinations.append(args.html.resolve())
        if len(set(destinations)) != len(destinations):
            raise ValueError("output, Markdown, and HTML destinations must be distinct")
        if args.replay_input and args.replay_input.resolve() in destinations:
            raise ValueError("outputs must not overwrite replay input")
        protocol = load_protocol()
        if args.replay_input:
            replay_doc = json.loads(args.replay_input.read_text(encoding="utf-8"))
            paths = [args.replay_input, PROTOCOL_PATH, PROTOCOL_SIDECAR_PATH]
            input_mode = "supplied full replay document; original market inputs not rebuilt"
        else:
            replay_doc = fresh_offline_replay()
            paths = committed_input_paths()
            input_mode = "fresh offline replay from committed local marketlab inputs"
        fingerprint = fingerprint_inputs(paths)
        if fingerprint["missing"]:
            raise ValueError(f"required replay inputs missing: {fingerprint['missing']}")
        document = evaluate_replay(replay_doc, protocol)
        document["generated_at"] = _now()
        document["input_provenance"] = {
            "mode": input_mode,
            "network": False,
            "credentials": False,
            "orders_attempted": False,
            "display_trades_table_used": False,
            "fingerprint": fingerprint,
            "reference_urls_not_refetched": [
                KALSHI_MARKETS_URL, KALSHI_CANDLES_URL, KALSHI_FEES_URL,
            ],
        }
        document["code_provenance"] = fingerprint_inputs([
            Path(__file__), Path(robustness_impl.__file__),
            Path(reporting_impl.__file__), Path(site_impl.__file__),
        ])
        rendered = render_markdown(document, generated_at=document["generated_at"])
        html = render_html(document) if args.html else None
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(document, indent=2, allow_nan=False) + "\n",
                               encoding="utf-8")
        args.markdown.write_text(rendered, encoding="utf-8")
        if args.html and html is not None:
            args.html.parent.mkdir(parents=True, exist_ok=True)
            args.html.write_text(html, encoding="utf-8")
    except (OSError, ValueError, TradeError, ProtocolError, KeyError, json.JSONDecodeError) as exc:
        parser.exit(2, f"diagnostic rejected: {exc}\n")
    summary = {
        "ok": True,
        "data_class": document["data_class"],
        "generated_at": document["generated_at"],
        "totals": document["totals"],
        "certification": document["certification"],
        "trading_authorized": document["trading_authorized"],
        "publishable_as_bet": document["publishable_as_bet"],
        "input_combined_sha256": fingerprint["combined_sha256"],
        "output": str(args.output),
        "markdown": str(args.markdown),
        "html": str(args.html) if args.html else None,
        "code_combined_sha256": document["code_provenance"]["combined_sha256"],
    }
    print(json.dumps(summary, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
