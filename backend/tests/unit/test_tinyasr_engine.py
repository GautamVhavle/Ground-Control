"""Unit tests for the TinyASR speech engine client and worker resolution."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

import numpy as np
import pytest

from groundcontrol.models._registry import DefaultModelRegistry
from groundcontrol.speech import SpeechError
from groundcontrol.speech._tinyasr import (
    TinyAsrEngine,
    build_tinyasr_worker_env,
    default_tinyasr_threads,
)
from groundcontrol.system import paths
from groundcontrol_tinyasr_worker._native import ENV_NATIVE_LIBRARY

if TYPE_CHECKING:
    from collections.abc import Mapping


class FakeTransport:
    def __init__(self) -> None:
        self.requests: list[dict[str, object]] = []
        self.pid = 777

    @property
    def is_alive(self) -> bool:
        return True

    def start(self) -> None:
        return None

    def request(
        self, header: Mapping[str, object], _payload: bytes, _timeout: float
    ) -> tuple[dict[str, object], bytes]:
        self.requests.append(dict(header))
        op = header["op"]
        if op == "hello":
            return {"ok": True, "protocol": 1, "worker_version": "1.8.0"}, b""
        if op == "load":
            return {
                "ok": True,
                "load_ms": 200,
                "threads": 4,
                "kernel_tier": "unknown",
                "runtime": "TinyASR 10 (Rust SIMD CPU)",
                "languages": ["en", "ru", "uk"],
            }, b""
        if op == "transcribe":
            language = str(header.get("language", "en"))
            return {
                "ok": True,
                "request_id": header["request_id"],
                "text": f"text-{language}",
                "decode_ms": 50,
                "audio_seconds": 1.0,
                "segments": [{"text": f"text-{language}", "start": 0.0, "end": 0.5}],
                "words": [{"text": f"text-{language}", "start": 0.0, "end": 0.5}],
                "language": language,
                "truncated": False,
            }, b""
        if op == "shutdown":
            return {"ok": True}, b""
        return {"ok": False, "error": {"type": "bad_request", "message": op}}, b""

    def stop(self) -> int:
        return 0


def _engine(tmp_path: Path) -> tuple[TinyAsrEngine, FakeTransport, DefaultModelRegistry]:
    model_dir = tmp_path / "models" / "tinyasr-en-ru-uk"
    model_dir.mkdir(parents=True)
    registry = DefaultModelRegistry(tmp_path / "models")
    transport = FakeTransport()
    engine = TinyAsrEngine(lambda: transport, lambda _model_id: model_dir, 4)
    return engine, transport, registry


def test_tinyasr_engine_loads_describes_and_transcribes(tmp_path: Path) -> None:
    engine, transport, registry = _engine(tmp_path)
    with patch("groundcontrol.speech._phonon.get_model_registry", return_value=registry):
        engine.load("tinyasr-en-ru-uk")
        assert engine.languages() == ["en", "ru", "uk"]
        metadata = engine.metadata()
        assert metadata.engine == "tinyasr"
        assert metadata.device == "cpu"
        assert metadata.compute_type == "int4-simd"
        assert metadata.supported_languages == ["en", "ru", "uk"]
        result = engine.transcribe(np.zeros(1600, dtype=np.float32), 16_000, language="ru")
        assert result.engine == "tinyasr"
        assert result.language == "ru"
        assert result.text == "text-ru"
        assert transport.requests[-1]["language"] == "ru"
        engine.unload()


def test_tinyasr_engine_rejects_other_engines_and_non_cpu_device(tmp_path: Path) -> None:
    engine, _transport, registry = _engine(tmp_path)
    with patch("groundcontrol.speech._phonon.get_model_registry", return_value=registry):
        with pytest.raises(SpeechError, match="only supports TinyASR models"):
            engine.load("phonon-2")
        with pytest.raises(SpeechError, match="runs on the CPU only"):
            engine.load("tinyasr-en-ru-uk", "cuda")
    assert engine.polish([], model_dir="/tmp") is None


def test_default_threads_and_worker_environment(tmp_path: Path) -> None:
    assert 1 <= default_tinyasr_threads() <= 8
    library = tmp_path / "libtinyasr.dylib"
    env = build_tinyasr_worker_env(library_path=library, base_env={"A": "1"})
    assert env["A"] == "1"
    assert env[ENV_NATIVE_LIBRARY] == str(library)
    assert env["PYTHONIOENCODING"] == "utf-8"


def test_paths_resolve_tinyasr_runtime_and_worker(tmp_path: Path, monkeypatch) -> None:
    library = tmp_path / "libtinyasr.dylib"
    library.write_bytes(b"dylib")
    monkeypatch.setenv(ENV_NATIVE_LIBRARY, str(library))
    monkeypatch.setattr(paths, "_is_macos", lambda: True)
    monkeypatch.setattr(paths, "is_frozen", lambda: False)
    assert paths.resolve_tinyasr_native_library() == library

    repo = tmp_path / "repo"
    python = repo / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_bytes(b"python")
    native = repo / "native" / "tinyasr" / "target" / "release" / "libtinyasr.dylib"
    native.parent.mkdir(parents=True)
    native.write_bytes(b"native")
    monkeypatch.delenv(ENV_NATIVE_LIBRARY)
    monkeypatch.setattr(paths, "_repo_root", lambda: repo)
    assert paths.resolve_tinyasr_worker_command() == [
        str(python),
        "-m",
        "groundcontrol_tinyasr_worker",
    ]

    monkeypatch.setattr(paths, "is_frozen", lambda: True)
    worker = tmp_path / "Resources" / "tinyasr-worker" / paths.TINYASR_WORKER_EXE_NAME
    worker.parent.mkdir(parents=True)
    worker.write_bytes(b"exe")
    monkeypatch.setattr(paths, "_find_frozen_worker", lambda _dir, _exe: worker)
    assert paths.resolve_tinyasr_worker_command() == [str(worker)]
