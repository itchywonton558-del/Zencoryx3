"""The browser re-verifies the ledger, so Python and JS must encode JSON identically.

This test runs the real JS encoder under node and compares it byte-for-byte with the Python
encoder on the value shapes that actually appear in ledger payloads.
"""

import json
import os
import shutil
import subprocess

import pytest

from pipeline.core.canonical import canonical_json

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
JS = os.path.join(ROOT, "docs", "assets", "js", "canonical.js")

FIXTURES = [
    {"price": 0.42, "side": "YES", "contracts": 10},
    {"model_prob": 2.0, "threshold": 2},          # integral float vs int
    {"nested": {"b": [1, 2.0, 3.5], "a": None, "c": True}},
    {"unicode": "Núñez — 9/10 ✓", "empty": {}, "arr": []},
    {"negative": -0.03, "zero": 0, "big": 1234567},
]

NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_js_and_python_canonical_json_agree():
    script = (
        "const {canonical} = require(process.argv[1]);"
        "const fixtures = JSON.parse(process.argv[2]);"
        "console.log(JSON.stringify(fixtures.map(canonical)));"
    )
    payload = json.dumps(FIXTURES)
    out = subprocess.run([NODE, "-e", script, JS, payload],
                         capture_output=True, text=True, check=True)
    js_encoded = json.loads(out.stdout)
    py_encoded = [canonical_json(f) for f in FIXTURES]
    assert js_encoded == py_encoded


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_js_canonical_is_key_order_independent():
    script = (
        "const {canonical} = require(process.argv[1]);"
        "console.log(canonical({b:1,a:2}));"
    )
    out = subprocess.run([NODE, "-e", script, JS], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == canonical_json({"a": 2, "b": 1})
