"""Tests for recognized Phonon local model layouts and profile aliases."""

from __future__ import annotations

from pathlib import Path

import pytest

from groundcontrol.models import _phonon_profiles
from groundcontrol.models._phonon_profiles import detect_phonon_layout, prepare_phonon_model_dir


def _sparse(root: Path, files: tuple[tuple[str, int], ...]) -> Path:
    root.mkdir(parents=True)
    for name, size in files:
        with (root / name).open("wb") as handle:
            handle.truncate(size)
    return root


def test_detects_five_value_and_nano_layouts(tmp_path: Path) -> None:
    five = _sparse(
        tmp_path / "five",
        (("config.json", 1), ("model.fermion", 1), ("packed_manifest.json", 1)),
    )
    nano = _sparse(
        tmp_path / "nano",
        (("phonon_nano.fmn", 8_390_703), ("tokenizer.model", 270_755)),
    )
    assert detect_phonon_layout(five) == "five-value"
    assert detect_phonon_layout(nano) == "nano"
    assert prepare_phonon_model_dir(five) == five
    assert prepare_phonon_model_dir(nano) == nano


@pytest.mark.parametrize(
    ("layout", "manifest_size", "shards"),
    [
        ("micro", 48_883, (("model-00001.safetensors", 326_620_439),)),
        ("audio6", 48_841, (("model-00001.safetensors", 449_914_173),)),
        (
            "parity",
            24_278,
            (
                ("model-00001.safetensors", 372_786_236),
                ("model-00002.safetensors", 444_785_512),
            ),
        ),
    ],
)
def test_arbitrarily_named_phonon_one_gets_fermion_profile_alias(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    layout: str,
    manifest_size: int,
    shards: tuple[tuple[str, int], ...],
) -> None:
    source = _sparse(
        tmp_path / "renamed-user-folder",
        (
            ("config.json", 5_753),
            ("model.safetensors.index.json", 100),
            ("packed_manifest.json", manifest_size),
            *shards,
        ),
    )
    monkeypatch.setattr(_phonon_profiles.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))

    assert detect_phonon_layout(source) == layout
    prepared = prepare_phonon_model_dir(source)

    assert prepared != source
    assert prepared.is_symlink()
    assert prepared.resolve() == source.resolve()
    assert prepared.name == _phonon_profiles.profile_dirname(layout)  # type: ignore[arg-type]
    assert prepare_phonon_model_dir(source) == prepared


def test_unknown_directory_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "not-phonon"
    source.mkdir()
    (source / "config.json").write_text("{}", encoding="utf-8")
    assert detect_phonon_layout(source) is None
    assert prepare_phonon_model_dir(source) == source
