#!/usr/bin/env python3
"""Isolated MLX prompt-prefix cache benchmark using the bundled Phonon venv."""

from __future__ import annotations

import json
import time
from pathlib import Path

from groundcontrol_phonon_worker.mlx_polish import MlxPolisher

MODEL = (
    Path.home()
    / "Library/Caches/Ground Control/models/speech/correction-qwen2.5-0.5b"
)


def main() -> int:
    if not (MODEL / "config.json").is_file():
        raise SystemExit(f"Model not installed: {MODEL}")
    polisher = MlxPolisher(MODEL)
    user = (
        "Rewrite in a concise professional tone. Keep every fact and the meaning. "
        "Never add a greeting, sign-off or placeholder.\n\n"
        "Input: hey can you send me the report tomorrow\n"
        "Output: Please send me the report tomorrow.\n\n"
        "Input: hey can you um send me the report tomorrow\nOutput:"
    )
    messages = [
        {
            "role": "system",
            "content": (
                "Edit dictated text as instructed. Keep all meaning. Output only the final "
                "text, with no commentary, labels, quotes or markdown."
            ),
        },
        {"role": "user", "content": user},
    ]
    polisher._load()
    started = time.perf_counter()
    first, first_ms, load_ms = polisher.generate(messages, max_tokens=64)
    first_wall_ms = round((time.perf_counter() - started) * 1000)
    cached, cached_ms, _ = polisher.generate(messages, max_tokens=64)

    polisher._prefix_cache = None
    original_static = polisher._static_prefix
    polisher._static_prefix = lambda _messages: None  # type: ignore[method-assign]
    full, full_ms, _ = polisher.generate(messages, max_tokens=64)
    polisher._static_prefix = original_static  # type: ignore[method-assign]

    print(
        json.dumps(
            {
                "load_ms": load_ms,
                "first_cache_build_wall_ms": first_wall_ms,
                "cached_generation_ms": cached_ms,
                "full_warm_generation_ms": full_ms,
                "speedup_pct": round((1 - cached_ms / max(1, full_ms)) * 100, 1),
                "outputs_match": first == cached == full,
                "output": cached,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
