"""Unit tests for PhononEngine and SubprocessWorkerTransport (no real subprocess)."""

from __future__ import annotations

import contextlib
import os
import subprocess
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Any, BinaryIO, cast

import numpy as np
import pytest
from loguru import logger

from groundcontrol.models import (
    DEFAULT_SPEECH_MODEL_ID,
    ENGINE_PHONON,
    PHONON_DISPLAY_NAME,
    PHONON_MODEL_ID,
    get_catalog_entry,
)
from groundcontrol.speech import SpeechEngine, SpeechError
from groundcontrol.speech import _phonon as phonon
from groundcontrol.speech._phonon import (
    PhononEngine,
    SubprocessWorkerTransport,
    WorkerTransport,
    build_worker_env,
    default_phonon_threads,
)
from groundcontrol.speech._types import PhononUnavailableError, WorkerCrashedError
from groundcontrol_phonon_worker.protocol import (
    PROTOCOL_VERSION,
    ProtocolError,
    read_frame,
    write_frame,
)

if TYPE_CHECKING:
    from pathlib import Path

    from numpy.typing import NDArray

Reply = dict[str, object] | Exception

ENGINE_IDENTITY = (PHONON_MODEL_ID, ENGINE_PHONON, PHONON_DISPLAY_NAME)

HELLO_OK: dict[str, object] = {
    "ok": True,
    "protocol": PROTOCOL_VERSION,
    "worker_version": "1",
    "fermion_version": "0.2.12",
}
LOAD_OK: dict[str, object] = {
    "ok": True,
    "load_ms": 4321,
    "threads": 6,
    "kernel_tier": "avx2",
    "runtime": "torch",
}


def _transcribe_ok(request_id: str, **overrides: object) -> dict[str, object]:
    response: dict[str, object] = {
        "ok": True,
        "request_id": request_id,
        "text": " Please send the report. ",
        "decode_ms": 120,
        "audio_seconds": 5.0,
        "segments": [
            {"text": "Please send", "start": 0.0, "end": 1.0},
            {"text": " the report.", "start": 1.0, "end": 2.0},
        ],
        "words": [
            {"text": "Please", "start": 0.0, "end": 0.4},
            {"text": "send", "start": 0.4, "end": 0.8},
            {"text": " ", "start": 0.8, "end": 0.9},
        ],
        "truncated": False,
    }
    response.update(overrides)
    return response


class FakeTransport:
    """Scripted transport: ``handler(header)`` returns the reply or an exception to raise.

    The silent warm-up request that follows a load is answered with a normal reply, so scripts
    only see real requests; pass ``answer_warm_up=False`` to script the warm-up itself.
    """

    def __init__(
        self,
        handler: Callable[[Mapping[str, object]], Reply] | None = None,
        *,
        start_error: Exception | None = None,
        exit_code: int | None = 0,
        answer_warm_up: bool = True,
    ) -> None:
        self.handler = handler or self._default_handler
        self.start_error = start_error
        self.exit_code = exit_code
        self.answer_warm_up = answer_warm_up
        self.requests: list[tuple[dict[str, object], bytes, float]] = []
        self.started = False
        self.stop_calls = 0
        self._alive = False

    @staticmethod
    def _default_handler(header: Mapping[str, object]) -> Reply:
        op = header["op"]
        if op == "hello":
            return dict(HELLO_OK)
        if op == "load":
            return dict(LOAD_OK)
        if op == "transcribe":
            return _transcribe_ok(str(header["request_id"]))
        return {"ok": True}

    @property
    def is_alive(self) -> bool:
        return self._alive

    @property
    def pid(self) -> int | None:
        return 777 if self.started else None

    def start(self) -> None:
        if self.start_error is not None:
            raise self.start_error
        self.started = True
        self._alive = True

    def request(
        self, header: Mapping[str, object], payload: bytes, timeout: float
    ) -> tuple[dict[str, object], bytes]:
        self.requests.append((dict(header), payload, timeout))
        is_warm_up = header.get("op") == "transcribe" and not any(payload)
        reply = (
            self._default_handler(header)
            if is_warm_up and self.answer_warm_up
            else self.handler(header)
        )
        if isinstance(reply, Exception):
            self._alive = False
            raise reply
        return reply, b""

    def stop(self) -> int | None:
        self.stop_calls += 1
        self._alive = False
        return self.exit_code

    def ops(self) -> list[object]:
        return [header["op"] for header, _, _ in self.requests]


class Harness:
    """Engine plus the transports its factory has handed out."""

    def __init__(self, tmp_path: Path, *scripts: FakeTransport) -> None:
        self.model_dir = tmp_path / "phonon-2"
        self.model_dir.mkdir()
        self.transports: list[FakeTransport] = list(scripts)
        self.created: list[FakeTransport] = []
        self.resolved: list[str] = []
        self.engine = PhononEngine(self._factory, self._resolve, threads=6)

    def _factory(self) -> WorkerTransport:
        transport = self.transports.pop(0) if self.transports else FakeTransport()
        self.created.append(transport)
        return transport

    def _resolve(self, model_id: str) -> Path | None:
        self.resolved.append(model_id)
        return self.model_dir


@pytest.fixture
def log_records() -> Iterator[list[str]]:
    records: list[str] = []
    handler_id = logger.add(lambda m: records.append(m.record["message"]), level="DEBUG")
    try:
        yield records
    finally:
        logger.remove(handler_id)


def _audio(seconds: float = 1.0, rate: int = 16_000) -> NDArray[np.float32]:
    t = np.arange(int(seconds * rate), dtype=np.float32) / rate
    return (0.1 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def _crash(_: Mapping[str, object]) -> Reply:
    return WorkerCrashedError("worker died")


def _crash_on_transcribe(header: Mapping[str, object]) -> Reply:
    if header["op"] == "transcribe":
        return WorkerCrashedError("worker died")
    return FakeTransport._default_handler(header)  # pyright: ignore[reportPrivateUsage]


# ---------------------------------------------------------------------------
# Environment and threads
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_build_worker_env_sets_fermion_settings_over_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(phonon, "_default_phonon_device", lambda: "cpu")
    base = {"PATH": "x", "FERMION_DEVICE": "cuda", "HF_HUB_OFFLINE": "0"}

    env = build_worker_env(threads=6, cache_dir=tmp_path / "fermion", base_env=base)

    assert env["PATH"] == "x"
    assert env["FERMION_DEVICE"] == "cpu"
    assert env["FERMION_CPU_THREADS"] == "6"
    assert env["FERMION_CACHE_DIR"] == str(tmp_path / "fermion")
    assert env["FERMION_P2_PLANE_CACHE"] == "0"
    assert env["HF_HUB_OFFLINE"] == "1"
    assert env["PYTHONIOENCODING"] == "utf-8"
    assert base["FERMION_DEVICE"] == "cuda"


@pytest.mark.unit
def test_build_worker_env_uses_mlx_and_disables_broken_fast_decoder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(phonon, "_default_phonon_device", lambda: "mlx")

    env = build_worker_env(threads=6, cache_dir=tmp_path / "fermion", base_env={})

    assert env["FERMION_DEVICE"] == "mlx"
    assert env["FERMION_P2_FAST"] == ""


@pytest.mark.unit
def test_build_worker_env_defaults_to_process_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GROUNDCONTROL_TEST_MARKER", "present")

    env = build_worker_env(threads=2, cache_dir=tmp_path)

    assert env["GROUNDCONTROL_TEST_MARKER"] == "present"


@pytest.mark.unit
@pytest.mark.parametrize(("cores", "expected"), [(8, 8), (64, 16), (None, 4)])
def test_default_phonon_threads(
    monkeypatch: pytest.MonkeyPatch, cores: int | None, expected: int
) -> None:
    monkeypatch.setattr(phonon.psutil, "cpu_count", lambda logical=True: cores)

    assert default_phonon_threads() == expected


# ---------------------------------------------------------------------------
# Engine: load
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_engine_satisfies_speech_engine_protocol(tmp_path: Path) -> None:
    engine: SpeechEngine = Harness(tmp_path).engine

    assert isinstance(engine, SpeechEngine)


@pytest.mark.unit
def test_load_runs_hello_then_load_and_stores_runtime_facts(
    tmp_path: Path, log_records: list[str]
) -> None:
    transport = FakeTransport()
    h = Harness(tmp_path, transport)

    h.engine.load("phonon-2")

    assert transport.ops() == ["hello", "load", "transcribe"]
    load_header = transport.requests[1][0]
    assert load_header == {"op": "load", "model_dir": str(h.model_dir), "threads": 6}
    assert h.resolved == ["phonon-2"]
    assert h.engine.is_loaded()
    assert not h.engine.is_loading
    assert (h.engine.load_ms, h.engine.threads, h.engine.kernel_tier) == (4321, 6, "avx2")
    assert "Phonon worker started (pid 777, threads 6)" in log_records


@pytest.mark.unit
def test_metadata_and_languages(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    h.engine.load()

    meta = h.engine.metadata()
    default_entry = get_catalog_entry(DEFAULT_SPEECH_MODEL_ID)
    assert default_entry is not None

    assert meta.threads == 6
    assert (meta.model_size, meta.device, meta.compute_type) == (
        DEFAULT_SPEECH_MODEL_ID,
        "cpu",
        "int6-packed",
    )
    assert meta.supported_languages == ["en"]
    assert h.engine.languages() == ["en"]
    assert (meta.model_id, meta.engine, meta.display_name) == (
        DEFAULT_SPEECH_MODEL_ID,
        ENGINE_PHONON,
        default_entry.name,
    )


@pytest.mark.unit
def test_multilingual_phonon_reports_all_catalog_languages(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    h.engine.load("phonon-2.5-multilingual")

    meta = h.engine.metadata()

    assert len(meta.supported_languages) == 25
    assert {"en", "es", "fr", "de", "el"} <= set(meta.supported_languages)
    assert h.engine.languages() == meta.supported_languages


@pytest.mark.unit
def test_metadata_reports_mlx_runtime(tmp_path: Path) -> None:
    mlx_load = dict(LOAD_OK, runtime="mlx-audio parakeet graph; packed encoder weights")
    h = Harness(
        tmp_path,
        FakeTransport(
            lambda hdr: mlx_load if hdr["op"] == "load" else FakeTransport._default_handler(hdr)
        ),
    )

    h.engine.load()

    meta = h.engine.metadata()
    assert (meta.device, meta.compute_type) == ("metal", "bf16")


@pytest.mark.unit
def test_load_accepts_explicit_cpu_device(tmp_path: Path) -> None:
    h = Harness(tmp_path)

    h.engine.load("phonon-2", "cpu")

    assert h.engine.is_loaded()


@pytest.mark.unit
def test_load_rejects_cuda_without_spawning(tmp_path: Path) -> None:
    h = Harness(tmp_path)

    with pytest.raises(SpeechError, match="CPU only"):
        h.engine.load("phonon-2", "cuda")

    assert h.created == []
    assert not h.engine.is_loaded()


@pytest.mark.unit
def test_load_rejects_other_model_ids(tmp_path: Path) -> None:
    h = Harness(tmp_path)

    with pytest.raises(SpeechError, match="only supports Phonon models"):
        h.engine.load("base")
    with pytest.raises(SpeechError, match="only supports Phonon models"):
        h.engine.load("whisper-small")

    assert h.created == []


@pytest.mark.unit
@pytest.mark.parametrize("missing", ["none", "not_a_dir"])
def test_load_requires_existing_model_directory(tmp_path: Path, missing: str) -> None:
    h = Harness(tmp_path)
    ghost = tmp_path / "ghost"
    h.engine = PhononEngine(
        h._factory,  # pyright: ignore[reportPrivateUsage]
        lambda _: None if missing == "none" else ghost,
        threads=2,
    )

    with pytest.raises(PhononUnavailableError, match="model files were not found"):
        h.engine.load()

    assert h.created == []


@pytest.mark.unit
def test_load_raises_when_worker_cannot_start(tmp_path: Path) -> None:
    h = Harness(tmp_path, FakeTransport(start_error=PhononUnavailableError("no exe")))

    with pytest.raises(PhononUnavailableError, match="no exe"):
        h.engine.load()

    assert not h.engine.is_loaded()
    assert not h.engine.is_loading


@pytest.mark.unit
def test_load_stops_worker_on_protocol_mismatch(tmp_path: Path) -> None:
    transport = FakeTransport(lambda _: {**HELLO_OK, "protocol": 99}, exit_code=1)
    h = Harness(tmp_path, transport)

    with pytest.raises(PhononUnavailableError, match="protocol"):
        h.engine.load()

    assert transport.stop_calls == 1
    assert not h.engine.is_loaded()


@pytest.mark.unit
def test_load_stops_worker_when_hello_is_rejected(tmp_path: Path) -> None:
    transport = FakeTransport(
        lambda _: {"ok": False, "error": {"type": "internal_error", "message": "boom"}}
    )
    h = Harness(tmp_path, transport)

    with pytest.raises(PhononUnavailableError, match="boom"):
        h.engine.load()

    assert transport.stop_calls == 1


@pytest.mark.unit
def test_load_failure_response_becomes_unavailable_error(tmp_path: Path) -> None:
    def handler(header: Mapping[str, object]) -> Reply:
        if header["op"] == "load":
            return {"ok": False, "error": {"type": "load_failed", "message": "bad weights"}}
        return dict(HELLO_OK)

    transport = FakeTransport(handler)
    h = Harness(tmp_path, transport)

    with pytest.raises(PhononUnavailableError, match="bad weights"):
        h.engine.load()

    assert transport.stop_calls == 1
    assert not h.engine.is_loaded()


@pytest.mark.unit
def test_load_failure_without_error_detail_uses_generic_message(tmp_path: Path) -> None:
    def handler(header: Mapping[str, object]) -> Reply:
        return dict(HELLO_OK) if header["op"] == "hello" else {"ok": False, "error": "nope"}

    h = Harness(tmp_path, FakeTransport(handler))

    with pytest.raises(PhononUnavailableError, match="unknown error"):
        h.engine.load()


@pytest.mark.unit
def test_load_crash_during_load_propagates_and_reaps(tmp_path: Path) -> None:
    transport = FakeTransport(_crash)
    h = Harness(tmp_path, transport)

    with pytest.raises(WorkerCrashedError):
        h.engine.load()

    assert transport.stop_calls == 1


@pytest.mark.unit
def test_load_rejects_malformed_load_response(tmp_path: Path) -> None:
    def handler(header: Mapping[str, object]) -> Reply:
        if header["op"] == "load":
            return {**LOAD_OK, "load_ms": "fast"}
        return dict(HELLO_OK)

    h = Harness(tmp_path, FakeTransport(handler))

    with pytest.raises(WorkerCrashedError, match="load_ms"):
        h.engine.load()


@pytest.mark.unit
def test_load_rejects_concurrent_load(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    inner: list[Exception] = []

    def handler(header: Mapping[str, object]) -> Reply:
        if header["op"] == "load":
            try:
                h.engine.load()
            except SpeechError as exc:
                inner.append(exc)
        return FakeTransport._default_handler(header)  # pyright: ignore[reportPrivateUsage]

    h.transports.append(FakeTransport(handler))

    h.engine.load()

    assert len(inner) == 1
    assert "already in progress" in str(inner[0])


@pytest.mark.unit
def test_load_warms_up_with_typical_dictation_shape_at_16khz(
    tmp_path: Path, log_records: list[str]
) -> None:
    transport = FakeTransport()
    h = Harness(tmp_path, transport)

    h.engine.load()

    header, payload, _ = transport.requests[-1]
    assert header["op"] == "transcribe"
    assert (header["sample_rate"], header["samples"]) == (16_000, 80_000)
    assert payload == bytes(80_000 * 4)
    assert "Phonon-2 warm-up complete" in log_records
    assert h.engine.is_loaded()


@pytest.mark.unit
def test_warm_up_crash_is_swallowed_and_the_next_request_restarts_the_worker(
    tmp_path: Path, log_records: list[str]
) -> None:
    crashing = FakeTransport(_crash_on_transcribe, answer_warm_up=False)
    replacement = FakeTransport()
    h = Harness(tmp_path, crashing, replacement)

    h.engine.load()

    assert h.engine.is_loaded()
    assert h.engine.error is None
    assert crashing.stop_calls == 1
    assert "Phonon-2 warm-up inference failed; continuing" in log_records
    assert h.engine.transcribe(_audio(), 16_000).text == "Please send the report."
    assert h.engine.error is None


@pytest.mark.unit
def test_warm_up_error_response_is_swallowed(tmp_path: Path, log_records: list[str]) -> None:
    def handler(header: Mapping[str, object]) -> Reply:
        if header["op"] == "transcribe":
            return {"ok": False, "error": {"type": "transcribe_failed", "message": "oom"}}
        return FakeTransport._default_handler(header)  # pyright: ignore[reportPrivateUsage]

    transport = FakeTransport(handler, answer_warm_up=False)
    h = Harness(tmp_path, transport)

    h.engine.load()

    assert h.engine.is_loaded()
    assert transport.stop_calls == 0
    assert "Phonon-2 warm-up inference failed; continuing" in log_records


@pytest.mark.unit
def test_reload_replaces_previous_worker(tmp_path: Path) -> None:
    first, second = FakeTransport(), FakeTransport()
    h = Harness(tmp_path, first, second)
    h.engine.load()

    h.engine.load()

    assert first.ops() == ["hello", "load", "transcribe", "shutdown"]
    assert first.stop_calls == 1
    assert second.ops() == ["hello", "load", "transcribe"]


# ---------------------------------------------------------------------------
# Engine: transcribe
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_transcribe_requires_loaded_model(tmp_path: Path) -> None:
    h = Harness(tmp_path)

    with pytest.raises(SpeechError, match="not loaded"):
        h.engine.transcribe(_audio(), 16_000)

    with pytest.raises(SpeechError, match="not loaded"):
        h.engine.metadata()
    with pytest.raises(SpeechError, match="not loaded"):
        h.engine.benchmark(_audio(), 16_000)


@pytest.mark.unit
def test_transcribe_maps_response_and_sends_float32_payload(tmp_path: Path) -> None:
    transport = FakeTransport()
    h = Harness(tmp_path, transport)
    h.engine.load()
    audio = _audio(5.0)

    result = h.engine.transcribe(audio, 16_000, language="de")

    header, payload, timeout = transport.requests[-1]
    assert header["op"] == "transcribe"
    assert header["sample_rate"] == 16_000
    assert header["samples"] == len(audio)
    assert isinstance(header["request_id"], str)
    assert payload == audio.astype("<f4").tobytes()
    assert timeout == 30.0
    assert result.text == "Please send the report."
    assert result.language == "en"
    assert (result.model_id, result.engine) == (DEFAULT_SPEECH_MODEL_ID, ENGINE_PHONON)
    assert result.duration_seconds == pytest.approx(5.0)
    assert result.latency_seconds >= 0.0
    assert [(w.word, w.start, w.end, w.probability) for w in result.word_timestamps] == [
        ("Please", 0.0, 0.4, 1.0),
        ("send", 0.4, 0.8, 1.0),
    ]


@pytest.mark.unit
def test_transcribe_latency_is_measured_around_the_request(tmp_path: Path) -> None:
    def slow(header: Mapping[str, object]) -> Reply:
        if header["op"] == "transcribe":
            time.sleep(0.05)
        return FakeTransport._default_handler(header)  # pyright: ignore[reportPrivateUsage]

    h = Harness(tmp_path, FakeTransport(slow))
    h.engine.load()

    result = h.engine.transcribe(_audio(), 16_000)

    assert result.latency_seconds >= 0.05


@pytest.mark.unit
def test_transcribe_resamples_other_rates_to_16khz(tmp_path: Path) -> None:
    transport = FakeTransport()
    h = Harness(tmp_path, transport)
    h.engine.load()

    result = h.engine.transcribe(_audio(0.5, 48_000), 48_000)

    header, payload, _ = transport.requests[-1]
    assert header["sample_rate"] == 16_000
    assert header["samples"] == pytest.approx(8_000, abs=2)
    assert len(payload) == cast("int", header["samples"]) * 4
    assert result.duration_seconds == pytest.approx(0.5, abs=0.001)


@pytest.mark.unit
def test_transcribe_timeout_scales_with_audio_length(tmp_path: Path) -> None:
    transport = FakeTransport()
    h = Harness(tmp_path, transport)
    h.engine.load()

    h.engine.transcribe(_audio(20.0), 16_000)

    assert transport.requests[-1][2] == pytest.approx(60.0)


@pytest.mark.unit
def test_request_ids_are_unique(tmp_path: Path) -> None:
    transport = FakeTransport()
    h = Harness(tmp_path, transport)
    h.engine.load()

    h.engine.transcribe(_audio(), 16_000)
    h.engine.transcribe(_audio(), 16_000)

    ids = [header["request_id"] for header, _, _ in transport.requests[-2:]]
    assert ids[0] != ids[1]


@pytest.mark.unit
def test_worker_error_response_raises_speech_error_without_restart(tmp_path: Path) -> None:
    def handler(header: Mapping[str, object]) -> Reply:
        if header["op"] == "transcribe":
            return {"ok": False, "error": {"type": "transcribe_failed", "message": "oom"}}
        return FakeTransport._default_handler(header)  # pyright: ignore[reportPrivateUsage]

    transport = FakeTransport(handler)
    h = Harness(tmp_path, transport)
    h.engine.load()

    with pytest.raises(SpeechError, match="oom") as excinfo:
        h.engine.transcribe(_audio(), 16_000)

    assert not isinstance(excinfo.value, WorkerCrashedError)
    assert transport.stop_calls == 0
    assert h.engine.is_loaded()


@pytest.mark.unit
@pytest.mark.parametrize(
    "overrides",
    [{"text": 5}, {"words": "x"}, {"words": [3]}, {"segments": [{"text": "a", "start": "0"}]}],
)
def test_malformed_response_is_treated_as_crash(
    tmp_path: Path, overrides: dict[str, object]
) -> None:
    def handler(header: Mapping[str, object]) -> Reply:
        if header["op"] == "transcribe":
            return _transcribe_ok(str(header["request_id"]), **overrides)
        return FakeTransport._default_handler(header)  # pyright: ignore[reportPrivateUsage]

    h = Harness(tmp_path, FakeTransport(handler))
    h.engine.load()

    with pytest.raises(WorkerCrashedError, match="malformed"):
        h.engine.transcribe(_audio(), 16_000)


@pytest.mark.unit
def test_mismatched_request_id_is_treated_as_crash(tmp_path: Path) -> None:
    def handler(header: Mapping[str, object]) -> Reply:
        if header["op"] == "transcribe":
            return _transcribe_ok("stale")
        return FakeTransport._default_handler(header)  # pyright: ignore[reportPrivateUsage]

    transport = FakeTransport(handler)
    h = Harness(tmp_path, transport)
    h.engine.load()

    with pytest.raises(WorkerCrashedError, match="different request"):
        h.engine.transcribe(_audio(), 16_000)

    assert transport.stop_calls == 1


# ---------------------------------------------------------------------------
# Engine: streaming and benchmark
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_streaming_invokes_on_segment_once_per_segment(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    h.engine.load()
    seen: list[str] = []

    result = h.engine.transcribe_streaming(_audio(), 16_000, on_segment=seen.append)

    assert seen == ["Please send", "the report."]
    assert result.text == "Please send the report."


@pytest.mark.unit
def test_streaming_survives_a_raising_callback(tmp_path: Path) -> None:
    h = Harness(tmp_path)
    h.engine.load()
    calls: list[str] = []

    def callback(text: str) -> None:
        calls.append(text)
        raise RuntimeError("ui exploded")

    result = h.engine.transcribe_streaming(_audio(), 16_000, on_segment=callback)

    assert len(calls) == 2
    assert result.text


@pytest.mark.unit
def test_benchmark_returns_mean_latency_over_three_runs(tmp_path: Path) -> None:
    transport = FakeTransport()
    h = Harness(tmp_path, transport)
    h.engine.load()

    latency = h.engine.benchmark(_audio(), 16_000)

    assert transport.ops().count("transcribe") == 1 + 3  # warm-up plus three runs
    assert latency >= 0.0


# ---------------------------------------------------------------------------
# Engine: crash and restart policy
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_crash_raises_then_next_request_restarts_worker(
    tmp_path: Path, log_records: list[str]
) -> None:
    crashing = FakeTransport(_crash_on_transcribe, exit_code=-9)
    replacement = FakeTransport()
    h = Harness(tmp_path, crashing, replacement)
    h.engine.load()

    with pytest.raises(WorkerCrashedError):
        h.engine.transcribe(_audio(), 16_000)
    assert crashing.stop_calls == 1
    assert h.engine.is_loaded()
    assert len(h.created) == 1

    result = h.engine.transcribe(_audio(), 16_000)

    assert result.text == "Please send the report."
    assert replacement.ops() == ["hello", "load", "transcribe"]
    assert "Phonon worker exited (code -9)" in log_records
    assert "Phonon worker restarted after crash" in log_records
    assert h.engine.error is None


@pytest.mark.unit
def test_successful_request_after_restart_resets_failure_count(tmp_path: Path) -> None:
    transcribes = 0

    def crash_on_second_transcribe(header: Mapping[str, object]) -> Reply:
        nonlocal transcribes
        if header["op"] == "transcribe":
            transcribes += 1
            if transcribes == 2:
                return WorkerCrashedError("worker died again")
        return FakeTransport._default_handler(header)  # pyright: ignore[reportPrivateUsage]

    h = Harness(
        tmp_path,
        FakeTransport(_crash_on_transcribe),
        FakeTransport(crash_on_second_transcribe),
        FakeTransport(),
    )
    h.engine.load()
    with pytest.raises(WorkerCrashedError):
        h.engine.transcribe(_audio(), 16_000)
    assert h.engine.transcribe(_audio(), 16_000).text  # restart succeeds, counter resets

    with pytest.raises(WorkerCrashedError):
        h.engine.transcribe(_audio(), 16_000)

    assert h.engine.error is None
    assert h.engine.transcribe(_audio(), 16_000).text


@pytest.mark.unit
def test_second_consecutive_crash_enters_error_state(tmp_path: Path) -> None:
    h = Harness(
        tmp_path,
        FakeTransport(_crash_on_transcribe),
        FakeTransport(_crash_on_transcribe),
    )
    h.engine.load()
    with pytest.raises(WorkerCrashedError):
        h.engine.transcribe(_audio(), 16_000)

    with pytest.raises(WorkerCrashedError):
        h.engine.transcribe(_audio(), 16_000)

    assert h.engine.error == "worker died"
    assert not h.engine.is_loaded()
    with pytest.raises(SpeechError, match="repeated worker failures"):
        h.engine.transcribe(_audio(), 16_000)
    with pytest.raises(SpeechError):
        h.engine.metadata()


@pytest.mark.unit
def test_failed_restart_enters_error_state(tmp_path: Path) -> None:
    h = Harness(
        tmp_path,
        FakeTransport(_crash_on_transcribe),
        FakeTransport(start_error=PhononUnavailableError("spawn failed")),
    )
    h.engine.load()
    with pytest.raises(WorkerCrashedError):
        h.engine.transcribe(_audio(), 16_000)

    with pytest.raises(PhononUnavailableError, match="spawn failed"):
        h.engine.transcribe(_audio(), 16_000)

    assert h.engine.error == "spawn failed"
    assert not h.engine.is_loaded()


@pytest.mark.unit
def test_load_recovers_from_error_state(tmp_path: Path) -> None:
    h = Harness(
        tmp_path,
        FakeTransport(_crash_on_transcribe),
        FakeTransport(_crash_on_transcribe),
        FakeTransport(),
    )
    h.engine.load()
    for _ in range(2):
        with pytest.raises(WorkerCrashedError):
            h.engine.transcribe(_audio(), 16_000)
    assert h.engine.error is not None

    h.engine.load()

    assert h.engine.error is None
    assert h.engine.transcribe(_audio(), 16_000).text


# ---------------------------------------------------------------------------
# Engine: unload
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_unload_sends_shutdown_and_stops_transport(tmp_path: Path, log_records: list[str]) -> None:
    transport = FakeTransport()
    h = Harness(tmp_path, transport)
    h.engine.load()

    h.engine.unload()

    assert transport.ops() == ["hello", "load", "transcribe", "shutdown"]
    assert transport.requests[-1][2] == 3.0
    assert transport.stop_calls == 1
    assert not h.engine.is_loaded()
    assert "Phonon worker exited (code 0)" in log_records
    with pytest.raises(SpeechError, match="not loaded"):
        h.engine.transcribe(_audio(), 16_000)


@pytest.mark.unit
def test_unload_without_worker_is_a_noop(tmp_path: Path) -> None:
    h = Harness(tmp_path)

    h.engine.unload()

    assert h.created == []


@pytest.mark.unit
def test_unload_tolerates_unresponsive_worker(tmp_path: Path) -> None:
    def handler(header: Mapping[str, object]) -> Reply:
        if header["op"] == "shutdown":
            return WorkerCrashedError("no answer")
        return FakeTransport._default_handler(header)  # pyright: ignore[reportPrivateUsage]

    transport = FakeTransport(handler)
    h = Harness(tmp_path, transport)
    h.engine.load()

    h.engine.unload()

    assert transport.stop_calls == 1
    assert not h.engine.is_loaded()


@pytest.mark.unit
def test_unload_skips_shutdown_request_for_dead_worker(tmp_path: Path) -> None:
    transport = FakeTransport(_crash_on_transcribe)
    h = Harness(tmp_path, transport)
    h.engine.load()
    with pytest.raises(WorkerCrashedError):
        h.engine.transcribe(_audio(), 16_000)

    h.engine.unload()

    assert "shutdown" not in transport.ops()
    assert transport.stop_calls == 1
    assert not h.engine.is_loaded()


class _HangingTransport(FakeTransport):
    """Blocks inside ``request`` for *hang_op* until :meth:`stop` kills the 'process'."""

    def __init__(self, hang_op: str, *, answer_warm_up: bool = True) -> None:
        super().__init__(answer_warm_up=answer_warm_up)
        self.hang_op = hang_op
        self.entered = threading.Event()
        self._killed = threading.Event()

    def request(
        self, header: Mapping[str, object], payload: bytes, timeout: float
    ) -> tuple[dict[str, object], bytes]:
        is_warm_up = header.get("op") == "transcribe" and not any(payload)
        hangs = header.get("op") == self.hang_op and (is_warm_up or self.hang_op != "transcribe")
        if hangs:
            self.requests.append((dict(header), payload, timeout))
            self.entered.set()
            self._killed.wait(5.0)
            raise WorkerCrashedError("The Phonon worker stopped responding")
        return super().request(header, payload, timeout)

    def stop(self) -> int | None:
        self._killed.set()
        return super().stop()


def _load_in_thread(engine: PhononEngine) -> tuple[threading.Thread, list[BaseException]]:
    errors: list[BaseException] = []

    def run() -> None:
        try:
            engine.load()
        except BaseException as exc:
            errors.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, errors


@pytest.mark.unit
def test_unload_during_load_stops_the_worker_and_fails_the_load_fast(tmp_path: Path) -> None:
    transport = _HangingTransport("load")
    h = Harness(tmp_path, transport)
    thread, errors = _load_in_thread(h.engine)
    assert transport.entered.wait(5.0)
    assert h.engine.is_loading

    started = time.monotonic()
    h.engine.unload()
    thread.join(5.0)

    assert time.monotonic() - started < 3.0
    assert not thread.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], SpeechError)
    assert transport.stop_calls >= 1
    assert not h.engine.is_loaded()
    assert not h.engine.is_loading


@pytest.mark.unit
def test_unload_during_warm_up_leaves_no_worker_and_does_not_respawn(tmp_path: Path) -> None:
    transport = _HangingTransport("transcribe", answer_warm_up=False)
    h = Harness(tmp_path, transport)
    thread, errors = _load_in_thread(h.engine)
    assert transport.entered.wait(5.0)

    h.engine.unload()
    thread.join(5.0)

    assert not thread.is_alive()
    assert errors == []
    assert len(h.created) == 1
    assert transport.stop_calls >= 1
    assert not h.engine.is_loaded()


@pytest.mark.unit
def test_unload_before_the_worker_spawns_cancels_the_load(tmp_path: Path) -> None:
    model_dir = tmp_path / "phonon-2"
    model_dir.mkdir()
    resolving = threading.Event()
    release = threading.Event()
    created: list[FakeTransport] = []

    def resolve(_: str) -> Path | None:
        resolving.set()
        release.wait(5.0)
        return model_dir

    def factory() -> WorkerTransport:
        created.append(FakeTransport())
        return created[-1]

    engine = PhononEngine(factory, resolve, threads=6)
    thread, errors = _load_in_thread(engine)
    assert resolving.wait(5.0)

    unloader = threading.Thread(target=engine.unload, daemon=True)
    unloader.start()
    deadline = time.monotonic() + 5.0
    while not engine._cancelled and time.monotonic() < deadline:  # pyright: ignore[reportPrivateUsage]
        time.sleep(0.01)
    release.set()
    thread.join(5.0)
    unloader.join(5.0)

    assert created == []
    assert len(errors) == 1
    assert "cancelled" in str(errors[0])
    assert not engine.is_loaded()

    engine.load()

    assert engine.is_loaded()
    assert len(created) == 1


# ---------------------------------------------------------------------------
# SubprocessWorkerTransport with an in-process fake child
# ---------------------------------------------------------------------------

Responder = Callable[[dict[str, object], bytes], "bytes | dict[str, object] | None"]


def _echo(header: dict[str, object], payload: bytes) -> bytes | dict[str, object] | None:
    return {"ok": True, "echo": header.get("op"), "payload_len": len(payload)}


class FakeProcess:
    """Stands in for ``subprocess.Popen``: a thread serves frames over real OS pipes."""

    def __init__(
        self,
        responder: Responder = _echo,
        *,
        ignore_eof: bool = False,
        close_input: bool = False,
    ) -> None:
        self._responder = responder
        self._ignore_eof = ignore_eof
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        err_r, err_w = os.pipe()
        self._child_in: BinaryIO = os.fdopen(in_r, "rb")
        self._child_out: BinaryIO = os.fdopen(out_w, "wb")
        self._child_err: BinaryIO = os.fdopen(err_w, "wb")
        self.stdin: BinaryIO = os.fdopen(in_w, "wb")
        self.stdout: BinaryIO = os.fdopen(out_r, "rb")
        self.stderr: BinaryIO = os.fdopen(err_r, "rb")
        self.pid = 4242
        self.returncode: int | None = None
        self._exited = threading.Event()
        if close_input:
            self._child_in.close()
            return
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        try:
            self._loop()
        finally:
            self._child_in.close()

    def _loop(self) -> None:
        self._child_err.write(b"worker booted\n")
        self._child_err.flush()
        while not self._exited.is_set():
            try:
                header, payload = read_frame(self._child_in)
            except EOFError:
                if self._ignore_eof:
                    self._exited.wait()
                else:
                    self._exit(0)
                break
            except (ProtocolError, OSError, ValueError):
                break
            reply = self._responder(header, payload)
            if reply is None:
                continue
            try:
                if isinstance(reply, bytes):
                    self._child_out.write(reply)
                    self._child_out.flush()
                else:
                    write_frame(self._child_out, reply)
            except (OSError, ValueError):
                break
            if header.get("op") == "exit":
                self._exit(3)
                break

    def _exit(self, code: int) -> None:
        if self.returncode is None:
            self.returncode = code
        for stream in (self._child_out, self._child_err):
            with contextlib.suppress(OSError):
                stream.close()
        self._exited.set()

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        if not self._exited.wait(timeout):
            raise subprocess.TimeoutExpired("fake", timeout or 0.0)
        assert self.returncode is not None
        return self.returncode

    def kill(self) -> None:
        self._exit(-9)
        with contextlib.suppress(OSError):
            self.stdin.close()


class PopenRecorder:
    """Popen replacement that records its call and hands out one FakeProcess."""

    def __init__(self, process: FakeProcess | None = None, error: OSError | None = None) -> None:
        self.process = process or FakeProcess()
        self.error = error
        self.calls: list[tuple[Sequence[str], dict[str, Any]]] = []

    def __call__(self, command: Sequence[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        self.calls.append((command, kwargs))
        if self.error is not None:
            raise self.error
        return cast("subprocess.Popen[bytes]", self.process)


def _transport(recorder: PopenRecorder) -> SubprocessWorkerTransport:
    return SubprocessWorkerTransport(["worker.exe", "--x"], {"A": "1"}, popen=recorder)


@pytest.fixture
def started() -> Iterator[tuple[SubprocessWorkerTransport, FakeProcess]]:
    recorder = PopenRecorder()
    transport = _transport(recorder)
    transport.start()
    yield transport, recorder.process
    transport.stop()


@pytest.mark.unit
def test_transport_start_spawns_with_pipes_env_and_no_window(log_records: list[str]) -> None:
    recorder = PopenRecorder()
    transport = _transport(recorder)

    assert not transport.is_alive
    assert transport.pid is None
    transport.start()
    try:
        command, kwargs = recorder.calls[0]
        assert list(command) == ["worker.exe", "--x"]
        assert kwargs["env"] == {"A": "1"}
        assert kwargs["stdin"] == subprocess.PIPE
        assert kwargs["stdout"] == subprocess.PIPE
        assert kwargs["stderr"] == subprocess.PIPE
        assert kwargs["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)
        assert transport.is_alive
        assert transport.pid == 4242
        deadline = time.monotonic() + 2
        while "[phonon-worker] worker booted" not in log_records and time.monotonic() < deadline:
            time.sleep(0.01)
        assert "[phonon-worker] worker booted" in log_records
    finally:
        transport.stop()


@pytest.mark.unit
def test_transport_start_wraps_os_errors() -> None:
    transport = _transport(PopenRecorder(error=FileNotFoundError("missing.exe")))

    with pytest.raises(PhononUnavailableError, match=r"missing\.exe"):
        transport.start()


@pytest.mark.unit
def test_transport_cannot_start_twice(
    started: tuple[SubprocessWorkerTransport, FakeProcess],
) -> None:
    transport, _ = started

    with pytest.raises(PhononUnavailableError, match="already started"):
        transport.start()


@pytest.mark.unit
def test_transport_request_roundtrip_carries_payload(
    started: tuple[SubprocessWorkerTransport, FakeProcess],
) -> None:
    transport, _ = started

    response, payload = transport.request({"op": "ping"}, b"x" * 1000, timeout=5)

    assert response == {"ok": True, "echo": "ping", "payload_len": 1000}
    assert payload == b""
    response, _ = transport.request({"op": "again"}, b"", timeout=5)
    assert response["echo"] == "again"


@pytest.mark.unit
def test_transport_request_before_start_raises() -> None:
    transport = _transport(PopenRecorder())

    with pytest.raises(WorkerCrashedError, match="not running"):
        transport.request({"op": "x"}, b"", timeout=1)


@pytest.mark.unit
def test_transport_timeout_kills_worker() -> None:
    recorder = PopenRecorder(FakeProcess(lambda *_: None))
    transport = _transport(recorder)
    transport.start()

    with pytest.raises(WorkerCrashedError, match="did not answer"):
        transport.request({"op": "x"}, b"", timeout=0.1)

    assert not transport.is_alive
    assert recorder.process.returncode == -9
    assert transport.stop() == -9


@pytest.mark.unit
def test_transport_reports_exit_code_when_worker_dies() -> None:
    transport = _transport(PopenRecorder(FakeProcess(lambda *_: {"ok": True})))
    transport.start()

    transport.request({"op": "exit"}, b"", timeout=5)
    with pytest.raises(WorkerCrashedError, match=r"not running|stopped responding"):
        transport.request({"op": "x"}, b"", timeout=1)

    assert not transport.is_alive
    transport.stop()


@pytest.mark.unit
def test_transport_detects_closed_output_with_exit_code() -> None:
    process = FakeProcess(lambda header, _: None)
    transport = _transport(PopenRecorder(process))
    transport.start()
    threading.Timer(0.05, process._exit, args=(7,)).start()  # pyright: ignore[reportPrivateUsage]

    with pytest.raises(WorkerCrashedError, match=r"output closed.*exit code 7"):
        transport.request({"op": "x"}, b"", timeout=5)

    transport.stop()


@pytest.mark.unit
def test_transport_garbage_output_is_a_crash() -> None:
    transport = _transport(PopenRecorder(FakeProcess(lambda *_: b"\x05\x00\x00\x00not{j")))
    transport.start()

    with pytest.raises(WorkerCrashedError, match="unreadable response"):
        transport.request({"op": "x"}, b"", timeout=5)

    assert not transport.is_alive
    transport.stop()


@pytest.mark.unit
def test_transport_broken_input_pipe_is_a_crash() -> None:
    transport = _transport(PopenRecorder(FakeProcess(close_input=True)))
    transport.start()

    with pytest.raises(WorkerCrashedError, match="closed its input"):
        transport.request({"op": "x"}, b"y" * 200_000, timeout=1)

    transport.stop()


@pytest.mark.unit
def test_transport_oversized_header_is_a_speech_error_not_a_crash(
    started: tuple[SubprocessWorkerTransport, FakeProcess],
) -> None:
    transport, _ = started

    with pytest.raises(SpeechError, match="could not be encoded") as excinfo:
        transport.request({"op": "x", "blob": "a" * (1 << 21)}, b"", timeout=1)

    assert not isinstance(excinfo.value, WorkerCrashedError)
    assert transport.is_alive


@pytest.mark.unit
def test_transport_stop_closes_stdin_and_returns_exit_code() -> None:
    recorder = PopenRecorder()
    transport = _transport(recorder)
    transport.start()

    assert transport.stop() == 0
    assert transport.stop() == 0
    assert not transport.is_alive


@pytest.mark.unit
def test_transport_stop_kills_worker_that_ignores_eof(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(phonon, "STOP_GRACE_SECONDS", 0.05)
    recorder = PopenRecorder(FakeProcess(ignore_eof=True))
    transport = _transport(recorder)
    transport.start()

    assert transport.stop() == -9


@pytest.mark.unit
def test_transport_stop_without_start_returns_none() -> None:
    assert _transport(PopenRecorder()).stop() is None


class TestPhononEnginePolish:
    """MLX polish requests travel over the same framed worker protocol."""

    def test_polish_round_trip(self, tmp_path: Path) -> None:
        def handler(header: Mapping[str, object]) -> dict[str, object]:
            if header.get("op") == "polish":
                return {"ok": True, "text": " Cleaned. ", "latency_ms": 420, "load_ms": 900}
            if header.get("op") == "hello":
                return dict(HELLO_OK)
            if header.get("op") == "load":
                return dict(LOAD_OK)
            return {"ok": True}

        transport = FakeTransport(handler)
        harness = Harness(tmp_path, transport)
        harness.engine.load(PHONON_MODEL_ID)

        result = harness.engine.polish(
            [{"role": "user", "content": "hello"}],
            model_dir="/models/mlx",
            max_tokens=32,
            temperature=0.0,
        )

        assert result == "Cleaned."
        header, payload, timeout = transport.requests[-1]
        assert header["op"] == "polish"
        assert header["model_dir"] == "/models/mlx"
        assert header["messages"] == [{"role": "user", "content": "hello"}]
        assert header["max_tokens"] == 32
        assert payload == b""
        assert timeout == phonon.POLISH_TIMEOUT_SECONDS

    def test_polish_reports_worker_error_as_speech_error(self, tmp_path: Path) -> None:
        def handler(header: Mapping[str, object]) -> dict[str, object]:
            if header.get("op") == "polish":
                return {"ok": False, "error": {"type": "polish_failed", "message": "model missing"}}
            if header.get("op") == "hello":
                return dict(HELLO_OK)
            if header.get("op") == "load":
                return dict(LOAD_OK)
            return {"ok": True}

        harness = Harness(tmp_path, FakeTransport(handler))
        harness.engine.load(PHONON_MODEL_ID)
        with pytest.raises(SpeechError, match="model missing"):
            harness.engine.polish([{"role": "user", "content": "hi"}], model_dir="/models/mlx")

    def test_polish_unload_is_sent_to_a_live_worker(self, tmp_path: Path) -> None:
        transport = FakeTransport()
        harness = Harness(tmp_path, transport)
        harness.engine.load(PHONON_MODEL_ID)
        harness.engine.polish_unload()
        assert transport.requests[-1][0]["op"] == "polish_unload"
