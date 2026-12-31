"""Tests for the optional Apple Foundation Models polish helper."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

from groundcontrol.corrections import _apple

if TYPE_CHECKING:
    import pytest


def _fake_helper(tmp_path: Path, *, available: bool = True, rewrite: str = "Hello, world.") -> Path:
    helper = tmp_path / "apple-polish"
    helper.write_text(
        "#!" + sys.executable + "\n"
        "import json, sys\n"
        f"AVAILABLE = {available!r}\n"
        f"REWRITE = {rewrite!r}\n"
        "if 'status' in sys.argv:\n"
        "    print(json.dumps({'platform_supported': True, 'os_supported': True, "
        "'framework_available': True, 'model_available': AVAILABLE, "
        "'reason': 'available' if AVAILABLE else 'model_not_ready', "
        "'recommended_fallback': 'Qwen2.5 1.5B Instruct'}))\n"
        "    raise SystemExit(0)\n"
        "for line in sys.stdin:\n"
        "    req = json.loads(line)\n"
        "    print(json.dumps({'id': req.get('id'), 'ok': True, 'text': REWRITE}), flush=True)\n",
        encoding="utf-8",
    )
    helper.chmod(0o755)
    return helper


def test_status_parses_native_helper_contract(tmp_path: Path) -> None:
    helper = _fake_helper(tmp_path)

    status = _apple.get_apple_foundation_status(helper)

    assert status.model_available is True
    assert status.reason == "available"


def test_missing_helper_reports_unavailable_without_raising(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_apple, "_macos_major_version", lambda: 26)
    status = _apple.get_apple_foundation_status(tmp_path / "missing")

    assert status.model_available is False
    assert status.reason == "helper_missing"


def test_older_macos_reports_os_too_old(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_apple, "_macos_major_version", lambda: 15)
    status = _apple.get_apple_foundation_status(tmp_path / "missing")

    assert status.model_available is False
    assert status.os_supported is False
    assert status.reason == "os_too_old"


def test_persistent_helper_rewrites_text_and_ignores_default_model_work(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    helper = _fake_helper(tmp_path)
    monkeypatch.setattr(
        _apple,
        "get_apple_foundation_status",
        lambda _helper=None: _apple.AppleFoundationStatus(
            platform_supported=True,
            os_supported=True,
            framework_available=True,
            model_available=True,
            reason="available",
        ),
    )
    service = _apple.AppleFoundationCorrectionService(helper)
    try:
        service.load()
        result = service.correct(
            "hello world",
            mode_id="professional",
            mode_prompt="Make this professional. Return only the text.\n\n{text}",
        )
        assert result == "Hello, world."
    finally:
        service.shutdown()


def test_ready_probe_never_waits_for_warmup_lock(tmp_path: Path) -> None:
    service = _apple.AppleFoundationCorrectionService(_fake_helper(tmp_path))
    service._ready = True
    process = type("Process", (), {"poll": lambda self: None})()
    service._process = process  # type: ignore[assignment]
    assert service._lock.acquire(blocking=False) is True
    try:
        # Status polling runs on the API event loop while warm-up holds this lock.
        assert service.is_ready is True
    finally:
        service._lock.release()


def test_non_macos_environment_reports_platform_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_apple.sys, "platform", "linux")
    status = _apple.get_apple_foundation_status()
    assert status.platform_supported is False
    assert status.reason == "not_macos"
