"""Unit tests for the correction benchmark summary helpers."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


def _load_module():
    script = Path(__file__).resolve().parents[3] / "scripts/benchmark-corrections.py"
    spec = importlib.util.spec_from_file_location("benchmark_corrections", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


benchmark = _load_module()


def test_summarize_reports_median_and_nearest_rank_p95() -> None:
    result = benchmark.summarize([100.0, 120.0, 140.0, 160.0, 180.0, 400.0])
    assert result["median_ms"] == 150.0
    assert result["p95_ms"] == 400.0
    assert result["min_ms"] == 100.0


def test_summarize_requires_samples() -> None:
    with pytest.raises(ValueError):
        benchmark.summarize([])
