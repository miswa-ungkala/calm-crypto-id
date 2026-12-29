"""Sandbox entrypoint for Calm Crypto ID (predicted-crypto-week-02).

The make.fun sandbox is offline and secret-free, so this only copies the
bind receipt PREDICTED.json from the repository root to /output, byte for
byte. The live paper-trading bot is bot.py, run by the entrant in the race.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys


def main() -> int:
    source_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    receipt = source_dir / "PREDICTED.json"
    if not receipt.is_file():
        print(f"missing bind receipt: {receipt}", file=sys.stderr)
        return 1
    try:
        json.loads(receipt.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"bind receipt is not valid JSON: {exc}", file=sys.stderr)
        return 1
    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(receipt, output_dir / "PREDICTED.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
