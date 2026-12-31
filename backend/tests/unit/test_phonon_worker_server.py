"""Unit tests for the Phonon worker request loop, driven by in-memory pipes and a fake model."""

from __future__ import annotations

import importlib.metadata
import io
import os
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

import numpy as np
import pytest
from loguru import logger

from groundcontrol_phonon_worker import __main__ as worker_main
from groundcontrol_phonon_worker.protocol import (
    PROTOCOL_VERSION,
    encode_audio,
    read_frame,
    write_frame,
)
from groundcontrol_phonon_worker.server import SpeechModelLike, WorkerServer

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from numpy.typing import NDArray

SEGMENTS: list[dict[str, object]] = [{"text": "hello world", "start": 0.0, "end": 1.5}]
WORDS: list[dict[str, object]] = [
    {"text": "hello", "start": 0.1, "end": 0.6},
    {"text": "world", "start": 0.7, "end": 1.4},
]
TRANSCRIPT_TEXT = "hello world"


@dataclass
class FakeTranscript:
    text: str = TRANSCRIPT_TEXT
    audio_seconds: float = 1.0
    segments: Sequence[Mapping[str, object]] = field(default_factory=lambda: list(SEGMENTS))
    words: Sequence[Mapping[str, object]] = field(default_factory=lambda: list(WORDS))
    truncated: bool = False


class FakeModel:
    def __init__(self, transcript: FakeTranscript | None = None) -> None:
        self.transcript = transcript or FakeTranscript()
        self.calls: list[NDArray[np.float32]] = []
        self.error: Exception | None = None
        self.info: Mapping[str, object] = {
            "threads": 6,
            "runtime": "cpu: fake runtime",
            "packed": {"tier": "avx2"},
        }

    def transcribe_array_detailed(self, audio: NDArray[np.float32]) -> FakeTranscript:
        # A library banner: must never reach the protocol stream.
        print("[fermion] decoding", file=sys.stdout)
        self.calls.append(audio)
        if self.error is not None:
            raise self.error
        return self.transcript

    def describe(self) -> Mapping[str, object]:
        return self.info


class FakeLoader:
    def __init__(self, model: FakeModel | None = None) -> None:
        self.model = model or FakeModel()
        self.calls: list[tuple[Path, int]] = []
        self.error: BaseException | None = None

    def __call__(self, model_dir: Path, threads: int) -> SpeechModelLike:
        self.calls.append((model_dir, threads))
        if self.error is not None:
            raise self.error
        return self.model


Request = tuple[dict[str, object], bytes]


def _transcribe_request(samples: int = 160, request_id: str = "r1", **overrides: object) -> Request:
    audio = np.zeros(samples, dtype=np.float32)
    header: dict[str, object] = {
        "op": "transcribe",
        "request_id": request_id,
        "sample_rate": 16000,
        "samples": samples,
    }
    header.update(overrides)
    return header, encode_audio(audio)


def _run(
    requests: Sequence[Request], loader: FakeLoader | None = None, *, raw_tail: bytes = b""
) -> tuple[int, list[dict[str, object]], FakeLoader]:
    loader = loader or FakeLoader()
    inbuf = io.BytesIO()
    for header, payload in requests:
        write_frame(inbuf, header, payload)
    inbuf.write(raw_tail)
    inbuf.seek(0)
    outbuf = io.BytesIO()
    server = WorkerServer(loader, inbuf, outbuf, worker_version="9.9.9", fermion_version="0.2.12")
    code = server.serve_forever()
    outbuf.seek(0)
    responses: list[dict[str, object]] = []
    while True:
        try:
            header, _ = read_frame(outbuf)
        except EOFError:
            break
        responses.append(header)
    return code, responses, loader


LOAD: Request = ({"op": "load", "model_dir": "models/phonon-2", "threads": 4}, b"")
HELLO: Request = ({"op": "hello"}, b"")
SHUTDOWN: Request = ({"op": "shutdown"}, b"")


def _error_of(response: Mapping[str, object]) -> Mapping[str, object]:
    assert response["ok"] is False
    error = response["error"]
    assert isinstance(error, dict)
    return error


def test_hello_reports_versions() -> None:
    code, responses, _ = _run([HELLO])
    assert code == 0
    assert responses == [
        {
            "ok": True,
            "protocol": PROTOCOL_VERSION,
            "worker_version": "9.9.9",
            "fermion_version": "0.2.12",
        }
    ]


def test_load_reports_runtime_facts() -> None:
    code, responses, loader = _run([LOAD])
    assert code == 0
    assert loader.calls == [(Path("models/phonon-2"), 4)]
    response = responses[0]
    assert response["ok"] is True
    assert response["threads"] == 6
    assert response["kernel_tier"] == "avx2"
    assert response["runtime"] == "cpu: fake runtime"
    assert isinstance(response["load_ms"], int)


def test_load_falls_back_when_model_info_is_sparse() -> None:
    loader = FakeLoader()
    loader.model.info = {"threads": True, "packed": "none"}
    _, responses, _ = _run([LOAD], loader)
    assert responses[0]["threads"] == 4
    assert responses[0]["kernel_tier"] == "unknown"
    assert responses[0]["runtime"] == "unknown"


def test_load_defaults_threads_to_zero() -> None:
    loader = FakeLoader()
    _run([({"op": "load", "model_dir": "m"}, b"")], loader)
    assert loader.calls == [(Path("m"), 0)]


@pytest.mark.parametrize(
    "header",
    [
        {"op": "load"},
        {"op": "load", "model_dir": ""},
        {"op": "load", "model_dir": 5},
        {"op": "load", "model_dir": "m", "threads": "4"},
        {"op": "load", "model_dir": "m", "threads": -1},
    ],
)
def test_load_rejects_bad_requests(header: dict[str, object]) -> None:
    code, responses, loader = _run([(header, b"")])
    assert code == 0
    assert _error_of(responses[0])["type"] == "bad_request"
    assert loader.calls == []


def test_transcribe_success() -> None:
    code, responses, loader = _run([LOAD, _transcribe_request(160, "abc")])
    assert code == 0
    response = responses[1]
    assert response["ok"] is True
    assert response["request_id"] == "abc"
    assert response["text"] == TRANSCRIPT_TEXT
    assert response["audio_seconds"] == 1.0
    assert response["segments"] == SEGMENTS
    assert response["words"] == WORDS
    assert response["truncated"] is False
    assert isinstance(response["decode_ms"], int)
    audio = loader.model.calls[0]
    assert audio.dtype == np.float32
    assert audio.shape == (160,)


def test_transcribe_passes_audio_samples_through() -> None:
    audio = np.linspace(-1, 1, 400, dtype=np.float32)
    header: dict[str, object] = {
        "op": "transcribe",
        "request_id": "r",
        "sample_rate": 16000,
        "samples": 400,
    }
    _, _, loader = _run([LOAD, (header, encode_audio(audio))])
    np.testing.assert_array_equal(loader.model.calls[0], audio)


def test_transcribe_maps_truncated_flag() -> None:
    loader = FakeLoader(FakeModel(FakeTranscript(truncated=True)))
    _, responses, _ = _run([LOAD, _transcribe_request()], loader)
    assert responses[1]["truncated"] is True


def test_transcribe_before_load_is_not_loaded() -> None:
    code, responses, loader = _run([_transcribe_request()])
    assert code == 0
    assert _error_of(responses[0])["type"] == "not_loaded"
    assert responses[0]["request_id"] == "r1"
    assert loader.model.calls == []


def test_loader_exception_becomes_error_response_and_server_survives() -> None:
    loader = FakeLoader()
    loader.error = RuntimeError("boom")
    code, responses, _ = _run([LOAD, HELLO], loader)
    assert code == 0
    error = _error_of(responses[0])
    assert error["type"] == "load_failed"
    assert "boom" in str(error["message"])
    assert responses[1]["ok"] is True


def test_loader_system_exit_is_contained() -> None:
    loader = FakeLoader()
    loader.error = SystemExit("not a Phonon-2 model")
    code, responses, _ = _run([LOAD, HELLO], loader)
    assert code == 0
    assert _error_of(responses[0])["type"] == "load_failed"
    assert responses[1]["ok"] is True


def test_failed_reload_drops_the_previous_model() -> None:
    inbuf = io.BytesIO()
    for header, payload in (LOAD, LOAD, _transcribe_request()):
        write_frame(inbuf, header, payload)
    inbuf.seek(0)
    outbuf = io.BytesIO()
    loader = FakeLoader()
    server = WorkerServer(loader, inbuf, outbuf)
    # The second load fails: the first model must not stay reachable.
    original_call = loader.__call__
    state = {"n": 0}

    def flaky(model_dir: Path, threads: int) -> SpeechModelLike:
        state["n"] += 1
        if state["n"] == 2:
            raise RuntimeError("nope")
        return original_call(model_dir, threads)

    server._loader = flaky
    assert server.serve_forever() == 0
    outbuf.seek(0)
    responses = [read_frame(outbuf)[0] for _ in range(3)]
    assert responses[0]["ok"] is True
    assert _error_of(responses[1])["type"] == "load_failed"
    assert _error_of(responses[2])["type"] == "not_loaded"


def test_transcribe_exception_becomes_error_response_and_server_survives() -> None:
    loader = FakeLoader()
    loader.model.error = ValueError("decode broke")
    code, responses, _ = _run([LOAD, _transcribe_request(), HELLO], loader)
    assert code == 0
    error = _error_of(responses[1])
    assert error["type"] == "transcribe_failed"
    assert "decode broke" in str(error["message"])
    assert responses[1]["request_id"] == "r1"
    assert responses[2]["ok"] is True


def test_exception_without_message_reports_type_name() -> None:
    loader = FakeLoader()
    loader.model.error = KeyError()
    _, responses, _ = _run([LOAD, _transcribe_request()], loader)
    assert _error_of(responses[1])["message"] == "KeyError"


@pytest.mark.parametrize(
    "overrides",
    [
        {"request_id": 5},
        {"sample_rate": 44100},
        {"sample_rate": "16000"},
        {"samples": 0},
        {"samples": "160"},
        {"samples": 161},
    ],
)
def test_transcribe_rejects_bad_requests(overrides: dict[str, object]) -> None:
    header, payload = _transcribe_request(160)
    header.update(overrides)
    _, responses, loader = _run([LOAD, (header, payload), HELLO])
    assert _error_of(responses[1])["type"] == "bad_request"
    assert loader.model.calls == []
    assert responses[2]["ok"] is True


def test_transcribe_payload_mismatch_keeps_stream_in_sync() -> None:
    header, payload = _transcribe_request(160)
    header["samples"] = 100
    code, responses, _ = _run([LOAD, (header, payload), HELLO])
    assert code == 0
    assert _error_of(responses[1])["type"] == "bad_request"
    assert responses[2]["ok"] is True


def test_transcribe_malformed_segments_become_error() -> None:
    bad = FakeTranscript(words=[{"text": "x", "start": "soon", "end": 1.0}])
    loader = FakeLoader(FakeModel(bad))
    _, responses, _ = _run([LOAD, _transcribe_request()], loader)
    assert _error_of(responses[1])["type"] == "transcribe_failed"


def test_unknown_op_and_missing_op() -> None:
    code, responses, _ = _run([({"op": "dance"}, b""), ({}, b""), HELLO])
    assert code == 0
    assert _error_of(responses[0])["type"] == "unknown_op"
    assert _error_of(responses[1])["type"] == "unknown_op"
    assert responses[2]["ok"] is True


def test_shutdown_exits_zero_without_reading_further() -> None:
    code, responses, _ = _run([HELLO, SHUTDOWN, HELLO])
    assert code == 0
    assert [r["ok"] for r in responses] == [True, True]
    assert "protocol" not in responses[1]


def test_eof_exits_zero() -> None:
    code, responses, _ = _run([])
    assert code == 0
    assert responses == []


def test_corrupt_stream_reports_protocol_error_and_exits_one() -> None:
    code, responses, _ = _run([HELLO], raw_tail=struct.pack("<I", 10) + b"{bad")
    assert code == 1
    assert responses[0]["ok"] is True
    assert _error_of(responses[1])["type"] == "protocol_error"


def test_library_prints_never_reach_the_protocol_stream(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, responses, _ = _run([LOAD, _transcribe_request(), SHUTDOWN])
    assert code == 0
    assert len(responses) == 3
    assert all(r["ok"] is True for r in responses)
    assert "[fermion] decoding" in capsys.readouterr().out


class _BrokenPipe(io.BytesIO):
    def write(self, data: object) -> int:
        raise BrokenPipeError("parent gone")


def test_broken_response_pipe_exits_one() -> None:
    inbuf = io.BytesIO()
    write_frame(inbuf, {"op": "hello"})
    inbuf.seek(0)
    server = WorkerServer(FakeLoader(), inbuf, _BrokenPipe())
    assert server.serve_forever() == 1


def test_oversize_response_becomes_internal_error() -> None:
    huge = FakeTranscript(text="x" * (1 << 21))
    loader = FakeLoader(FakeModel(huge))
    code, responses, _ = _run([LOAD, _transcribe_request(), HELLO], loader)
    assert code == 0
    assert _error_of(responses[1])["type"] == "internal_error"
    assert responses[2]["ok"] is True


def test_default_worker_version_is_unknown() -> None:
    inbuf = io.BytesIO()
    write_frame(inbuf, {"op": "hello"})
    inbuf.seek(0)
    outbuf = io.BytesIO()
    WorkerServer(FakeLoader(), inbuf, outbuf).serve_forever()
    outbuf.seek(0)
    header, _ = read_frame(outbuf)
    assert header["worker_version"] == "unknown"
    assert header["fermion_version"] is None


# --- __main__ helpers -------------------------------------------------------------------------


def test_claim_protocol_streams_redirects_stdout(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, int]] = []
    fake_file = io.BytesIO()

    def fake_dup(fd: int) -> int:
        calls.append(("dup", fd))
        return 99

    def fake_dup2(src: int, dst: int) -> int:
        calls.append(("dup2", src * 10 + dst))
        return dst

    def fake_fdopen(fd: int, mode: str) -> io.BytesIO:
        calls.append(("fdopen", fd))
        assert mode == "wb"
        return fake_file

    monkeypatch.setattr(os, "dup", fake_dup)
    monkeypatch.setattr(os, "dup2", fake_dup2)
    monkeypatch.setattr(os, "fdopen", fake_fdopen)
    stderr = io.StringIO()
    monkeypatch.setattr(sys, "stderr", stderr)
    monkeypatch.setattr(sys, "stdout", io.StringIO())

    _, outstream = worker_main.claim_protocol_streams()

    assert calls == [("dup", 1), ("fdopen", 99), ("dup2", 21)]
    assert outstream is fake_file
    assert sys.stdout is stderr


@pytest.fixture
def _restore_loguru() -> Iterator[None]:
    """configure_logging drops every handler; put a default one back afterwards."""
    yield
    logger.remove()
    logger.add(sys.stderr)


@pytest.mark.usefixtures("_restore_loguru")
def test_configure_logging_writes_to_stderr_only(capsys: pytest.CaptureFixture[str]) -> None:
    worker_main.configure_logging("debug")
    logger.debug("worker debug line", marker=1)
    captured = capsys.readouterr()
    assert "worker debug line" in captured.err
    assert captured.out == ""


@pytest.mark.usefixtures("_restore_loguru")
def test_configure_logging_rejects_unknown_level(capsys: pytest.CaptureFixture[str]) -> None:
    worker_main.configure_logging("loud")
    logger.info("still works")
    err = capsys.readouterr().err
    assert "Unknown worker log level" in err
    assert "still works" in err


def test_worker_version_falls_back_when_not_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(name: str) -> str:
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", missing)
    assert worker_main.worker_version() == "unknown"
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "1.2.3")
    assert worker_main.worker_version() == "1.2.3"


def test_import_fermion_returns_none_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(name: str) -> ModuleType:
        raise ImportError(name)

    monkeypatch.setattr(worker_main.importlib, "import_module", fail)
    assert worker_main.import_fermion() is None


def test_import_fermion_returns_module(monkeypatch: pytest.MonkeyPatch) -> None:
    module = ModuleType("fermion")
    monkeypatch.setattr(worker_main.importlib, "import_module", lambda name: module)
    assert worker_main.import_fermion() is module


def test_fermion_loader_sets_threads_and_loads(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    module = ModuleType("fermion")
    model = FakeModel()

    def load_speech(path: str) -> FakeModel:
        seen.append(path)
        return model

    setattr(module, "load_speech", load_speech)  # noqa: B010
    monkeypatch.setenv(worker_main.THREADS_ENV, "1")

    loader = worker_main.make_fermion_loader(module)
    assert loader(Path("some/dir"), 3) is model
    assert os.environ[worker_main.THREADS_ENV] == "3"
    assert seen == [str(Path("some/dir"))]


def test_fermion_loader_installs_tdt_shape_compatibility(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = ModuleType("fermion")
    model = FakeModel()
    setattr(module, "load_speech", lambda path: model)  # noqa: B010
    seen: list[object] = []
    from groundcontrol_phonon_worker import mlx_runtime

    monkeypatch.setattr(
        mlx_runtime,
        "install_fast_tdt_compat",
        lambda speech: seen.append(speech) or True,
    )

    assert worker_main.make_fermion_loader(module)(Path("some/dir"), 0) is model
    assert seen == [model]


def test_fermion_loader_aliases_custom_named_phonon_one_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from groundcontrol.models import _phonon_profiles

    source = tmp_path / "renamed-by-user"
    source.mkdir()
    for name, size in (
        ("config.json", 5_753),
        ("model.safetensors.index.json", 100),
        ("packed_manifest.json", 48_883),
        ("model-00001.safetensors", 326_620_439),
    ):
        with (source / name).open("wb") as handle:
            handle.truncate(size)
    monkeypatch.setattr(_phonon_profiles.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))

    seen: list[str] = []
    module = ModuleType("fermion")
    model = FakeModel()

    def load_speech(path: str) -> FakeModel:
        seen.append(path)
        return model

    setattr(module, "load_speech", load_speech)  # noqa: B010
    loader = worker_main.make_fermion_loader(module)

    assert loader(source, 0) is model
    assert Path(seen[0]).name == "model_v18_mlx_hybrid4_quint5"
    assert Path(seen[0]).resolve() == source.resolve()


def test_fermion_loader_keeps_env_threads_when_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    module = ModuleType("fermion")
    setattr(module, "load_speech", lambda path: FakeModel())  # noqa: B010
    monkeypatch.setenv(worker_main.THREADS_ENV, "8")
    worker_main.make_fermion_loader(module)(Path("d"), 0)
    assert os.environ[worker_main.THREADS_ENV] == "8"


def test_fermion_loader_without_fermion_raises() -> None:
    with pytest.raises(RuntimeError, match="fermion"):
        worker_main.make_fermion_loader(None)(Path("d"), 0)


def test_main_answers_hello_over_claimed_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    inbuf = io.BytesIO()
    write_frame(inbuf, {"op": "hello"})
    inbuf.seek(0)
    outbuf = io.BytesIO()
    module = ModuleType("fermion")
    setattr(module, "__version__", "0.0.1")  # noqa: B010
    monkeypatch.setattr(worker_main, "claim_protocol_streams", lambda: (inbuf, outbuf))
    monkeypatch.setattr(worker_main, "import_fermion", lambda: module)
    monkeypatch.setattr(worker_main, "configure_logging", lambda level: None)

    assert worker_main.main() == 0

    outbuf.seek(0)
    header, _ = read_frame(outbuf)
    assert header["ok"] is True
    assert header["fermion_version"] == "0.0.1"
    assert header["protocol"] == PROTOCOL_VERSION


def test_polish_rejects_malformed_request() -> None:
    code, responses, _ = _run(
        [
            (
                {
                    "op": "polish",
                    "model_dir": "",
                    "messages": [],
                    "max_tokens": 32,
                    "temperature": 0.0,
                },
                b"",
            )
        ]
    )
    assert code == 0
    assert _error_of(responses[0])["type"] == "bad_request"


def test_polish_returns_generated_text(monkeypatch: pytest.MonkeyPatch) -> None:
    from groundcontrol_phonon_worker import mlx_polish

    class FakePolisher:
        def __init__(self, model_dir: Path) -> None:
            self.model_dir = model_dir

        def generate(
            self, messages: list[dict[str, str]], *, max_tokens: int, temperature: float
        ) -> tuple[str, int, int]:
            assert messages == [{"role": "user", "content": "hi"}]
            assert max_tokens == 32
            assert temperature == 0.0
            return " Cleaned. ", 123, 45

    monkeypatch.setattr(mlx_polish, "MlxPolisher", FakePolisher)
    code, responses, _ = _run(
        [
            (
                {
                    "op": "polish",
                    "model_dir": "/tmp/model",
                    "messages": [{"role": "user", "content": "hi"}],
                    "max_tokens": 32,
                    "temperature": 0.0,
                },
                b"",
            )
        ]
    )
    assert code == 0
    assert responses == [{"ok": True, "text": " Cleaned. ", "latency_ms": 123, "load_ms": 45}]
