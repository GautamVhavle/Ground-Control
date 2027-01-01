"""Tests for engine-aware local model imports and runtime overview."""

from __future__ import annotations

from pathlib import Path

import pytest

from groundcontrol.api.models import ImportModelRequest
from groundcontrol.api.routes.models import import_model, list_model_engines
from groundcontrol.models import ModelError, ModelType, get_engine, list_engines, set_model_registry
from groundcontrol.models._registry import DefaultModelRegistry


def _make_dir(path: Path, files: tuple[str, ...]) -> Path:
    path.mkdir(parents=True)
    for name in files:
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"model-data")
    return path


def _make_sparse(path: Path, sizes: tuple[tuple[str, int], ...]) -> Path:
    path.mkdir(parents=True)
    for name, size in sizes:
        with (path / name).open("wb") as handle:
            handle.truncate(size)
    return path


_PHONON1_TEST_LAYOUTS = (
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
)


@pytest.mark.unit
def test_engine_overview_covers_supported_runtimes() -> None:
    engines = {engine.id: engine for engine in list_engines()}
    assert {"phonon", "tinyasr", "whisper", "correction", "llama_cpp", "voice"} <= engines.keys()
    assert engines["phonon"].source_kind == "directory"
    assert engines["tinyasr"].provider == "Telegram"
    assert engines["tinyasr"].accelerators == ("CPU",)
    assert engines["tinyasr"].requires_worker == "tinyasr"
    assert ".tzf.gz" in engines["tinyasr"].formats[0]
    assert engines["llama_cpp"].source_kind == "file"
    assert "model.fermion" in engines["phonon"].formats[0]
    assert get_engine("missing") is None
    api_engines = list_model_engines()
    assert any(item.id == "llama_cpp" and item.importable for item in api_engines)
    tiny = next(item for item in api_engines if item.id == "tinyasr")
    assert tiny.provider == "Telegram"
    assert tiny.accelerators == ["CPU"]
    assert "CPU only" in tiny.hardware


@pytest.mark.unit
def test_phonon_import_is_linked_persisted_and_restored(tmp_path: Path) -> None:
    managed = tmp_path / "managed"
    registry = DefaultModelRegistry(managed)
    source = _make_dir(
        tmp_path / "custom_phonon",
        ("config.json", "model.fermion", "packed_manifest.json"),
    )

    info = registry.import_model(str(source), engine="phonon", name="My Phonon")

    assert info.engine == "phonon"
    assert info.model_type == ModelType.PHONON
    assert info.is_installed is True
    assert Path(info.path) == source.resolve()
    assert not (managed / "custom_phonon").exists()
    restored = DefaultModelRegistry(managed).get_model(info.id)
    assert restored is not None
    assert restored.name == "My Phonon"
    assert restored.is_installed is True


@pytest.mark.unit
def test_phonon_nano_and_phonon_one_imports_are_supported(tmp_path: Path) -> None:
    registry = DefaultModelRegistry(tmp_path / "managed")
    nano = _make_dir(tmp_path / "my-nano", ("phonon_nano.fmn", "tokenizer.model"))
    info = registry.import_model(str(nano), engine="phonon", name="My Nano")
    assert info.model_type == ModelType.PHONON
    assert info.languages == ["en"]
    assert Path(info.path) == nano.resolve()

    for layout, manifest_size, shards in _PHONON1_TEST_LAYOUTS:
        source = _make_sparse(
            tmp_path / f"custom-{layout}",
            (
                ("config.json", len('{"languages":["en"]}')),
                ("model.safetensors.index.json", 2),
                ("packed_manifest.json", manifest_size),
                *shards,
            ),
        )
        imported = registry.import_model(str(source), engine="phonon")
        assert imported.model_type == ModelType.PHONON
        assert imported.engine == "phonon"
        assert Path(imported.path) == source.resolve()


@pytest.mark.unit
def test_catalog_name_collision_gets_custom_suffix_but_explicit_id_is_rejected(
    tmp_path: Path,
) -> None:
    registry = DefaultModelRegistry(tmp_path / "managed")
    source = _make_dir(tmp_path / "phonon-nano", ("phonon_nano.fmn", "tokenizer.model"))

    imported = registry.import_model(str(source), engine="phonon")
    assert imported.id == "phonon-nano-custom"

    second = _make_dir(tmp_path / "other-nano", ("phonon_nano.fmn", "tokenizer.model"))
    with pytest.raises(ModelError, match="reserved"):
        registry.import_model(str(second), engine="phonon", model_id="phonon-nano")


@pytest.mark.unit
def test_whisper_and_correction_directory_validation(tmp_path: Path) -> None:
    registry = DefaultModelRegistry(tmp_path / "managed")
    whisper = _make_dir(tmp_path / "tiny-ct2", ("config.json", "model.bin", "tokenizer.json"))
    info = registry.import_model(str(whisper), engine="whisper")
    assert info.id == "whisper-tiny-ct2"
    assert info.engine == "whisper"
    assert info.model_type == ModelType.WHISPER

    correction = _make_dir(tmp_path / "small-mlx", ("config.json", "model.safetensors"))
    info = registry.import_model(str(correction), engine="correction")
    assert info.engine == "correction"
    assert info.model_type == ModelType.CORRECTION

    bad = _make_dir(tmp_path / "not-a-model", ("readme.txt",))
    with pytest.raises(ModelError, match=r"config\.json"):
        registry.import_model(str(bad), engine="whisper")


@pytest.mark.unit
def test_tinyasr_custom_import_links_compressed_pack_and_restores(tmp_path: Path) -> None:
    managed = tmp_path / "managed"
    registry = DefaultModelRegistry(managed)
    source = _make_dir(
        tmp_path / "renamed-by-user",
        ("en-ru-uk.tzf.gz", "silero_vad.onnx.gz"),
    )

    info = registry.import_model(str(source), engine="tinyasr", name="My TinyASR Pack")

    assert info.id == "tinyasr-en-ru-uk-custom"
    assert info.model_type == ModelType.TINYASR
    assert info.engine == "tinyasr"
    assert info.provider == "Imported"
    assert info.languages == ["en", "ru", "uk"]
    assert Path(info.path) == source.resolve()
    restored = DefaultModelRegistry(managed).get_model(info.id)
    assert restored is not None
    assert restored.name == "My TinyASR Pack"
    assert restored.is_installed is True
    registry.delete_model(info.id)
    assert source.exists()


@pytest.mark.unit
def test_tinyasr_explicit_custom_id_and_invalid_folders(tmp_path: Path) -> None:
    registry = DefaultModelRegistry(tmp_path / "managed")
    source = _make_dir(tmp_path / "my-pack", ("custom-pack.tzf", "silero_vad.onnx"))
    info = registry.import_model(str(source), engine="tinyasr", model_id="my-open-pack")
    assert info.id == "my-open-pack"
    assert info.languages is None

    missing_vad = _make_dir(tmp_path / "missing-vad", ("pack.tzf",))
    with pytest.raises(ModelError, match=r"silero_vad\.onnx"):
        registry.import_model(str(missing_vad), engine="tinyasr")

    many = _make_dir(
        tmp_path / "many-packs",
        ("en-ru-uk.tzf.gz", "fr-de.tzf.gz", "silero_vad.onnx.gz"),
    )
    with pytest.raises(ModelError, match="contains 2 speech packs"):
        registry.import_model(str(many), engine="tinyasr")


@pytest.mark.unit
def test_gguf_and_voice_imports(tmp_path: Path) -> None:
    registry = DefaultModelRegistry(tmp_path / "managed")
    gguf = tmp_path / "tiny.gguf"
    gguf.write_bytes(b"GGUF" + b"\x00" * 16)
    info = registry.import_model(str(gguf), engine="llama_cpp")
    assert info.engine == "llama_cpp"
    assert info.model_type == ModelType.GGUF
    assert Path(info.path) == gguf.resolve()

    fake = tmp_path / "fake.gguf"
    fake.write_bytes(b"NOPE" + b"\x00" * 16)
    with pytest.raises(ModelError, match="valid GGUF"):
        registry.import_model(str(fake), engine="llama_cpp")

    voice = _make_dir(tmp_path / "voice-pack", ("model_q8f16.onnx", "voices-v1.0.bin"))
    info = registry.import_model(str(voice), engine="voice")
    assert info.model_type == ModelType.VOICE


@pytest.mark.unit
def test_deleting_imported_model_keeps_user_files(tmp_path: Path) -> None:
    managed = tmp_path / "managed"
    registry = DefaultModelRegistry(managed)
    source = _make_dir(tmp_path / "whisper-local", ("config.json", "model.bin"))
    info = registry.import_model(str(source), engine="whisper")

    registry.delete_model(info.id)

    assert source.exists()
    assert registry.get_model(info.id) is None
    restored = DefaultModelRegistry(managed)
    assert restored.get_model(info.id) is None


@pytest.mark.unit
def test_import_route_forwards_engine_metadata(tmp_path: Path) -> None:
    registry = DefaultModelRegistry(tmp_path / "managed")
    previous = None
    try:
        set_model_registry(registry)
        source = _make_dir(tmp_path / "polish", ("config.json", "weights.safetensors"))
        response = import_model(
            ImportModelRequest(
                source_path=str(source),
                engine="correction",
                name="Imported Polish",
            )
        )
        assert response.engine == "correction"
        assert response.name == "Imported Polish"
        assert response.tags == ["imported", "correction"]
    finally:
        set_model_registry(previous)
