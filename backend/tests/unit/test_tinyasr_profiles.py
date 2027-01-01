"""Tests for Telegram TinyASR local pack detection."""

from __future__ import annotations

from pathlib import Path

import pytest

from groundcontrol.models._tinyasr_catalog import tinyasr_pack_languages
from groundcontrol.models._tinyasr_profiles import detect_tinyasr_layout, inspect_tinyasr_layout


def _touch(path: Path, name: str) -> Path:
    target = path / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"x")
    return target


def test_detects_compressed_catalog_layout(tmp_path: Path) -> None:
    root = tmp_path / "tinyasr-en-ru-uk"
    root.mkdir()
    for name in (
        "en-ru-uk.tzf.gz",
        "silero_vad.onnx.gz",
        "tinylid.bin.gz",
        "tinypar.tpar.gz",
    ):
        _touch(root, name)

    layout = detect_tinyasr_layout(root)

    assert layout is not None
    assert layout.pack_stem == "en-ru-uk"
    assert layout.pack.compressed is True
    assert layout.vad.compressed is True
    assert layout.tinylid is not None and layout.tinylid.compressed is True
    assert layout.tinypar is not None and layout.tinypar.compressed is True
    assert tinyasr_pack_languages(layout.pack.path.name) == ("en", "ru", "uk")


def test_detects_uncompressed_custom_layout_with_optional_helpers(tmp_path: Path) -> None:
    root = tmp_path / "my-pack"
    root.mkdir()
    _touch(root, "custom.tzf")
    _touch(root, "silero_vad.onnx")

    layout = detect_tinyasr_layout(root)

    assert layout is not None
    assert layout.pack_stem == "custom"
    assert layout.pack.compressed is False
    assert layout.tinylid is None and layout.tinypar is None
    assert tinyasr_pack_languages(layout.pack.path.name) is None


def test_same_pack_compressed_and_uncompressed_counts_as_one(tmp_path: Path) -> None:
    root = tmp_path / "both"
    root.mkdir()
    _touch(root, "en-ru-uk.tzf.gz")
    _touch(root, "en-ru-uk.tzf")
    _touch(root, "silero_vad.onnx")
    _touch(root, "silero_vad.onnx.gz")

    layout = detect_tinyasr_layout(root)

    assert layout is not None
    assert layout.pack.path.name == "en-ru-uk.tzf"
    assert layout.vad.path.name == "silero_vad.onnx"


def test_rejects_multi_pack_folder_with_clear_reason(tmp_path: Path) -> None:
    root = tmp_path / "upstream-models"
    root.mkdir()
    _touch(root, "en-ru-uk.tzf.gz")
    _touch(root, "fr-de.tzf.gz")
    _touch(root, "silero_vad.onnx.gz")

    with pytest.raises(ValueError, match="contains 2 speech packs"):
        inspect_tinyasr_layout(root)


def test_rejects_missing_pack_or_vad(tmp_path: Path) -> None:
    root = tmp_path / "pack"
    root.mkdir()
    with pytest.raises(ValueError, match=r"one .tzf"):
        inspect_tinyasr_layout(root)
    _touch(root, "pack.tzf")
    with pytest.raises(ValueError, match=r"silero_vad.onnx"):
        inspect_tinyasr_layout(root)
