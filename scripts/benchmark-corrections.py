#!/usr/bin/env python3
"""Benchmark Apple Foundation Models against the installed Qwen2.5 MLX polish model."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any

SYSTEM_PROMPT = (
    "Edit dictated text as instructed. Keep all meaning. Output only the final "
    "text, with no commentary, labels, quotes or markdown."
)

MODE_PROMPTS = {
    "professional": (
        "Rewrite in a concise professional tone. Keep every fact and meaning. "
        "Never add a greeting, sign-off or placeholder.\n\nInput: {text}\nOutput:"
    ),
    "friendly": (
        "Rewrite in a warm, friendly tone. Keep every fact and meaning. "
        "Never add a greeting, sign-off or placeholder.\n\nInput: {text}\nOutput:"
    ),
    "casual": (
        "Rewrite in a concise casual tone. Keep every fact and meaning. "
        "Never add a greeting, sign-off or placeholder.\n\nInput: {text}\nOutput:"
    ),
}


def summarize(samples_ms: list[float]) -> dict[str, float]:
    """Return median and nearest-rank p95 latency for a non-empty sample set."""
    if not samples_ms:
        raise ValueError("at least one latency sample is required")
    ordered = sorted(samples_ms)
    index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return {
        "median_ms": round(statistics.median(ordered), 1),
        "p95_ms": round(ordered[index], 1),
        "min_ms": round(ordered[0], 1),
        "max_ms": round(ordered[-1], 1),
    }


def messages_for(case: dict[str, str]) -> list[dict[str, str]]:
    prompt = MODE_PROMPTS[case["mode"]].format(text=case["text"])
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]


class AppleHelper:
    def __init__(self, path: Path) -> None:
        self._process = subprocess.Popen(
            [str(path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self._next_id = 0

    def run(self, messages: list[dict[str, str]]) -> tuple[str, float]:
        self._next_id += 1
        payload = {
            "id": self._next_id,
            "instructions": messages[0]["content"],
            "prompt": messages[1]["content"],
            "temperature": 0.0,
            "max_tokens": 96,
        }
        assert self._process.stdin is not None and self._process.stdout is not None
        started = time.perf_counter()
        self._process.stdin.write(json.dumps(payload) + "\n")
        self._process.stdin.flush()
        line = self._process.stdout.readline()
        elapsed_ms = (time.perf_counter() - started) * 1000
        if not line:
            raise RuntimeError("Apple polish helper exited")
        response: Any = json.loads(line)
        if not response.get("ok"):
            raise RuntimeError(str(response.get("error", "Apple model failed")))
        return str(response["text"]), elapsed_ms

    def close(self) -> None:
        if self._process.stdin is not None:
            self._process.stdin.close()
        self._process.wait(timeout=5)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument(
        "--cases",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "docs"
        / "reports"
        / "fixtures"
        / "polish-cases.json",
    )
    parser.add_argument(
        "--qwen-model",
        type=Path,
        default=Path.home()
        / "Library/Caches/Ground Control/models/speech/correction-qwen2.5-0.5b",
    )
    parser.add_argument(
        "--apple-helper",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "apps/desktop/src-tauri/apple-polish/ground-control-apple-polish",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be at least 1")

    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    report: dict[str, Any] = {
        "runs_per_case": args.runs,
        "qwen_model": str(args.qwen_model),
        "apple_helper": str(args.apple_helper),
        "engines": {},
    }

    qwen_samples: list[float] = []
    qwen_results: list[dict[str, object]] = []
    if args.qwen_model.is_dir():
        from groundcontrol_phonon_worker.mlx_polish import MlxPolisher

        polisher = MlxPolisher(args.qwen_model)
        warm_messages = messages_for(cases[0])
        polisher._load()
        polisher.generate(warm_messages, max_tokens=96)
        for case in cases:
            messages = messages_for(case)
            latencies: list[float] = []
            outputs: list[str] = []
            for _ in range(args.runs):
                started = time.perf_counter()
                output, _reported_ms, _load_ms = polisher.generate(
                    messages, max_tokens=96
                )
                latencies.append((time.perf_counter() - started) * 1000)
                outputs.append(output)
            qwen_samples.extend(latencies)
            qwen_results.append(
                {
                    "id": case["id"],
                    "output": outputs[-1],
                    "stable_output": len(set(outputs)) == 1,
                    "latency": summarize(latencies),
                }
            )
        report["engines"]["qwen2.5-0.5b-mlx"] = {
            "available": True,
            "overall": summarize(qwen_samples),
            "cases": qwen_results,
        }
    else:
        report["engines"]["qwen2.5-0.5b-mlx"] = {
            "available": False,
            "reason": "model_not_installed",
        }

    if args.apple_helper.is_file():
        helper = AppleHelper(args.apple_helper)
        try:
            helper.run(messages_for(cases[0]))
            apple_samples: list[float] = []
            apple_results: list[dict[str, object]] = []
            for case in cases:
                messages = messages_for(case)
                latencies = []
                outputs = []
                for _ in range(args.runs):
                    output, elapsed_ms = helper.run(messages)
                    latencies.append(elapsed_ms)
                    outputs.append(output)
                apple_samples.extend(latencies)
                apple_results.append(
                    {
                        "id": case["id"],
                        "output": outputs[-1],
                        "stable_output": len(set(outputs)) == 1,
                        "latency": summarize(latencies),
                    }
                )
            report["engines"]["apple-foundation-models"] = {
                "available": True,
                "overall": summarize(apple_samples),
                "cases": apple_results,
            }
        finally:
            helper.close()
    else:
        report["engines"]["apple-foundation-models"] = {
            "available": False,
            "reason": "helper_not_built",
        }

    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
