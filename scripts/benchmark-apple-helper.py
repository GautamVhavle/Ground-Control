#!/usr/bin/env python3
"""Measure cold and warm latency of the bundled Apple Foundation Models helper."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from groundcontrol.corrections._prompts import build_messages


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--helper",
        type=Path,
        default=ROOT
        / "apps"
        / "desktop"
        / "src-tauri"
        / "apple-polish"
        / "ground-control-apple-polish",
    )
    parser.add_argument("--text", default="Hello. Let's meet tomorrow.")
    parser.add_argument("--mode", default="default")
    parser.add_argument("--runs", type=int, default=2)
    args = parser.parse_args()

    if not args.helper.is_file():
        print(f"Apple helper not found: {args.helper}", file=sys.stderr)
        return 2
    messages = build_messages(args.text, mode_id=args.mode)
    instructions = "\n".join(
        m["content"] for m in messages if m.get("role") == "system"
    )
    prompt = "\n".join(m["content"] for m in messages if m.get("role") != "system")
    process = subprocess.Popen(
        [str(args.helper)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        for index in range(1, max(1, args.runs) + 1):
            started = time.perf_counter()
            assert process.stdin is not None and process.stdout is not None
            process.stdin.write(
                json.dumps(
                    {
                        "id": index,
                        "instructions": instructions,
                        "prompt": prompt,
                        "temperature": 0.0,
                        "maxTokens": 64,
                    }
                )
                + "\n"
            )
            process.stdin.flush()
            line = process.stdout.readline()
            elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
            print(
                json.dumps(
                    {
                        "run": index,
                        "elapsed_ms": elapsed_ms,
                        "response": json.loads(line),
                    }
                )
            )
    finally:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
