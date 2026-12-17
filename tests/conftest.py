import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

KEY_ID = "6a77cab2-a10a-41ff-a364-14c9a32fee8d"
KEY_PATH = os.path.join(os.path.dirname(__file__), "..", "secrets",
                        "kalshi_demo_key.pem")


def load_pem() -> str:
    with open(KEY_PATH) as f:
        return f.read()


def load_key_id() -> str:
    p = os.path.join(os.path.dirname(__file__), "..", "secrets",
                     "kalshi_demo_key_id.txt")
    with open(p) as f:
        return f.read().strip()
