"""Unit tests for TinyASR native library discovery."""

from __future__ import annotations

from pathlib import Path

import pytest

from groundcontrol_tinyasr_worker import _native


def test_native_library_env_override_is_first_candidate(
    tmp_path: Path,
    monkeypatch,
) -> None:
    library = tmp_path / "custom-libtinyasr.dylib"
    monkeypatch.setenv(_native.ENV_NATIVE_LIBRARY, str(library))
    assert _native.native_library_candidates()[0] == library


def test_find_native_library_uses_existing_override(tmp_path: Path, monkeypatch) -> None:
    library = tmp_path / "libtinyasr.dylib"
    library.write_bytes(b"native")
    monkeypatch.setenv(_native.ENV_NATIVE_LIBRARY, str(library))
    assert _native.find_native_library() == library


def test_resolve_native_library_rejects_missing_override(tmp_path: Path, monkeypatch) -> None:
    missing = tmp_path / "missing.dylib"
    monkeypatch.setattr(_native, "native_library_candidates", lambda: (missing,))
    with pytest.raises(_native.TinyAsrNativeError, match="build-tinyasr"):
        _native.resolve_native_library()
