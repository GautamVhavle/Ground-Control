#!/usr/bin/env python3
"""Fast local latency smoke test for a running installed Ground Control backend.

Run with GROUNDCONTROL_ENABLE_SIMULATION=1 when launching the app. No audio is played.
Use ``--sequence 3`` (default) to measure first and warm dictation. ``--json`` emits one
machine-readable object for CI or changelog capture.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.error
import urllib.request
from typing import Any

DEFAULT_TEXT = "please send the meeting notes to the team before Friday"
CORRECTION_CASES = (
    ("default", "uh so the meeting is on thursday sorry i mean friday at three pm"),
    ("professional", "hey can you um send me the report tomorrow"),
    ("friendly", "the build failed again please look at the logs when you have time"),
    ("casual", "we should maybe move the meeting to friday afternoon"),
    ("technical", "the api returned a 500 error because the jwt token expired"),
)


def request(base: str, path: str, method: str = "GET", body: dict[str, Any] | None = None, timeout: float = 30) -> tuple[float, dict[str, Any]]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        f"{base}{path}", data=data, method=method, headers={"Content-Type": "application/json"}
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc
    return round((time.perf_counter() - started) * 1000, 1), payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8741")
    parser.add_argument("--sequence", type=int, default=3)
    parser.add_argument("--text", default=DEFAULT_TEXT)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    base = args.url.rstrip("/")

    _, health = request(base, "/api/health", timeout=3)
    if health.get("speech_model") != "ready":
        raise RuntimeError("Speech model is not ready")

    dictation: list[dict[str, Any]] = []
    for _ in range(max(1, args.sequence)):
        wall_ms, report = request(
            base,
            "/api/system/simulate",
            "POST",
            {"text": args.text, "paste": False, "polish": True, "mode_id": "default"},
        )
        dictation.append(
            {
                "wall_ms": wall_ms,
                "total_ms": report.get("total_ms"),
                "stt_ms": report.get("stt_ms"),
                "vad_ms": report.get("vad_ms"),
                "polish_ms": report.get("polish_ms"),
            }
        )

    corrections: dict[str, dict[str, Any]] = {}
    for mode, text in CORRECTION_CASES:
        # One warm call for tone modes, then one measured call.
        if mode != "default":
            request(base, "/api/corrections/process", "POST", {"text": text, "mode_id": mode})
        wall_ms, result = request(
            base, "/api/corrections/process", "POST", {"text": text, "mode_id": mode}
        )
        corrections[mode] = {"wall_ms": wall_ms, "text": result.get("text")}

    warm_total = [row["total_ms"] for row in dictation[1:] if row["total_ms"] is not None]
    summary = {
        "dictation": dictation,
        "dictation_warm_median_ms": round(statistics.median(warm_total), 1) if warm_total else None,
        "corrections": corrections,
    }
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        for item in dictation:
            print(
                f"dictation total={item['total_ms']} ms stt={item['stt_ms']} ms "
                f"vad={item['vad_ms']} ms polish={item['polish_ms']} ms wall={item['wall_ms']} ms"
            )
        for mode, item in corrections.items():
            print(f"{mode:12} {item['wall_ms']:6.1f} ms  {item['text']!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
