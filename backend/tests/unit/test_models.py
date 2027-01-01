"""Unit tests for the on-demand model registry (catalog, install detection, import)."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from groundcontrol.models._catalog import (
    DEFAULT_CORRECTION_MODEL_ID,
    DEFAULT_SPEECH_MODEL_ID,
    FALLBACK_SPEECH_MODEL_ID,
    KOKORO_MODEL_ID,
    LIGHT_CORRECTION_MODEL_ID,
    PHONON_MODEL_ID,
    SPEECH_CATALOG,
    get_catalog_entry,
)
from groundcontrol.models._tinyasr_catalog import tinyasr_catalog_summary, tinyasr_pack_languages
from groundcontrol.models._types import ModelError, ModelInfo, ModelType

# ---------------------------------------------------------------------------
# Fixtures & helpers
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _isolate_model_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep HuggingFace caches and bundled-model paths out of the tests."""
    empty_cache = tmp_path / "hf_cache_empty"
    empty_cache.mkdir()
    monkeypatch.setenv("HF_HUB_CACHE", str(empty_cache))
    monkeypatch.delenv("HUGGINGFACE_HUB_CACHE", raising=False)


def _make_registry(model_dir: Path) -> Any:
    from groundcontrol.models._registry import DefaultModelRegistry

    return DefaultModelRegistry(model_dir)


def _write_sized(path: Path, size: int) -> None:
    """Create *path* (and parents) as a sparse file of exactly *size* bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        fh.truncate(size)


def _install_entry(model_dir: Path, model_id: str) -> Path:
    """Create every pinned file of *model_id* at its exact size under *model_dir*."""
    entry = get_catalog_entry(model_id)
    assert entry is not None
    target = model_dir / entry.dir_name
    sizes = dict(entry.file_sizes)
    for file in entry.files:
        sizes[file.name] = file.size_bytes
    for name in entry.required_files:
        _write_sized(target / name, sizes[name])
    return target


# ---------------------------------------------------------------------------
# ModelInfo dataclass
# ---------------------------------------------------------------------------


class TestModelInfo:
    def test_defaults(self) -> None:
        info = ModelInfo(id="m", name="M", model_type=ModelType.GGUF, path="/tmp/m.gguf")
        assert info.size_bytes == 0
        assert info.is_installed is False
        assert info.is_active is False
        assert info.description == ""
        assert info.tags == []
        assert info.engine == ""
        assert info.provider == ""
        assert info.languages is None
        assert info.is_default is False

    def test_dataclasses_replace(self) -> None:
        info = ModelInfo(
            id="m", name="M", model_type=ModelType.GGUF, path="/tmp/m.gguf", is_installed=True
        )
        updated = dataclasses.replace(info, is_installed=False, path="")
        assert updated.is_installed is False
        assert updated.path == ""
        assert updated.id == "m"


# ---------------------------------------------------------------------------
# _detect_model_type
# ---------------------------------------------------------------------------


class TestDetectModelType:
    def test_gguf_file_detected(self, tmp_path: Path) -> None:
        from groundcontrol.models._registry import _detect_model_type

        f = tmp_path / "model.gguf"
        f.write_bytes(b"GGUF" + b"\x00" * 100)
        assert _detect_model_type(f) == ModelType.GGUF

    def test_non_gguf_file_returns_unknown(self, tmp_path: Path) -> None:
        from groundcontrol.models._registry import _detect_model_type

        f = tmp_path / "model.bin"
        f.write_bytes(b"NOTG" + b"\x00" * 100)
        assert _detect_model_type(f) == ModelType.UNKNOWN

    def test_empty_file_returns_unknown(self, tmp_path: Path) -> None:
        from groundcontrol.models._registry import _detect_model_type

        f = tmp_path / "empty.bin"
        f.write_bytes(b"")
        assert _detect_model_type(f) == ModelType.UNKNOWN


# ---------------------------------------------------------------------------
# Catalog seeding
# ---------------------------------------------------------------------------


class TestDefaultModelRegistrySeed:
    def test_catalog_contains_whisper_phonon_and_voice(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        ids = {m.id for m in registry.list_models()}
        assert ids == {entry.id for entry in SPEECH_CATALOG}
        assert {"whisper-tiny", "whisper-base", "whisper-small", PHONON_MODEL_ID} <= ids
        assert KOKORO_MODEL_ID in ids

    def test_nothing_installed_when_dir_empty(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        assert registry.list_models(installed_only=True) == []
        for info in registry.list_models():
            assert info.is_installed is False
            assert info.path == ""

    def test_whisper_entry_metadata(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        info = registry.get_model("whisper-tiny")
        assert info is not None
        assert info.model_type == ModelType.WHISPER
        assert info.engine == "whisper"
        assert info.provider == "OpenAI Whisper"
        assert info.languages is None
        assert info.tags == ["whisper", "tiny"]
        assert info.download_url is not None
        assert info.download_url.startswith("https://huggingface.co/")

    def test_phonon_entry_metadata(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        info = registry.get_model(PHONON_MODEL_ID)
        assert info is not None
        assert info.model_type == ModelType.PHONON
        assert info.engine == "phonon"
        assert info.provider == "Fermion Research"
        assert info.languages == ["en"]
        assert info.is_default is False
        assert info.download_url is not None
        assert info.download_url.endswith("phonon-2.bps.tar.zst")

    def test_kokoro_entry_metadata(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        info = registry.get_model(KOKORO_MODEL_ID)
        assert info is not None
        assert info.model_type == ModelType.VOICE
        assert info.engine == "voice"
        assert info.is_installed is False

    def test_defaults_are_phonon_and_local_polish(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        defaults = [m.id for m in registry.list_models() if m.is_default]
        assert defaults == [DEFAULT_SPEECH_MODEL_ID, DEFAULT_CORRECTION_MODEL_ID]

    def test_correction_entries_are_pinned_official_snapshots(self, tmp_path: Path) -> None:
        import platform as _platform
        import sys as _sys

        registry = _make_registry(tmp_path / "models")
        apple_silicon = _sys.platform == "darwin" and _platform.machine().lower() in (
            "arm64",
            "aarch64",
        )
        for model_id in (DEFAULT_CORRECTION_MODEL_ID, LIGHT_CORRECTION_MODEL_ID):
            entry = get_catalog_entry(model_id)
            assert entry is not None
            assert entry.model_type == ModelType.CORRECTION
            assert entry.engine == "correction"
            assert len(entry.files) >= 1
            assert sum(f.size_bytes for f in entry.files) == entry.size_bytes
            assert entry.required_files == tuple(f.name for f in entry.files)
            if apple_silicon:
                assert "mlx-community/Qwen2.5-" in entry.repo_url
                assert "mlx" in entry.tags and "gguf" not in entry.tags
                assert any(f.name == "model.safetensors" for f in entry.files)
                assert all("/resolve/" in f.url and len(f.sha256) == 64 for f in entry.files)
                assert len(entry.files) == 8
            else:
                assert entry.repo_url.startswith("https://huggingface.co/Qwen/Qwen2.5-")
                assert len(entry.files) == 1
                assert entry.files[0].name.endswith(".gguf")
                assert "/resolve/" in entry.files[0].url
            info = registry.get_model(model_id)
            assert info is not None
            assert info.model_type == ModelType.CORRECTION
            assert info.is_installed is False
        focused = registry.list_models(model_type=ModelType.CORRECTION)
        assert {m.id for m in focused} == {
            DEFAULT_CORRECTION_MODEL_ID,
            LIGHT_CORRECTION_MODEL_ID,
        }

    def test_small_is_fallback_and_not_default(self) -> None:
        assert FALLBACK_SPEECH_MODEL_ID == "whisper-small"
        small = get_catalog_entry("whisper-small")
        assert small is not None
        assert "fallback" in small.tags

    def test_speech_catalog_entries_are_fully_pinned(self) -> None:
        speech = [
            entry
            for entry in SPEECH_CATALOG
            if entry.id != KOKORO_MODEL_ID
            and entry.model_type.value in {"phonon", "whisper", "tinyasr"}
        ]
        assert len(speech) == 51
        assert {entry.engine for entry in speech} == {"phonon", "whisper", "tinyasr"}
        assert [entry.id for entry in speech if entry.engine == "phonon"] == [
            "phonon-2.5-en",
            "phonon-2",
            "phonon-2.5-multilingual",
            "phonon-nano",
            "phonon-1-micro",
            "phonon-1",
            "phonon-1-big",
        ]
        for entry in speech:
            pinned_sizes = [file.size_bytes for file in entry.files]
            if entry.archive is not None:
                pinned_sizes.extend(size for _name, size in entry.file_sizes)
            assert sum(pinned_sizes) == entry.size_bytes, entry.id
            assert entry.repo_url.startswith("https://huggingface.co/"), entry.id

            assert entry.required_files, entry.id
            assert all(len(sha) == 64 for _name, sha in entry.file_sha256), entry.id
            for file in entry.files:
                assert "/resolve/" in file.url and len(file.sha256) == 64, entry.id
            if entry.archive is not None:
                assert "/resolve/" in entry.archive.url and len(entry.archive.sha256) == 64
                assert len(entry.file_sha256) == len(entry.file_sizes) == len(entry.required_files)
        multilingual = get_catalog_entry("phonon-2.5-multilingual")
        assert multilingual is not None and len(multilingual.languages or ()) == 25
        assert multilingual.dir_name == "model_phonon25_f25x1_48k_int6"
        nano = get_catalog_entry("phonon-nano")
        assert nano is not None and nano.size_bytes == 8_661_458
        assert nano.required_files == ("phonon_nano.fmn", "tokenizer.model")
        turbo = get_catalog_entry("whisper-large-v3-turbo")
        assert turbo is not None and "vocabulary.json" in turbo.required_files
        assert "recommended" in turbo.tags

    def test_tinyasr_catalog_matches_pinned_upstream_manifest(self) -> None:
        summary = tinyasr_catalog_summary()
        assert summary["packs"] == 37
        assert summary["codes"] == 94
        assert set(summary["helpers"]) == {
            "silero_vad.onnx.gz",
            "tinylid.bin.gz",
            "tinypar.tpar.gz",
        }
        assert summary["helpers"]["tinylid.bin.gz"]["size"] == 3_877_996
        entries = [entry for entry in SPEECH_CATALOG if entry.engine == "tinyasr"]
        assert len(entries) == 37
        assert all(entry.model_type == ModelType.TINYASR for entry in entries)
        assert all(entry.engine == "tinyasr" for entry in entries)
        assert all(entry.platforms == ("darwin",) for entry in entries)
        assert all(entry.requires_worker == "tinyasr" for entry in entries)
        assert all(len(entry.files) == 4 for entry in entries)
        assert all(
            "/resolve/688bb321efd4609a4ff1378647faba0a6ce4e48e/models/" in file.url
            for entry in entries
            for file in entry.files
        )
        assert all(len(file.sha256) == 64 for entry in entries for file in entry.files)
        flagship = get_catalog_entry("tinyasr-en-ru-uk")
        assert flagship is not None
        assert flagship.size_bytes == 39_930_618
        assert flagship.languages == ("en", "ru", "uk")
        assert flagship.required_files == (
            "en-ru-uk.tzf.gz",
            "silero_vad.onnx.gz",
            "tinylid.bin.gz",
            "tinypar.tpar.gz",
        )
        assert get_catalog_entry("tinyasr-en-fa") is None
        assert tinyasr_pack_languages("en-ru-uk.tzf.gz") == ("en", "ru", "uk")
        assert tinyasr_pack_languages("custom-pack.tzf") is None

    def test_tinyasr_registry_entry_metadata(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        info = registry.get_model("tinyasr-en-ru-uk")
        assert info is not None
        assert info.provider == "Telegram"
        assert info.engine == "tinyasr"
        assert info.languages == ["en", "ru", "uk"]
        assert info.model_type == ModelType.TINYASR

    def test_list_models_sorted_by_name(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        names = [m.name for m in registry.list_models()]
        assert names == sorted(names)


# ---------------------------------------------------------------------------
# Install detection (files must be complete and at their pinned sizes)
# ---------------------------------------------------------------------------


class TestInstallDetection:
    def test_whisper_installed_only_when_all_files_match(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        registry = _make_registry(model_dir)
        target = _install_entry(model_dir, "whisper-tiny")
        registry.refresh()

        info = registry.get_model("whisper-tiny")
        assert info is not None
        assert info.is_installed is True
        assert info.path == str(target)

    def test_missing_file_is_not_installed(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        registry = _make_registry(model_dir)
        target = _install_entry(model_dir, "whisper-base")
        (target / "tokenizer.json").unlink()
        registry.refresh()
        info = registry.get_model("whisper-base")
        assert info is not None
        assert info.is_installed is False

    def test_truncated_download_is_not_installed(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        registry = _make_registry(model_dir)
        target = _install_entry(model_dir, "whisper-small")
        entry = get_catalog_entry("whisper-small")
        assert entry is not None
        model_bin = target / "model.bin"
        _write_sized(model_bin, model_bin.stat().st_size - 1)
        registry.refresh()
        info = registry.get_model("whisper-small")
        assert info is not None
        assert info.is_installed is False

    def test_phonon_installed_when_all_files_present(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        _install_entry(model_dir, PHONON_MODEL_ID)
        info = _make_registry(model_dir).get_model(PHONON_MODEL_ID)
        assert info is not None
        assert info.is_installed is True
        assert info.size_bytes > 0

    def test_phonon_not_installed_when_a_file_is_missing(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        target = _install_entry(model_dir, PHONON_MODEL_ID)
        (target / "model.fermion").unlink()
        info = _make_registry(model_dir).get_model(PHONON_MODEL_ID)
        assert info is not None
        assert info.is_installed is False

    def test_phonon_not_installed_when_dir_absent(self, tmp_path: Path) -> None:
        info = _make_registry(tmp_path / "models").get_model(PHONON_MODEL_ID)
        assert info is not None
        assert info.is_installed is False

    def test_kokoro_installed_when_files_present(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        _install_entry(model_dir, KOKORO_MODEL_ID)
        info = _make_registry(model_dir).get_model(KOKORO_MODEL_ID)
        assert info is not None
        assert info.is_installed is True

    def test_refresh_picks_up_files_added_later(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        registry = _make_registry(model_dir)
        assert registry.get_model("whisper-tiny").is_installed is False  # type: ignore[union-attr]
        _install_entry(model_dir, "whisper-tiny")
        registry.refresh()
        assert registry.get_model("whisper-tiny").is_installed is True  # type: ignore[union-attr]

    def test_phonon_size_reports_measured_directory(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        target = _install_entry(model_dir, PHONON_MODEL_ID)
        expected = sum(f.stat().st_size for f in target.rglob("*") if f.is_file())
        info = _make_registry(model_dir).get_model(PHONON_MODEL_ID)
        assert info is not None
        assert info.size_bytes == expected


# ---------------------------------------------------------------------------
# normalize_speech_model_id
# ---------------------------------------------------------------------------


class TestNormalizeSpeechModelId:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("tiny", "whisper-tiny"),
            ("base", "whisper-base"),
            ("small", "whisper-small"),
            ("whisper-tiny", "whisper-tiny"),
            ("whisper-small", "whisper-small"),
            (PHONON_MODEL_ID, PHONON_MODEL_ID),
            (KOKORO_MODEL_ID, KOKORO_MODEL_ID),
        ],
    )
    def test_normalize(self, value: str, expected: str) -> None:
        from groundcontrol.models._catalog import normalize_speech_model_id

        assert normalize_speech_model_id(value) == expected


# ---------------------------------------------------------------------------
# list_models filters
# ---------------------------------------------------------------------------


class TestDefaultModelRegistryListModels:
    def test_installed_only_filter(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        _install_entry(model_dir, "whisper-tiny")
        registry = _make_registry(model_dir)
        installed = registry.list_models(installed_only=True)
        assert [m.id for m in installed] == ["whisper-tiny"]

    def test_model_type_filter(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        whisper = registry.list_models(model_type=ModelType.WHISPER)
        assert {m.id for m in whisper} == {
            "whisper-tiny",
            "whisper-base",
            "whisper-small",
            "whisper-medium",
            "whisper-distil-large-v3",
            "whisper-large-v3-turbo",
            "whisper-large-v3",
        }
        phonon = registry.list_models(model_type=ModelType.PHONON)
        assert {m.id for m in phonon} == {
            DEFAULT_SPEECH_MODEL_ID,
            PHONON_MODEL_ID,
            "phonon-2.5-multilingual",
            "phonon-nano",
            "phonon-1-micro",
            "phonon-1",
            "phonon-1-big",
        }
        voice = registry.list_models(model_type=ModelType.VOICE)
        assert [m.id for m in voice] == [KOKORO_MODEL_ID]

    def test_unknown_type_filter_returns_empty(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        assert registry.list_models(model_type=ModelType.GGUF) == []


# ---------------------------------------------------------------------------
# get_model / import_model
# ---------------------------------------------------------------------------


class TestDefaultModelRegistryGetModel:
    def test_get_model_known_returns_info(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        info = registry.get_model("whisper-tiny")
        assert info is not None
        assert info.id == "whisper-tiny"

    def test_get_model_unknown_returns_none(self, tmp_path: Path) -> None:
        assert _make_registry(tmp_path / "models").get_model("no-such-model") is None


class TestDefaultModelRegistryImportModel:
    def test_import_gguf_file(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        registry = _make_registry(model_dir)
        src = tmp_path / "custom.gguf"
        src.write_bytes(b"GGUF" + b"\x00" * 100)

        info = registry.import_model(str(src))

        assert info.id == "custom"
        assert info.model_type == ModelType.GGUF
        assert info.is_installed is True
        assert Path(info.path) == model_dir / "custom.gguf"
        assert (model_dir / "custom.gguf").exists()
        assert "imported" in info.tags

    def test_import_uses_explicit_model_id(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        registry = _make_registry(model_dir)
        src = tmp_path / "custom.gguf"
        src.write_bytes(b"GGUF" + b"\x00" * 10)
        info = registry.import_model(str(src), model_id="my-model")
        assert info.id == "my-model"
        assert registry.get_model("my-model") is info

    def test_import_raises_when_source_missing(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        with pytest.raises(ModelError, match="does not exist"):
            registry.import_model(str(tmp_path / "missing.gguf"))

    def test_import_raises_on_conflict_with_installed_catalog_model(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        _install_entry(model_dir, "whisper-tiny")
        registry = _make_registry(model_dir)
        src = tmp_path / "whisper-tiny.gguf"
        src.write_bytes(b"GGUF" + b"\x00" * 10)
        with pytest.raises(ModelError, match="already installed"):
            registry.import_model(str(src), model_id="whisper-tiny")

    def test_import_same_file_is_noop_copy(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        registry = _make_registry(model_dir)
        src = model_dir / "same.gguf"
        src.write_bytes(b"GGUF" + b"\x00" * 10)
        info = registry.import_model(str(src))
        assert Path(info.path) == src


# ---------------------------------------------------------------------------
# delete_model
# ---------------------------------------------------------------------------


class TestDefaultModelRegistryDeleteModel:
    def test_delete_downloaded_model_removes_dir_and_keeps_catalog_entry(
        self, tmp_path: Path
    ) -> None:
        model_dir = tmp_path / "models"
        target = _install_entry(model_dir, "whisper-tiny")
        registry = _make_registry(model_dir)
        assert registry.get_model("whisper-tiny").is_installed is True  # type: ignore[union-attr]

        registry.delete_model("whisper-tiny")

        assert not target.exists()
        info = registry.get_model("whisper-tiny")
        assert info is not None
        assert info.is_installed is False
        assert info.path == ""

    def test_delete_phonon_removes_directory(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        target = _install_entry(model_dir, PHONON_MODEL_ID)
        registry = _make_registry(model_dir)
        registry.delete_model(PHONON_MODEL_ID)
        assert not target.exists()
        assert registry.get_model(PHONON_MODEL_ID).is_installed is False  # type: ignore[union-attr]

    def test_delete_not_downloaded_catalog_model_is_allowed(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        registry.delete_model("whisper-tiny")
        assert registry.get_model("whisper-tiny") is not None

    def test_delete_imported_model_removes_from_catalog(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        registry = _make_registry(model_dir)
        src = tmp_path / "custom.gguf"
        src.write_bytes(b"GGUF" + b"\x00" * 10)
        info = registry.import_model(str(src))

        registry.delete_model(info.id)

        assert registry.get_model(info.id) is None
        assert not Path(info.path).exists()

    def test_delete_raises_for_unknown_model(self, tmp_path: Path) -> None:
        registry = _make_registry(tmp_path / "models")
        with pytest.raises(ModelError, match="not found"):
            registry.delete_model("missing-model")


# ---------------------------------------------------------------------------
# disk_usage
# ---------------------------------------------------------------------------


class TestDefaultModelRegistryDiskUsage:
    def test_disk_usage_zero_when_nothing_installed(self, tmp_path: Path) -> None:
        assert _make_registry(tmp_path / "models").disk_usage() == 0

    def test_disk_usage_counts_installed_models(self, tmp_path: Path) -> None:
        model_dir = tmp_path / "models"
        _install_entry(model_dir, "whisper-tiny")
        registry = _make_registry(model_dir)
        expected = sum(f.stat().st_size for f in (model_dir / "tiny").rglob("*") if f.is_file())
        assert registry.disk_usage() == expected


# ---------------------------------------------------------------------------
# Singleton accessors
# ---------------------------------------------------------------------------


class TestModelRegistrySingleton:
    def test_get_model_registry_returns_instance(self, tmp_path: Path) -> None:
        import groundcontrol.models as mod
        from groundcontrol.models import get_model_registry
        from groundcontrol.models._registry import DefaultModelRegistry

        mod._model_registry = None
        with (
            patch("groundcontrol.system.paths.resolve_speech_models_dir", return_value=tmp_path),
            patch("groundcontrol.config.settings.get_settings") as mock_settings,
        ):
            mock_settings.return_value.downloads.custom_model_dir = None
            mgr = get_model_registry()
        try:
            assert isinstance(mgr, DefaultModelRegistry)
        finally:
            mod._model_registry = None

    def test_get_model_registry_returns_same_instance(self, tmp_path: Path) -> None:
        import groundcontrol.models as mod
        from groundcontrol.models import get_model_registry

        mod._model_registry = None
        with (
            patch("groundcontrol.system.paths.resolve_speech_models_dir", return_value=tmp_path),
            patch("groundcontrol.config.settings.get_settings") as mock_settings,
        ):
            mock_settings.return_value.downloads.custom_model_dir = None
            a = get_model_registry()
            b = get_model_registry()
        try:
            assert a is b
        finally:
            mod._model_registry = None

    def test_set_model_registry_replaces_singleton(self) -> None:
        import groundcontrol.models as mod
        from groundcontrol.models import get_model_registry, set_model_registry

        mock_reg = MagicMock()
        try:
            set_model_registry(mock_reg)
            assert get_model_registry() is mock_reg
        finally:
            mod._model_registry = None

    def test_get_model_installer_uses_registry_and_download_manager(self) -> None:
        import groundcontrol.models as mod
        from groundcontrol.models import get_model_installer
        from groundcontrol.models._installer import DefaultModelInstaller

        mod._model_installer = None
        mock_registry = MagicMock()
        mock_downloads = MagicMock()
        with (
            patch("groundcontrol.models.get_model_registry", return_value=mock_registry),
            patch("groundcontrol.downloads.get_download_manager", return_value=mock_downloads),
        ):
            installer = get_model_installer()
        try:
            assert isinstance(installer, DefaultModelInstaller)
            assert get_model_installer() is installer
        finally:
            mod._model_installer = None

    def test_set_model_installer_replaces_singleton(self) -> None:
        import groundcontrol.models as mod
        from groundcontrol.models import get_model_installer, set_model_installer

        mock_installer = MagicMock()
        try:
            set_model_installer(mock_installer)
            assert get_model_installer() is mock_installer
        finally:
            mod._model_installer = None
