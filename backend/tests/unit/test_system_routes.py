"""Unit tests for groundcontrol.api.routes.system (macOS platform and permissions)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from groundcontrol.api.routes import system
from groundcontrol.system import _permissions_macos


@pytest.mark.unit
def test_platform_info_reports_macos_name_version_and_build() -> None:
    with (
        patch.object(system.platform, "system", return_value="Darwin"),
        patch.object(system.platform, "mac_ver", return_value=("15.2", ("", "", ""), "")),
        patch.object(system.platform, "release", return_value="24.2.0"),
        patch.object(system.platform, "machine", return_value="arm64"),
        patch.object(system.platform, "node", return_value="macbook"),
        patch.object(system.platform, "python_version", return_value="3.12.12"),
        patch.object(system, "_processor_name", return_value="Apple M1"),
        patch.object(system, "_total_ram_gb", return_value=8.0),
    ):
        info = system._get_platform_info()

    assert info.os_name == "macOS"
    assert info.os_version == "15.2"
    assert info.os_build == "24.2.0"
    assert info.architecture == "arm64"
    assert info.processor == "Apple M1"
    assert info.total_ram_gb == 8.0


@pytest.mark.unit
def test_processor_name_uses_apple_silicon_brand_string() -> None:
    completed = MagicMock(returncode=0, stdout="Apple M1\n")
    with (
        patch.object(system.sys, "platform", "darwin"),
        patch.object(system.subprocess, "run", return_value=completed) as run,
    ):
        assert system._processor_name() == "Apple M1"

    run.assert_called_once()


@pytest.mark.unit
def test_processor_name_falls_back_when_sysctl_fails() -> None:
    with (
        patch.object(system.sys, "platform", "darwin"),
        patch.object(system.subprocess, "run", side_effect=OSError("missing")),
        patch.object(system.platform, "processor", return_value="arm"),
    ):
        assert system._processor_name() == "arm"


@pytest.mark.unit
def test_permissions_endpoint_returns_macos_statuses() -> None:
    with (
        patch.object(system.sys, "platform", "darwin"),
        patch.object(_permissions_macos, "accessibility_trusted", return_value=True),
        patch.object(_permissions_macos, "screen_recording_allowed", return_value=False),
        patch.object(_permissions_macos, "input_monitoring_allowed", return_value=True),
    ):
        result = system.get_system_permissions()

    assert result.platform == "macos"
    assert result.accessibility is True
    assert result.screen_recording is False
    assert result.input_monitoring is True
    assert result.microphone is None


@pytest.mark.unit
def test_permissions_endpoint_is_empty_off_macos() -> None:
    with patch.object(system.sys, "platform", "win32"):
        result = system.get_system_permissions()

    assert result.platform == "windows"
    assert result.accessibility is None
    assert result.screen_recording is None
    assert result.microphone is None


@pytest.mark.unit
def test_probes_return_none_off_macos() -> None:
    with patch.object(sys, "platform", "win32"):
        assert _permissions_macos.accessibility_trusted() is None
        assert _permissions_macos.screen_recording_allowed() is None


@pytest.mark.unit
def test_call_bool_function_returns_none_for_missing_framework() -> None:
    with patch.object(_permissions_macos.ctypes, "CDLL", side_effect=OSError("missing")):
        assert _permissions_macos._call_bool_function("/nope", "Symbol") is None


@pytest.mark.unit
def test_call_bool_function_calls_symbol_with_bool_restype() -> None:
    function = MagicMock(return_value=1)
    library = MagicMock()
    library.AXIsProcessTrusted = function
    with patch.object(_permissions_macos.ctypes, "CDLL", return_value=library):
        assert _permissions_macos.accessibility_trusted() is True

    assert function.restype is _permissions_macos.ctypes.c_bool
    assert function.argtypes == []


@pytest.mark.unit
def test_accessibility_trusted_on_macos_uses_application_services() -> None:
    with patch.object(sys, "platform", "darwin"):
        with patch.object(_permissions_macos, "_call_bool_function", return_value=True) as call:
            assert _permissions_macos.accessibility_trusted() is True
    call.assert_called_once_with(_permissions_macos._APPLICATION_SERVICES, "AXIsProcessTrusted")


@pytest.mark.unit
def test_capabilities_endpoint_maps_profile(tmp_path) -> None:
    from groundcontrol.models._compatibility import SystemProfile

    registry = MagicMock()
    registry.model_dir = str(tmp_path)
    profile = SystemProfile(
        platform="darwin",
        arch="arm64",
        ram_total_mb=16_384,
        disk_free_mb=50_000,
        has_cuda_gpu=False,
        gpu_name=None,
        phonon_worker_available=True,
        tinyasr_worker_available=True,
        voice_worker_available=False,
    )
    with (
        patch("groundcontrol.models.get_model_registry", return_value=registry),
        patch("groundcontrol.models.detect_system_profile", return_value=profile) as detect,
    ):
        result = system.get_system_capabilities()

    detect.assert_called_once_with(tmp_path)
    assert result.platform == "darwin"
    assert result.arch == "arm64"
    assert result.ram_total_mb == 16_384
    assert result.phonon_worker_available is True
    assert result.tinyasr_worker_available is True
    assert result.voice_worker_available is False


@pytest.mark.unit
@pytest.mark.asyncio
async def test_simulate_publish_emits_native_deferred_paste_event(monkeypatch) -> None:
    from groundcontrol.api.routes import websocket
    from groundcontrol.simulate import SimulationReport

    captured: list[Any] = []

    class Manager:
        async def broadcast(self, message: object) -> None:
            captured.append(message)

    report = SimulationReport(
        text="Ground Control paste check successful.",
        expected_text="Ground Control paste check successful.",
        model_id="phonon-2.5-en",
        model_load_ms=0,
        vad_ms=2,
        stt_ms=100,
        total_ms=150,
        audio_seconds=1.0,
        speech_ratio=1.0,
        copied=True,
        pasted=False,
        word_error_rate=0.0,
        raw_text="ground control paste check successful",
    )
    monkeypatch.setenv("GROUNDCONTROL_ENABLE_SIMULATION", "1")
    monkeypatch.setenv("GROUNDCONTROL_NATIVE_PASTE", "1")
    with (
        patch("groundcontrol.simulate._synthesize_wav", return_value=Path("/tmp/sim.wav")),
        patch("groundcontrol.simulate.read_wav", return_value=object()),
        patch("groundcontrol.simulate.run_simulation", return_value=report),
        patch.object(websocket, "get_connection_manager", return_value=Manager()),
    ):
        response = await system.simulate_dictation(
            system.SimulationRequest(
                text="Ground Control paste check successful.",
                paste=True,
                polish=True,
                publish=True,
            )
        )

    assert response["text"] == report.text
    assert len(captured) == 1
    assert captured[0].payload["paste_deferred"] is True


@pytest.mark.unit
@pytest.mark.asyncio
async def test_clipboard_restore_route_acknowledges_native_paste(monkeypatch) -> None:
    with patch(
        "groundcontrol.system.clipboard.restore_deferred_clipboard", return_value=True
    ) as restore:
        response = await system.restore_clipboard_after_paste()

    assert response.restored is True
    restore.assert_called_once_with()
