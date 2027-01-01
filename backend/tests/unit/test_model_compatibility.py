"""Unit tests for hardware/OS/worker compatibility checks on catalog models."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

from groundcontrol.models._catalog import (
    KOKORO_MODEL_ID,
    PHONON_MODEL_ID,
    get_catalog_entry,
)
from groundcontrol.models._compatibility import (
    SystemProfile,
    _disk_requirement_mb,
    _existing_dir,
    _normalize_arch,
    _normalize_platform,
    check_compatibility,
    detect_system_profile,
)
from groundcontrol.models._types import CompatibilityLevel

if TYPE_CHECKING:
    from pathlib import Path


def _entry(model_id: str):
    entry = get_catalog_entry(model_id)
    assert entry is not None
    return entry


def _profile(**overrides: object) -> SystemProfile:
    values: dict[str, object] = {
        "platform": "darwin",
        "arch": "arm64",
        "ram_total_mb": 16_384,
        "disk_free_mb": 50_000,
        "has_cuda_gpu": False,
        "gpu_name": None,
        "phonon_worker_available": True,
        "tinyasr_worker_available": True,
        "voice_worker_available": True,
    }
    values.update(overrides)
    return SystemProfile(**values)  # type: ignore[arg-type]


class TestCheckCompatibility:
    def test_healthy_machine_is_compatible(self) -> None:
        result = check_compatibility(_entry(PHONON_MODEL_ID), _profile())
        assert result.level == CompatibilityLevel.COMPATIBLE
        assert result.summary == "Compatible - runs on this PC"
        assert result.reasons == []

    def test_gpu_optional_model_mentions_gpu_when_present(self) -> None:
        entry = _entry("whisper-small")
        profile = _profile(platform="win32", arch="x64", has_cuda_gpu=True, gpu_name="RTX 4070")
        result = check_compatibility(entry, profile)
        assert result.level == CompatibilityLevel.COMPATIBLE
        assert "GPU acceleration" in result.summary

    def test_unsupported_os(self) -> None:
        result = check_compatibility(_entry(PHONON_MODEL_ID), _profile(platform="linux"))
        assert result.level == CompatibilityLevel.UNSUPPORTED
        assert "operating system" in result.reasons[0]

    def test_intel_mac_is_unsupported(self) -> None:
        result = check_compatibility(_entry("whisper-base"), _profile(arch="x64"))
        assert result.level == CompatibilityLevel.UNSUPPORTED
        assert "Apple Silicon" in result.reasons[0]

    def test_arm_windows_is_unsupported(self) -> None:
        profile = _profile(platform="win32", arch="arm64")
        result = check_compatibility(_entry("whisper-base"), profile)
        assert result.level == CompatibilityLevel.UNSUPPORTED
        assert "64-bit" in result.reasons[0]

    def test_missing_phonon_worker_blocks_phonon(self) -> None:
        profile = _profile(phonon_worker_available=False)
        result = check_compatibility(_entry(PHONON_MODEL_ID), profile)
        assert result.level == CompatibilityLevel.UNSUPPORTED
        assert any("Phonon-2 worker" in reason for reason in result.reasons)

    def test_missing_voice_worker_blocks_kokoro(self) -> None:
        profile = _profile(voice_worker_available=False)
        result = check_compatibility(_entry(KOKORO_MODEL_ID), profile)
        assert result.level == CompatibilityLevel.UNSUPPORTED
        assert any("voice worker" in reason for reason in result.reasons)

    def test_tinyasr_requires_its_worker_on_apple_silicon(self) -> None:
        entry = _entry("tinyasr-en-ru-uk")
        compatible = check_compatibility(entry, _profile())
        assert compatible.level == CompatibilityLevel.COMPATIBLE
        missing = check_compatibility(entry, _profile(tinyasr_worker_available=False))
        assert missing.level == CompatibilityLevel.UNSUPPORTED
        assert any("TinyASR worker" in reason for reason in missing.reasons)

    def test_tinyasr_is_macos_only_in_this_release(self) -> None:
        entry = _entry("tinyasr-en-ru-uk")
        result = check_compatibility(entry, _profile(platform="win32", arch="x64"))
        assert result.level == CompatibilityLevel.UNSUPPORTED
        assert any("operating system" in reason for reason in result.reasons)

    def test_missing_voice_worker_does_not_block_whisper(self) -> None:
        profile = _profile(voice_worker_available=False, phonon_worker_available=False)
        result = check_compatibility(_entry("whisper-tiny"), profile)
        assert result.level == CompatibilityLevel.COMPATIBLE

    def test_low_disk_blocks_download(self) -> None:
        result = check_compatibility(_entry(PHONON_MODEL_ID), _profile(disk_free_mb=100))
        assert result.level == CompatibilityLevel.UNSUPPORTED
        assert any("400 MB free disk space" in reason for reason in result.reasons)

    def test_unknown_disk_skips_disk_check(self) -> None:
        result = check_compatibility(_entry(PHONON_MODEL_ID), _profile(disk_free_mb=0))
        assert result.level == CompatibilityLevel.COMPATIBLE

    def test_low_ram_is_limited_not_unsupported(self) -> None:
        result = check_compatibility(_entry("whisper-small"), _profile(ram_total_mb=1024))
        assert result.level == CompatibilityLevel.LIMITED
        assert result.summary == "Compatible, with limits"
        assert any("RAM" in reason for reason in result.reasons)

    def test_unknown_ram_skips_ram_warning(self) -> None:
        result = check_compatibility(_entry("whisper-small"), _profile(ram_total_mb=0))
        assert result.level == CompatibilityLevel.COMPATIBLE

    def test_blockers_and_warnings_are_both_reported(self) -> None:
        profile = _profile(phonon_worker_available=False, ram_total_mb=512)
        result = check_compatibility(_entry(PHONON_MODEL_ID), profile)
        assert result.level == CompatibilityLevel.UNSUPPORTED
        assert len(result.reasons) == 2

    def test_disk_requirement_uses_explicit_catalog_value(self) -> None:
        assert _disk_requirement_mb(_entry(PHONON_MODEL_ID)) == 400

    def test_disk_requirement_derived_from_download_size(self) -> None:
        entry = _entry("whisper-tiny")
        expected = max(entry.size_bytes, sum(f.size_bytes for f in entry.files)) // (1024 * 1024)
        assert _disk_requirement_mb(entry) == expected + 64


class TestDetectSystemProfile:
    def test_detects_platform_arch_and_resources(self, tmp_path: Path) -> None:
        gpu = SimpleNamespace(has_gpu=True, primary=SimpleNamespace(name="RTX 4090"))
        with (
            patch("groundcontrol.models._compatibility.platform.system", return_value="Darwin"),
            patch("groundcontrol.models._compatibility.platform.machine", return_value="arm64"),
            patch(
                "groundcontrol.models._compatibility.psutil.virtual_memory",
                return_value=SimpleNamespace(total=16 * 1024 * 1024 * 1024),
            ),
            patch(
                "groundcontrol.models._compatibility.shutil.disk_usage",
                return_value=SimpleNamespace(free=100 * 1024 * 1024 * 1024),
            ),
            patch("groundcontrol.system.gpu.detect_gpu", return_value=gpu),
            patch(
                "groundcontrol.system.paths.resolve_phonon_worker_command", return_value=["phonon"]
            ),
            patch(
                "groundcontrol.system.paths.resolve_tinyasr_worker_command",
                return_value=["tinyasr"],
            ),
            patch("groundcontrol.system.paths.resolve_voice_worker_command", return_value=None),
        ):
            profile = detect_system_profile(tmp_path)
        assert profile.platform == "darwin"
        assert profile.arch == "arm64"
        assert profile.ram_total_mb == 16 * 1024
        assert profile.disk_free_mb == 100 * 1024
        assert profile.has_cuda_gpu is True
        assert profile.gpu_name == "RTX 4090"
        assert profile.phonon_worker_available is True
        assert profile.tinyasr_worker_available is True
        assert profile.voice_worker_available is False

    def test_failures_degrade_to_unknown_values(self) -> None:
        gpu = SimpleNamespace(has_gpu=False, primary=None)
        with (
            patch("groundcontrol.models._compatibility.platform.system", return_value="Linux"),
            patch("groundcontrol.models._compatibility.platform.machine", return_value="aarch64"),
            patch(
                "groundcontrol.models._compatibility.psutil.virtual_memory",
                side_effect=RuntimeError("no psutil"),
            ),
            patch(
                "groundcontrol.models._compatibility.shutil.disk_usage",
                side_effect=OSError("no disk"),
            ),
            patch("groundcontrol.system.gpu.detect_gpu", return_value=gpu),
            patch(
                "groundcontrol.system.paths.resolve_phonon_worker_command",
                side_effect=RuntimeError("boom"),
            ),
        ):
            profile = detect_system_profile(None)
        assert profile.platform == "linux"
        assert profile.arch == "arm64"
        assert profile.ram_total_mb == 0
        assert profile.disk_free_mb == 0
        assert profile.has_cuda_gpu is False
        assert profile.gpu_name is None
        assert profile.phonon_worker_available is False
        assert profile.tinyasr_worker_available is False
        assert profile.voice_worker_available is False


class TestNormalizers:
    def test_normalize_platform(self) -> None:
        with patch("groundcontrol.models._compatibility.platform.system", return_value="Windows"):
            assert _normalize_platform() == "win32"
        with patch("groundcontrol.models._compatibility.platform.system", return_value="Darwin"):
            assert _normalize_platform() == "darwin"
        with patch("groundcontrol.models._compatibility.platform.system", return_value="Linux"):
            assert _normalize_platform() == "linux"

    def test_normalize_arch(self) -> None:
        assert _normalize_arch("x86_64") == "x64"
        assert _normalize_arch("AMD64") == "x64"
        assert _normalize_arch("arm64") == "arm64"
        assert _normalize_arch("aarch64") == "arm64"
        assert _normalize_arch("riscv64") == "riscv64"

    def test_existing_dir_falls_back_to_existing_parent(self, tmp_path: Path) -> None:
        assert _existing_dir(tmp_path / "missing" / "deeper") == tmp_path

    def test_existing_dir_uses_home_when_none(self) -> None:
        assert _existing_dir(None).exists()


def test_detect_gpu_mock_not_required_when_probe_raises() -> None:
    with (
        patch("groundcontrol.system.gpu.detect_gpu", MagicMock(side_effect=RuntimeError("no gpu"))),
        patch("groundcontrol.models._compatibility.platform.system", return_value="Windows"),
        patch("groundcontrol.models._compatibility.platform.machine", return_value="x86_64"),
    ):
        profile = detect_system_profile(None)
    assert profile.platform == "win32"
    assert profile.arch == "x64"
    assert profile.has_cuda_gpu is False
