"""Unit tests for the TinyASR speech model adapter and worker integration."""

from __future__ import annotations

import gzip
from pathlib import Path

import numpy as np
import pytest

from groundcontrol_phonon_worker.server import WorkerServer
from groundcontrol_tinyasr_worker import _speech
from groundcontrol_tinyasr_worker._native import TinyAsrNativeError
from groundcontrol_tinyasr_worker._speech import TinyAsrSpeechModel, Transcript


class FakeNative:
    version = 10

    def __init__(self) -> None:
        self.loaded_paths: tuple[Path, Path] | None = None
        self.languages_value = ("en", "ru", "uk")
        self.detect_result: tuple[str | None, float] = ("en", 0.85)
        self.file_language_value = "en"
        self.file_language_arg = ""
        self.batches: list[list[dict[str, object]]] = []
        self.para_loaded = False
        self.tinylid_loaded = False
        self.pushed_samples = 0
        self.freed_models: list[int] = []
        self.freed_lids: list[int] = []

    def load_model(self, asr_path: Path, vad_path: Path) -> int:
        self.loaded_paths = (asr_path, vad_path)
        assert asr_path.is_file() and vad_path.is_file()
        return 101

    def set_threads(self, model: int, threads: int) -> None:
        self.threads = threads

    def set_para_file(self, model: int, para_path: Path) -> None:
        assert para_path.is_file()
        self.para_loaded = True

    def languages(self, model: int) -> tuple[str, ...]:
        return self.languages_value

    def tinylid_load(self, data: bytes) -> int:
        assert data == b"lid"
        self.tinylid_loaded = True
        return 202

    def tinylid_set_vad(self, lid: int, vad_bytes: bytes) -> None:
        assert vad_bytes == b"vad"

    def tinylid_detect(
        self, lid: int, audio: np.ndarray, candidates: str
    ) -> tuple[str | None, float]:
        assert candidates == "en,ru,uk"
        return self.detect_result

    def file_new(self, model: int, language: str, beam: int = 4) -> int:
        self.file_language_arg = language
        return 303

    def file_push(self, file_handle: int, audio: np.ndarray) -> None:
        self.pushed_samples += len(audio)

    def file_finish(self, file_handle: int) -> None:
        return None

    def file_next(self, file_handle: int) -> list[dict[str, object]] | None:
        return self.batches.pop(0) if self.batches else None

    def file_language(self, file_handle: int) -> str | None:
        return self.file_language_value

    def file_free(self, file_handle: int) -> None:
        self.file_handle = file_handle

    def free_model(self, model: int) -> None:
        self.freed_models.append(model)

    def tinylid_free(self, lid: int) -> None:
        self.freed_lids.append(lid)


def _fixture_dir(tmp_path: Path, *, compressed: bool = True) -> Path:
    root = tmp_path / "tinyasr-test"
    root.mkdir()
    files = {
        "en-ru-uk.tzf": b"pack",
        "silero_vad.onnx": b"vad",
        "tinylid.bin": b"lid",
        "tinypar.tpar": b"para",
    }
    for name, data in files.items():
        if compressed:
            (root / f"{name}.gz").write_bytes(gzip.compress(data))
        else:
            (root / name).write_bytes(data)
    return root


def test_load_materializes_gzip_and_cleans_temp_files(tmp_path: Path) -> None:
    native = FakeNative()
    model = TinyAsrSpeechModel.load(_fixture_dir(tmp_path), 4, native_factory=lambda: native)
    assert native.threads == 4
    assert native.para_loaded is True
    assert native.tinylid_loaded is True
    assert model.languages == ("en", "ru", "uk")
    assert native.loaded_paths is not None
    assert not native.loaded_paths[0].exists()
    assert model.describe()["runtime"].startswith("TinyASR 10")
    model.close()
    assert native.freed_models == [101]
    assert native.freed_lids == [202]


def test_transcribe_uses_explicit_language_and_joins_words(tmp_path: Path) -> None:
    native = FakeNative()
    native.batches = [
        [
            {"text": "Hello", "start": 0.0, "end": 0.4},
            {"text": ",", "start": 0.4, "end": 0.45, "join": True},
        ],
        [{"text": "world", "start": 0.5, "end": 0.9}],
    ]
    model = TinyAsrSpeechModel.load(_fixture_dir(tmp_path), 2, native_factory=lambda: native)
    result = model.transcribe_array_detailed(np.zeros(1600, dtype=np.float32), language="uk")
    assert native.file_language_arg == "uk"
    assert result.text == "Hello, world"
    assert result.segments[0]["text"] == "Hello,"
    assert result.segments[1]["text"] == "world"
    assert result.words[1]["text"] == ","
    assert native.pushed_samples == 1600


def test_transcribe_auto_language_uses_tinylid_when_confident(tmp_path: Path) -> None:
    native = FakeNative()
    native.detect_result = ("ru", 0.9)
    native.file_language_value = "ru"
    native.batches = [[{"text": "Привет", "start": 0.0, "end": 1.0}]]
    model = TinyAsrSpeechModel.load(_fixture_dir(tmp_path), 2, native_factory=lambda: native)
    result = model.transcribe_array_detailed(np.zeros(1600, dtype=np.float32))
    assert native.file_language_arg == "ru"
    assert result.language == "ru"
    assert result.text == "Привет"


def test_transcribe_auto_language_falls_back_to_first_language(tmp_path: Path) -> None:
    native = FakeNative()
    native.detect_result = ("ru", 0.2)
    model = TinyAsrSpeechModel.load(_fixture_dir(tmp_path), 2, native_factory=lambda: native)
    model.transcribe_array_detailed(np.zeros(1600, dtype=np.float32))
    assert native.file_language_arg == "en"


def test_missing_optional_tinylid_uses_first_language(tmp_path: Path) -> None:
    native = FakeNative()
    root = _fixture_dir(tmp_path, compressed=False)
    (root / "tinylid.bin").unlink()
    model = TinyAsrSpeechModel.load(root, 2, native_factory=lambda: native)
    assert model.describe()["auto_language"] is False
    model.transcribe_array_detailed(np.zeros(1600, dtype=np.float32))
    assert native.file_language_arg == "en"


def test_decompression_limit_rejects_expansion_bomb(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_speech, "_MAX_PACK_BYTES", 2)
    native = FakeNative()
    with pytest.raises(TinyAsrNativeError, match="safety limit"):
        TinyAsrSpeechModel.load(_fixture_dir(tmp_path), 2, native_factory=lambda: native)


def test_worker_server_forwards_language_and_returns_language() -> None:
    class Model:
        supports_language = True

        def transcribe_array_detailed(self, audio, *, language=None):
            return Transcript(
                text=f"lang={language}",
                audio_seconds=0.1,
                segments=(),
                words=(),
                language=language,
            )

        def describe(self):
            return {"runtime": "TinyASR 10", "languages": ["en", "ru"]}

    import io

    from groundcontrol_phonon_worker.protocol import encode_audio, read_frame, write_frame

    request = io.BytesIO()
    write_frame(request, {"op": "load", "model_dir": "/tmp/model", "threads": 2})
    write_frame(
        request,
        {
            "op": "transcribe",
            "request_id": "r1",
            "sample_rate": 16000,
            "samples": 16,
            "language": "ru",
        },
        encode_audio(np.zeros(16, dtype=np.float32)),
    )
    request.seek(0)
    response = io.BytesIO()
    server = WorkerServer(lambda path, threads: Model(), request, response)
    server.serve_forever()
    response.seek(0)
    load, _ = read_frame(response)
    transcribe, _ = read_frame(response)
    assert load["languages"] == ["en", "ru"]
    assert transcribe["text"] == "lang=ru"
    assert transcribe["language"] == "ru"
