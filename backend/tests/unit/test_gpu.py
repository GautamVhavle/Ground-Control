"""Unit tests for groundcontrol.system.gpu."""

from __future__ import annotations

import subprocess
import sys
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from groundcontrol.system import gpu
from groundcontrol.system.gpu import detect_gpu, refresh_gpu_info

if TYPE_CHECKING:
    from collections.abc import Iterator

    from pytest_mock import MockerFixture

pytestmark = pytest.mark.unit

_MB = 1024 * 1024


@pytest.fixture(autouse=True)
def _clear_gpu_cache(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Clear the cache and exercise the CUDA probe path unless a test overrides the platform."""
    monkeypatch.setattr(gpu.sys, "platform", "win32")
    refresh_gpu_info()
    yield
    refresh_gpu_info()


def test_macos_skips_ctranslate2_probe(
    monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
) -> None:
    monkeypatch.setattr(gpu.sys, "platform", "darwin")

    def fail_probe() -> None:
        raise AssertionError("CTranslate2 must not be imported on macOS")

    mocker.patch.object(gpu, "_detect_via_ctranslate2", fail_probe)

    info = detect_gpu()

    assert info.cuda_available is False
    assert info.devices == []
    assert info.error == "CUDA is not available on macOS"


def _install_ctranslate2(mocker: MockerFixture, count: int | Exception) -> MagicMock:
    """Register a fake ``ctranslate2`` module and return its device-count mock."""
    counter = MagicMock()
    if isinstance(count, Exception):
        counter.side_effect = count
    else:
        counter.return_value = count
    mocker.patch.dict(sys.modules, {"ctranslate2": SimpleNamespace(get_cuda_device_count=counter)})
    return counter


def _smi(mocker: MockerFixture, stdout: str = "", returncode: int = 0) -> MagicMock:
    """Patch ``subprocess.run`` inside the gpu module."""
    return mocker.patch.object(
        gpu.subprocess,
        "run",
        return_value=subprocess.CompletedProcess(
            args=[], returncode=returncode, stdout=stdout, stderr=""
        ),
    )


def test_zero_devices_reports_no_gpu(mocker: MockerFixture) -> None:
    _install_ctranslate2(mocker, 0)
    run = _smi(mocker)

    info = detect_gpu()

    assert info.cuda_available is False
    assert info.has_gpu is False
    assert info.devices == []
    assert info.error is None
    run.assert_not_called()


def test_multiple_devices_enriched_by_nvidia_smi(mocker: MockerFixture) -> None:
    _install_ctranslate2(mocker, 2)
    _smi(mocker, "NVIDIA GeForce RTX 3080, 10240, 551.23\nNVIDIA T4, 15360, 551.23\n")

    info = detect_gpu()

    assert info.has_gpu is True
    assert [d.name for d in info.devices] == ["NVIDIA GeForce RTX 3080", "NVIDIA T4"]
    assert info.devices[0].vram_bytes == 10240 * _MB
    assert info.devices[1].vram_bytes == 15360 * _MB
    assert info.devices[0].driver_version == "551.23"
    assert info.devices[0].index == 0
    assert info.devices[1].index == 1


def test_nvidia_smi_called_with_safe_arguments(mocker: MockerFixture) -> None:
    _install_ctranslate2(mocker, 1)
    run = _smi(mocker, "GPU, 1024, 500.00")

    detect_gpu()

    args, kwargs = run.call_args
    assert args[0][0] == "nvidia-smi"
    assert kwargs["timeout"] == 2
    assert kwargs["check"] is False
    assert kwargs["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError("nvidia-smi"),
        subprocess.TimeoutExpired(cmd="nvidia-smi", timeout=2),
        OSError("blocked"),
    ],
)
def test_nvidia_smi_failure_keeps_placeholder_name(mocker: MockerFixture, error: Exception) -> None:
    _install_ctranslate2(mocker, 2)
    mocker.patch.object(gpu.subprocess, "run", side_effect=error)

    info = detect_gpu()

    assert info.has_gpu is True
    assert [d.name for d in info.devices] == ["CUDA Device 0", "CUDA Device 1"]
    assert all(d.vram_bytes == 0 for d in info.devices)
    assert all(d.driver_version is None for d in info.devices)


def test_nvidia_smi_nonzero_exit_keeps_placeholder_name(mocker: MockerFixture) -> None:
    _install_ctranslate2(mocker, 1)
    _smi(mocker, "ignored, 1, 1", returncode=9)

    info = detect_gpu()

    assert info.devices[0].name == "CUDA Device 0"


def test_malformed_nvidia_smi_lines_are_ignored(mocker: MockerFixture) -> None:
    _install_ctranslate2(mocker, 3)
    _smi(mocker, "garbage line\nNVIDIA T4, not-a-number, 551.23\nGood GPU, 8192, 551.23\n")

    info = detect_gpu()

    assert [d.name for d in info.devices] == ["CUDA Device 0", "CUDA Device 1", "Good GPU"]
    assert info.devices[2].vram_bytes == 8192 * _MB


def test_nvidia_smi_extra_lines_are_ignored(mocker: MockerFixture) -> None:
    _install_ctranslate2(mocker, 1)
    _smi(mocker, "First, 1024, 1.0\nSecond, 2048, 1.0\n")

    info = detect_gpu()

    assert len(info.devices) == 1
    assert info.devices[0].name == "First"


def test_missing_ctranslate2_falls_back_to_cpu(mocker: MockerFixture) -> None:
    mocker.patch.dict(sys.modules, {"ctranslate2": None})

    info = detect_gpu()

    assert info.cuda_available is False
    assert info.error == "No CUDA detection library available"


def test_never_imports_torch(mocker: MockerFixture) -> None:
    _install_ctranslate2(mocker, 0)
    mocker.patch.dict(sys.modules, {"torch": None})

    info = detect_gpu()

    assert info.error is None


def test_unexpected_error_is_reported_not_raised(mocker: MockerFixture) -> None:
    _install_ctranslate2(mocker, RuntimeError("driver exploded"))

    info = detect_gpu()

    assert info.cuda_available is False
    assert info.error == "driver exploded"


def test_result_is_cached(mocker: MockerFixture) -> None:
    counter = _install_ctranslate2(mocker, 1)
    run = _smi(mocker, "GPU, 1024, 500.00")

    first = detect_gpu()
    second = detect_gpu()

    assert first is second
    counter.assert_called_once()
    run.assert_called_once()


def test_refresh_clears_cache(mocker: MockerFixture) -> None:
    counter = _install_ctranslate2(mocker, 0)

    detect_gpu()
    refresh_gpu_info()
    detect_gpu()

    assert counter.call_count == 2
