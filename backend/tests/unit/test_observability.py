"""Unit tests for groundcontrol.observability."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from loguru import logger

from groundcontrol.observability._performance import log_performance

if TYPE_CHECKING:
    from pathlib import Path

# ---------------------------------------------------------------------------
# log_performance
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_log_performance_yields_control() -> None:
    executed = False
    with log_performance("test.op"):
        executed = True
    assert executed


@pytest.mark.unit
def test_log_performance_logs_at_debug(tmp_path: Path) -> None:
    records: list[str] = []

    handler_id = logger.add(lambda m: records.append(m.record["message"]), level="DEBUG")
    try:
        with log_performance("test.operation", key="value"):
            pass
    finally:
        logger.remove(handler_id)

    assert any("test.operation" in r for r in records)


@pytest.mark.unit
def test_log_performance_logs_on_exception(tmp_path: Path) -> None:
    records: list[str] = []

    handler_id = logger.add(lambda m: records.append(m.record["message"]), level="DEBUG")
    try:
        with pytest.raises(ValueError), log_performance("failing.op"):
            raise ValueError("boom")
    finally:
        logger.remove(handler_id)

    assert any("failing.op" in r for r in records)


@pytest.mark.unit
def test_log_performance_includes_context_in_record() -> None:
    records: list[dict[str, object]] = []

    handler_id = logger.add(lambda m: records.append(m.record), level="DEBUG")  # type: ignore[misc]
    try:
        with log_performance("ctx.op", user_id=99, action="transcribe"):
            pass
    finally:
        logger.remove(handler_id)

    perf_records = [r for r in records if "ctx.op" in str(r["message"])]
    assert perf_records, "expected at least one perf record"
    extra = perf_records[0]["extra"]
    assert extra["user_id"] == 99  # type: ignore[index]
    assert extra["action"] == "transcribe"  # type: ignore[index]
