"""Tests for the recent rotating log viewer route."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from groundcontrol.api.routes.logs import get_logs


@pytest.mark.unit
def test_logs_merge_daily_files_and_filter_to_recent_hours(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from groundcontrol.system import paths

    now = datetime.now().astimezone()
    old = (now - timedelta(hours=30)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    recent = (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    (tmp_path / "groundcontrol_2026-12-29.log").write_text(
        f"{old} | ERROR | old failure\n", encoding="utf-8"
    )
    (tmp_path / "groundcontrol_2026-12-30.log").write_text(
        f"{recent} | INFO | recent success\n    continuation detail\n", encoding="utf-8"
    )
    monkeypatch.setattr(paths, "resolve_log_dir", lambda: tmp_path)

    result = get_logs(lines=10, hours=24)

    assert result.hours == 24
    assert result.total_lines == 2
    assert result.lines == [
        f"{recent} | INFO | recent success",
        "    continuation detail",
    ]
    assert result.files == [str(tmp_path / "groundcontrol_2026-12-30.log")]
    assert result.truncated is False


@pytest.mark.unit
def test_logs_report_truncation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from groundcontrol.system import paths

    now = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    (tmp_path / "groundcontrol_2026-12-30.log").write_text(
        "\n".join(f"{now} | INFO | line {index}" for index in range(5)), encoding="utf-8"
    )
    monkeypatch.setattr(paths, "resolve_log_dir", lambda: tmp_path)

    result = get_logs(lines=2, hours=24)

    assert result.total_lines == 5
    assert result.lines[-1].endswith("line 4")
    assert result.truncated is True
