"""Phonon-2 speech engine: a client for the isolated ``groundcontrol_phonon_worker`` process.

The worker owns torch and fermion; the main sidecar never imports them. This module speaks the
framed protocol from :mod:`groundcontrol_phonon_worker.protocol` over a pipe pair and adapts it to
the :class:`~groundcontrol.speech.SpeechEngine` Protocol.

Exported symbols
----------------
WorkerTransport
    Protocol for the request/response channel to the worker.
SubprocessWorkerTransport
    Default transport: a child process with binary stdin/stdout pipes.
PhononEngine
    ``SpeechEngine`` implementation on top of a :class:`WorkerTransport`.
build_worker_env
    Pure builder for the worker's environment variables.
default_phonon_threads
    Physical-core based default thread count.
"""

from __future__ import annotations

import itertools
import os
import platform
import queue
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, BinaryIO, ClassVar, Final, Protocol, cast

import numpy as np
import psutil
from loguru import logger

from groundcontrol.audio import resample
from groundcontrol.models import (
    DEFAULT_SPEECH_MODEL_ID,
    ENGINE_PHONON,
    get_catalog_entry,
    get_model_registry,
)
from groundcontrol.speech._types import (
    ModelMetadata,
    PhononUnavailableError,
    SpeechError,
    TranscriptionResult,
    WordTimestamp,
    WorkerCrashedError,
)
from groundcontrol_phonon_worker.protocol import (
    OP_HELLO,
    OP_LOAD,
    OP_POLISH,
    OP_POLISH_UNLOAD,
    OP_SHUTDOWN,
    OP_TRANSCRIBE,
    PROTOCOL_VERSION,
    SAMPLE_RATE,
    ProtocolError,
    encode_audio,
    read_frame,
    write_frame,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from numpy.typing import NDArray

PHONON_LANGUAGES: Final = ("en",)
PHONON_DEVICE: Final = "cpu"
PHONON_COMPUTE_TYPE: Final = "int6-packed"
MAX_PHONON_THREADS: Final = 16
FALLBACK_PHYSICAL_CORES: Final = 4

HELLO_TIMEOUT_SECONDS: Final = 60.0
LOAD_TIMEOUT_SECONDS: Final = 120.0
MIN_TRANSCRIBE_TIMEOUT_SECONDS: Final = 30.0
TRANSCRIBE_TIMEOUT_FACTOR: Final = 3.0
SHUTDOWN_TIMEOUT_SECONDS: Final = 3.0
POLISH_TIMEOUT_SECONDS: Final = 90.0
STOP_GRACE_SECONDS: Final = 3.0
_THREAD_JOIN_SECONDS: Final = 1.0
_MAX_CONSECUTIVE_FAILURES: Final = 2
_BENCHMARK_RUNS: Final = 3
# MLX compiles per input shape. Warming a typical short dictation avoids paying that
# compile cost on the user's first real sentence.
_WARM_UP_SECONDS: Final = 5.0
_WORD_PROBABILITY: Final = 1.0

ENV_DEVICE: Final = "FERMION_DEVICE"
ENV_CPU_THREADS: Final = "FERMION_CPU_THREADS"
ENV_CACHE_DIR: Final = "FERMION_CACHE_DIR"
ENV_PLANE_CACHE: Final = "FERMION_P2_PLANE_CACHE"
ENV_P2_FAST: Final = "FERMION_P2_FAST"
ENV_HF_OFFLINE: Final = "HF_HUB_OFFLINE"
ENV_IO_ENCODING: Final = "PYTHONIOENCODING"

_CREATE_NO_WINDOW: Final = getattr(subprocess, "CREATE_NO_WINDOW", 0)

Frame = tuple[dict[str, object], bytes]


def default_phonon_threads() -> int:
    """Return the default worker thread count: physical cores, capped at 16."""
    return min(psutil.cpu_count(logical=False) or FALLBACK_PHYSICAL_CORES, MAX_PHONON_THREADS)


def _default_phonon_device() -> str:
    """Return ``mlx`` on Apple Silicon and ``cpu`` everywhere else."""
    if sys.platform == "darwin" and platform.machine().lower() in ("arm64", "aarch64"):
        return "mlx"
    return "cpu"


def build_worker_env(
    *,
    threads: int,
    cache_dir: Path,
    base_env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Return the worker environment: *base_env* (default ``os.environ``) plus fermion settings.

    ``HF_HUB_OFFLINE=1`` is mandatory: the worker would otherwise treat a non-directory model
    path as a hub id and reach for the network.
    """
    env = dict(os.environ if base_env is None else base_env)
    device = _default_phonon_device()
    env[ENV_DEVICE] = device
    env[ENV_CPU_THREADS] = str(threads)
    if device == "mlx":
        # Fermion's experimental tdt16 fast decoder raises a shape error with
        # MLX 0.33. The stock graph decoder is already sub-second for short dictation.
        env[ENV_P2_FAST] = ""
    env[ENV_CACHE_DIR] = str(cache_dir)
    env[ENV_PLANE_CACHE] = "0"
    env[ENV_HF_OFFLINE] = "1"
    env[ENV_IO_ENCODING] = "utf-8"
    return env


class WorkerTransport(Protocol):
    """Request/response channel to one worker process."""

    @property
    def is_alive(self) -> bool:
        """Return ``True`` while the worker process is running."""
        ...

    @property
    def pid(self) -> int | None:
        """Return the worker's process id, or ``None`` when it was never started."""
        ...

    def start(self) -> None:
        """Spawn the worker.

        Raises:
            PhononUnavailableError: If the process cannot be created.
        """
        ...

    def request(
        self, header: Mapping[str, object], payload: bytes, timeout: float
    ) -> tuple[dict[str, object], bytes]:
        """Send one frame and return the response frame.

        Raises:
            WorkerCrashedError: If the worker died, hung past *timeout* (it is killed) or broke
                the wire protocol.
        """
        ...

    def stop(self) -> int | None:
        """Close the worker's stdin, wait briefly, kill it if needed; return its exit code."""
        ...


@dataclass(frozen=True)
class _StreamClosed:
    """Queue marker: the worker's stdout ended or produced an unreadable frame."""

    reason: str


class SubprocessWorkerTransport:
    """:class:`WorkerTransport` backed by a child process and one long-lived reader thread."""

    def __init__(
        self,
        command: Sequence[str],
        env: Mapping[str, str],
        popen: Callable[..., subprocess.Popen[bytes]] = subprocess.Popen,
    ) -> None:
        """Remember *command* and *env*; nothing is spawned until :meth:`start`.

        *popen* is the process factory, injectable so tests need no real subprocess.
        """
        self._command = list(command)
        self._env = dict(env)
        self._popen = popen
        self._lock = threading.Lock()
        self._process: subprocess.Popen[bytes] | None = None
        self._stdin: BinaryIO | None = None
        self._responses: queue.Queue[Frame | _StreamClosed] = queue.Queue()
        self._threads: list[threading.Thread] = []
        self._returncode: int | None = None

    @property
    def is_alive(self) -> bool:
        """Return ``True`` while the worker process is running."""
        process = self._process
        return process is not None and process.poll() is None

    @property
    def pid(self) -> int | None:
        """Return the worker's process id, or ``None`` before :meth:`start`."""
        process = self._process
        return None if process is None else process.pid

    def start(self) -> None:
        """Spawn the worker with binary pipes and no console window."""
        if self._process is not None:
            raise PhononUnavailableError("The Phonon worker transport was already started")
        try:
            process = self._popen(
                self._command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=self._env,
                creationflags=_CREATE_NO_WINDOW,
            )
        except OSError as exc:
            raise PhononUnavailableError(f"Could not start the Phonon worker: {exc}") from exc
        if process.stdin is None or process.stdout is None or process.stderr is None:
            process.kill()
            raise PhononUnavailableError("The Phonon worker was started without pipes")
        # Popen with the default bufsize yields buffered binary streams; typeshed only says IO.
        self._process = process
        self._stdin = cast("BinaryIO", process.stdin)
        self._threads = [
            threading.Thread(
                target=self._read_responses,
                args=(cast("BinaryIO", process.stdout),),
                name="phonon-worker-stdout",
                daemon=True,
            ),
            threading.Thread(
                target=self._forward_stderr,
                args=(cast("BinaryIO", process.stderr),),
                name="phonon-worker-stderr",
                daemon=True,
            ),
        ]
        for thread in self._threads:
            thread.start()

    def request(
        self, header: Mapping[str, object], payload: bytes, timeout: float
    ) -> tuple[dict[str, object], bytes]:
        """Send one frame and wait up to *timeout* seconds for the response frame."""
        with self._lock:
            stdin = self._stdin
            if stdin is None or not self.is_alive:
                raise WorkerCrashedError("The Phonon worker is not running")
            try:
                write_frame(stdin, header, payload)
            except ValueError as exc:
                raise SpeechError(f"The Phonon request could not be encoded: {exc}") from exc
            except OSError as exc:
                self._kill()
                raise WorkerCrashedError(f"The Phonon worker closed its input: {exc}") from exc
            try:
                item = self._responses.get(timeout=timeout)
            except queue.Empty:
                self._kill()
                raise WorkerCrashedError(
                    f"The Phonon worker did not answer within {timeout:.0f} s"
                ) from None
            if isinstance(item, _StreamClosed):
                self._kill()
                raise WorkerCrashedError(
                    f"The Phonon worker stopped responding: {item.reason}"
                    f" (exit code {self._returncode})"
                )
            return item

    def stop(self) -> int | None:
        """Close stdin so the worker exits, kill it after the grace period, return its exit code."""
        process = self._process
        if process is None:
            return self._returncode
        stdin = self._stdin
        if stdin is not None:
            try:
                stdin.close()
            except OSError:
                logger.debug("Phonon worker stdin was already closed")
        try:
            self._returncode = process.wait(timeout=STOP_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            self._kill()
        self._release_pipes(process)
        return self._returncode

    def _kill(self) -> None:
        """Kill the worker and record its exit code."""
        process = self._process
        if process is None:
            return
        try:
            process.kill()
        except OSError:
            logger.debug("Phonon worker was already gone when it was killed")
        self._returncode = process.wait()

    def _release_pipes(self, process: subprocess.Popen[bytes]) -> None:
        """Join the reader threads (the dead worker gives them EOF) and close the pipes."""
        for thread in self._threads:
            thread.join(timeout=_THREAD_JOIN_SECONDS)
        for stream in (process.stdout, process.stderr):
            if stream is not None:
                stream.close()

    def _read_responses(self, stdout: BinaryIO) -> None:
        """Reader thread: forward each response frame, then one :class:`_StreamClosed`."""
        while True:
            try:
                frame = read_frame(stdout)
            except EOFError:
                self._responses.put(_StreamClosed("output closed"))
                return
            except (ProtocolError, OSError, ValueError) as exc:
                self._responses.put(_StreamClosed(f"unreadable response ({exc})"))
                return
            self._responses.put(frame)

    @staticmethod
    def _forward_stderr(stderr: BinaryIO) -> None:
        """Forward worker stderr lines to the debug log until the pipe closes."""
        try:
            for raw in iter(stderr.readline, b""):
                logger.debug("[phonon-worker] {}", raw.decode("utf-8", errors="replace").rstrip())
        except (OSError, ValueError):
            logger.debug("Phonon worker stderr closed")


def _fail(response: Mapping[str, object], default: str) -> str:
    """Return the error message of a failed response, or *default*."""
    error = response.get("error")
    if isinstance(error, dict):
        message = cast("Mapping[str, object]", error).get("message")
        if isinstance(message, str) and message:
            return message
    return default


def _int_field(response: Mapping[str, object], key: str) -> int:
    """Return integer field *key* or raise :class:`WorkerCrashedError`."""
    value = response.get(key)
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise WorkerCrashedError(f"The Phonon worker sent a malformed '{key}' field")


def _float_field(response: Mapping[str, object], key: str) -> float:
    """Return numeric field *key* as float or raise :class:`WorkerCrashedError`."""
    value = response.get(key)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    raise WorkerCrashedError(f"The Phonon worker sent a malformed '{key}' field")


def _str_field(response: Mapping[str, object], key: str) -> str:
    """Return string field *key* or raise :class:`WorkerCrashedError`."""
    value = response.get(key)
    if isinstance(value, str):
        return value
    raise WorkerCrashedError(f"The Phonon worker sent a malformed '{key}' field")


def _timed_items(response: Mapping[str, object], key: str) -> list[tuple[str, float, float]]:
    """Return ``(text, start, end)`` triples from list field *key* (empty texts dropped)."""
    items = response.get(key)
    if not isinstance(items, list):
        raise WorkerCrashedError(f"The Phonon worker sent a malformed '{key}' field")
    parsed: list[tuple[str, float, float]] = []
    for entry in cast("list[object]", items):
        if not isinstance(entry, dict):
            raise WorkerCrashedError(f"The Phonon worker sent a malformed '{key}' entry")
        fields = cast("Mapping[str, object]", entry)
        text = _str_field(fields, "text").strip()
        if text:
            parsed.append((text, _float_field(fields, "start"), _float_field(fields, "end")))
    return parsed


class PhononEngine:
    """Phonon-2 speech-to-text engine that talks to an isolated worker process.

    The worker is spawned on :meth:`load`. If it crashes or hangs, the failing request raises
    :class:`WorkerCrashedError`; the next request respawns and reloads it once. A second
    consecutive failure puts the engine in an error state until :meth:`load` is called again.
    """

    ENGINE_ID: ClassVar[str] = ENGINE_PHONON
    ENGINE_LABEL: ClassVar[str] = "Phonon-2"
    ENGINE_CLIENT_NAME: ClassVar[str] = "PhononEngine"
    SUPPORTED_MODEL_LABEL: ClassVar[str] = "Phonon"
    WORKER_NAME: ClassVar[str] = "Phonon"
    COMPUTE_TYPE: ClassVar[str] = PHONON_COMPUTE_TYPE
    DEFAULT_MODEL_ID: ClassVar[str] = DEFAULT_SPEECH_MODEL_ID
    DEFAULT_LANGUAGES: ClassVar[tuple[str, ...]] = PHONON_LANGUAGES
    CLIENT_SUPPORTS_POLISH: ClassVar[bool] = True

    def __init__(
        self,
        transport_factory: Callable[[], WorkerTransport],
        model_dir_resolver: Callable[[str], Path | None],
        threads: int,
    ) -> None:
        """Initialise without starting the worker.

        Args:
            transport_factory: Builds a fresh, unstarted transport (called on every spawn).
            model_dir_resolver: Maps a model id to its installed directory, or ``None``.
            threads: CPU threads requested from the worker (see :func:`default_phonon_threads`).
        """
        self._transport_factory = transport_factory
        self._model_dir_resolver = model_dir_resolver
        self._threads = threads
        self._lock = threading.RLock()
        # Guards _loading/_cancelled/_pending, which unload() reads while a load holds _lock.
        self._state_lock = threading.Lock()
        self._transport: WorkerTransport | None = None
        self._pending: WorkerTransport | None = None
        self._cancelled = False
        self._model_dir: Path | None = None
        self._model_id = self.DEFAULT_MODEL_ID
        self._reported_languages: tuple[str, ...] = ()
        self._loading = False
        self._failures = 0
        self._error: str | None = None
        self._crash_reason: str | None = None
        self._request_ids = itertools.count(1)
        self._load_ms = 0
        self._effective_threads = threads
        self._kernel_tier = ""
        self._runtime = ""

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    @property
    def load_ms(self) -> int:
        """Return the worker-reported model load time of the last load, in milliseconds."""
        return self._load_ms

    @property
    def threads(self) -> int:
        """Return the thread count the worker reported (the requested one before loading)."""
        return self._effective_threads

    @property
    def kernel_tier(self) -> str:
        """Return the kernel tier the worker reported, or ``""`` before loading."""
        return self._kernel_tier

    @property
    def error(self) -> str | None:
        """Return the reason the engine entered its error state, or ``None``."""
        return self._error

    @property
    def is_loading(self) -> bool:
        """Return ``True`` while a model load is in progress."""
        return self._loading

    def is_loaded(self) -> bool:
        """Return ``True`` when the engine can serve requests (a crashed worker counts)."""
        return self._model_dir is not None and self._error is None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def load(self, model_id: str = DEFAULT_SPEECH_MODEL_ID, device: str = "auto") -> None:
        """Load a catalogued Phonon model in the isolated worker.

        Args:
            model_id: The registry id of a Phonon model.
            device: ``"auto"`` or ``"cpu"``; Phonon-2 runs on the CPU only.

        Raises:
            SpeechError: If the model id or device is unsupported, or a load is in progress.
            PhononUnavailableError: If the model directory or worker is missing or fails to load.
            WorkerCrashedError: If the worker dies or hangs while loading.
        """
        info = get_model_registry().get_model(model_id)
        entry = get_catalog_entry(model_id)
        imported_self = (
            info is not None and info.engine == self.ENGINE_ID and "imported" in info.tags
        )
        if not imported_self and (entry is None or entry.engine != self.ENGINE_ID):
            raise SpeechError(
                f"{self.ENGINE_CLIENT_NAME} only supports {self.SUPPORTED_MODEL_LABEL} models, "
                f"got '{model_id}'"
            )
        if device not in ("auto", "cpu"):
            raise SpeechError(
                f"{self.ENGINE_LABEL} runs on the CPU only; device '{device}' is not supported"
            )
        with self._state_lock:
            if self._loading:
                raise SpeechError("A model load is already in progress")
            self._loading = True
            self._cancelled = False
        try:
            with self._lock:
                self._load_locked(model_id)
        finally:
            self._loading = False

    def _load_locked(self, model_id: str) -> None:
        """Resolve the model directory and start a fresh worker (caller holds the lock)."""
        model_dir = self._model_dir_resolver(model_id)
        if model_dir is None or not model_dir.is_dir():
            raise PhononUnavailableError(
                f"The {self.ENGINE_LABEL} model files were not found ({model_id})"
            )
        self._shutdown_worker()
        self._failures = 0
        self._error = None
        self._crash_reason = None
        self._model_dir = None
        self._reported_languages = ()
        self._spawn_and_load(model_dir)
        self._model_id = model_id
        self._model_dir = model_dir
        self._warm_up()

    def _warm_up(self) -> None:
        """Decode one second of silence so the first real dictation pays no start-up cost.

        A failure is logged and swallowed: the load already succeeded, and a crashed worker is
        respawned by the next request.
        """
        silence = np.zeros(round(SAMPLE_RATE * _WARM_UP_SECONDS), dtype=np.float32)
        start = time.perf_counter()
        try:
            self._transcribe_impl(silence, SAMPLE_RATE, None)
        except SpeechError as exc:
            logger.debug(
                f"{self.ENGINE_LABEL} warm-up inference failed; continuing", error=str(exc)
            )
            return
        logger.debug(
            f"{self.ENGINE_LABEL} warm-up complete",
            elapsed_seconds=round(time.perf_counter() - start, 3),
        )

    def warm_up(self) -> None:
        """Page loaded model weights back in after a long idle period or system sleep."""
        self._warm_up()

    def _spawn_and_load(self, model_dir: Path) -> WorkerTransport:
        """Start a worker, run ``hello`` and ``load``; stop it again if anything fails."""
        with self._state_lock:
            if self._cancelled:
                raise SpeechError(f"The {self.ENGINE_LABEL} load was cancelled by an unload")
            transport = self._transport_factory()
            transport.start()
            self._pending = transport
        logger.info(
            f"{self.WORKER_NAME} worker started (pid {transport.pid}, threads {self._threads})",
            pid=transport.pid,
            threads=self._threads,
        )
        try:
            hello, _ = transport.request({"op": OP_HELLO}, b"", HELLO_TIMEOUT_SECONDS)
            if hello.get("ok") is not True:
                raise PhononUnavailableError(
                    _fail(hello, f"The {self.WORKER_NAME} worker rejected hello")
                )
            if hello.get("protocol") != PROTOCOL_VERSION:
                raise PhononUnavailableError(
                    f"Unsupported {self.WORKER_NAME} worker protocol {hello.get('protocol')!r}"
                )
            loaded, _ = transport.request(
                {"op": OP_LOAD, "model_dir": str(model_dir), "threads": self._threads},
                b"",
                LOAD_TIMEOUT_SECONDS,
            )
            if loaded.get("ok") is not True:
                raise PhononUnavailableError(
                    f"Failed to load {self.ENGINE_LABEL}: {_fail(loaded, 'unknown error')}"
                )
            self._load_ms = _int_field(loaded, "load_ms")
            self._effective_threads = _int_field(loaded, "threads")
            self._kernel_tier = _str_field(loaded, "kernel_tier")
            self._runtime = _str_field(loaded, "runtime")
            raw_languages = loaded.get("languages")
            if isinstance(raw_languages, list) and all(
                isinstance(language, str) for language in raw_languages
            ):
                self._reported_languages = tuple(str(language) for language in raw_languages)
            else:
                self._reported_languages = ()
        except SpeechError:
            self._reap(transport)
            raise
        else:
            self._transport = transport
        finally:
            self._pending = None
        return transport

    def unload(self) -> None:
        """Ask the worker to shut down (killing it after 3 s) and forget the model.

        Safe to call while :meth:`load` is running on another thread: the worker being loaded
        is stopped first, so the load fails fast instead of holding this call for minutes.
        """
        self._abort_load()
        with self._lock:
            self._model_dir = None
            self._error = None
            self._failures = 0
            self._crash_reason = None
            self._cancelled = False
            self._reported_languages = ()
            if self._transport is not None:
                logger.info(f"{self.ENGINE_LABEL} model unloading")
            self._shutdown_worker()

    def _abort_load(self) -> None:
        """Stop the worker of an in-flight load without waiting for the engine lock."""
        with self._state_lock:
            if not self._loading:
                return
            self._cancelled = True
            transport = self._pending or self._transport
        if transport is not None:
            logger.info(f"Aborting the {self.ENGINE_LABEL} load in progress")
            transport.stop()

    def _shutdown_worker(self) -> None:
        """Send ``shutdown`` best-effort, then stop and reap the transport."""
        transport = self._transport
        if transport is None:
            return
        self._transport = None
        if transport.is_alive:
            try:
                transport.request({"op": OP_SHUTDOWN}, b"", SHUTDOWN_TIMEOUT_SECONDS)
            except SpeechError:
                logger.debug(f"{self.WORKER_NAME} worker did not acknowledge shutdown")
        self._reap(transport)

    def _reap(self, transport: WorkerTransport) -> None:
        """Stop *transport* and log the worker's exit code."""
        code = transport.stop()
        logger.info(f"{self.WORKER_NAME} worker exited (code {code})", returncode=code)

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    def transcribe(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        language: str | None = None,
    ) -> TranscriptionResult:
        """Transcribe *audio*; non-16 kHz input is resampled first.

        Phonon performs its own language detection. *language* is retained as a result hint.

        Raises:
            SpeechError: If the engine is not loaded, is in its error state or the worker
                reports a failure.
            WorkerCrashedError: If the worker died or hung during this request.
        """
        return self._transcribe_impl(audio, sample_rate, None, language_hint=language)

    def transcribe_streaming(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        language: str | None = None,
        *,
        on_segment: Callable[[str], None],
    ) -> TranscriptionResult:
        """Transcribe *audio* and call *on_segment* once per returned segment.

        The worker answers in a single frame, so the callbacks fire after decoding finishes.
        """
        return self._transcribe_impl(audio, sample_rate, on_segment, language_hint=language)

    def _transcribe_impl(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        on_segment: Callable[[str], None] | None,
        *,
        language_hint: str | None = None,
    ) -> TranscriptionResult:
        """Run one request, restarting a crashed worker first when needed."""
        samples = resample(audio, sample_rate, SAMPLE_RATE)
        duration_seconds = len(samples) / SAMPLE_RATE
        payload = encode_audio(samples)
        timeout = max(MIN_TRANSCRIBE_TIMEOUT_SECONDS, TRANSCRIBE_TIMEOUT_FACTOR * duration_seconds)

        with self._lock:
            transport = self._ready_transport()
            request_id = str(next(self._request_ids))
            header: dict[str, object] = {
                "op": OP_TRANSCRIBE,
                "request_id": request_id,
                "sample_rate": SAMPLE_RATE,
                "samples": len(samples),
            }
            if language_hint and language_hint.strip():
                header["language"] = language_hint.strip()
            start = time.perf_counter()
            try:
                response, _ = transport.request(header, payload, timeout)
                latency = time.perf_counter() - start
                result, segments = self._parse_transcription(
                    response,
                    request_id,
                    duration_seconds,
                    latency,
                    language_hint=language_hint,
                )
            except WorkerCrashedError as exc:
                self._record_crash(transport, str(exc))
                raise
            self._failures = 0

        if on_segment is not None:
            for text in segments:
                try:
                    on_segment(text)
                except Exception:
                    logger.warning("segment_callback raised - ignoring to protect pipeline")
        return result

    def polish(
        self,
        messages: Sequence[Mapping[str, str]],
        *,
        model_dir: str | Path,
        max_tokens: int = 192,
        temperature: float = 0.0,
    ) -> str | None:
        """Run the on-device MLX polish model in the running worker and return its text."""
        if not self.CLIENT_SUPPORTS_POLISH:
            return None
        clean_messages = [
            {"role": str(message.get("role", "user")), "content": str(message.get("content", ""))}
            for message in messages
        ]
        header: dict[str, object] = {
            "op": OP_POLISH,
            "model_dir": str(model_dir),
            "messages": clean_messages,
            "max_tokens": int(max_tokens),
            "temperature": float(temperature),
        }
        with self._lock:
            transport = self._ready_transport()
            try:
                response, _ = transport.request(header, b"", POLISH_TIMEOUT_SECONDS)
            except WorkerCrashedError as exc:
                self._record_crash(transport, str(exc))
                raise
            if response.get("ok") is not True:
                raise SpeechError(f"Local Polish failed: {_fail(response, 'unknown error')}")
            text = response.get("text")
            if not isinstance(text, str):
                raise WorkerCrashedError("The Phonon worker sent a malformed polish response")
            self._failures = 0
            return text.strip()

    def polish_unload(self) -> None:
        """Release any MLX polish model held by the worker; best-effort."""
        if not self.CLIENT_SUPPORTS_POLISH:
            return
        with self._lock:
            transport = self._transport
            if transport is None or not transport.is_alive:
                return
            try:
                transport.request({"op": OP_POLISH_UNLOAD}, b"", SHUTDOWN_TIMEOUT_SECONDS)
            except SpeechError:
                logger.debug("Phonon worker did not acknowledge polish unload")

    def _ready_transport(self) -> WorkerTransport:
        """Return a live transport, respawning a crashed worker once (caller holds the lock)."""
        if self._error is not None:
            raise SpeechError(
                f"{self.ENGINE_LABEL} is unavailable after repeated worker failures: {self._error}"
            )
        model_dir = self._model_dir
        if model_dir is None:
            raise SpeechError("Model is not loaded. Call load() first.")
        transport = self._transport
        if transport is None:
            try:
                transport = self._spawn_and_load(model_dir)
            except SpeechError as exc:
                self._record_failure(str(exc))
                raise
            logger.info(
                f"{self.WORKER_NAME} worker restarted after crash", reason=self._crash_reason
            )
        return transport

    def _record_crash(self, transport: WorkerTransport, reason: str) -> None:
        """Reap the dead worker and schedule a restart (caller holds the lock)."""
        self._transport = None
        self._crash_reason = reason
        self._reap(transport)
        self._record_failure(reason)

    def _record_failure(self, reason: str) -> None:
        """Count a failure; the second consecutive one puts the engine in the error state."""
        self._failures += 1
        if self._failures >= _MAX_CONSECUTIVE_FAILURES:
            self._error = reason
            logger.error(f"{self.ENGINE_LABEL} engine entered its error state", reason=reason)

    def _parse_transcription(
        self,
        response: Mapping[str, object],
        request_id: str,
        duration_seconds: float,
        latency: float,
        *,
        language_hint: str | None = None,
    ) -> tuple[TranscriptionResult, list[str]]:
        """Map a transcribe response to a result plus the segment texts."""
        if response.get("ok") is not True:
            raise SpeechError(f"Transcription failed: {_fail(response, 'unknown error')}")
        if response.get("request_id") != request_id:
            raise WorkerCrashedError(f"The {self.WORKER_NAME} worker answered a different request")
        words = [
            WordTimestamp(word=text, start=start, end=end, probability=_WORD_PROBABILITY)
            for text, start, end in _timed_items(response, "words")
        ]
        segments = [text for text, _start, _end in _timed_items(response, "segments")]
        raw_language = response.get("language")
        result_language = (
            raw_language.strip()
            if isinstance(raw_language, str) and raw_language.strip()
            else self._result_language(language_hint)
        )
        result = TranscriptionResult(
            text=_str_field(response, "text").strip(),
            language=result_language,
            duration_seconds=duration_seconds,
            latency_seconds=latency,
            word_timestamps=words,
            model_id=self._model_id,
            engine=self.ENGINE_ID,
        )
        return result, segments

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def languages(self) -> list[str]:
        """Return the supported language codes for the loaded model."""
        return list(self._supported_languages())

    def _supported_languages(self) -> tuple[str, ...]:
        if self._reported_languages:
            return self._reported_languages
        info = get_model_registry().get_model(self._model_id)
        if info is not None and info.languages:
            return tuple(info.languages)
        entry = get_catalog_entry(self._model_id)
        if entry is not None and entry.languages:
            return entry.languages
        return self.DEFAULT_LANGUAGES

    def _result_language(self, hint: str | None) -> str:
        supported = self._supported_languages()
        if hint and hint.lower() != "auto" and hint.lower() in supported:
            return hint
        return supported[0]

    def benchmark(self, audio: NDArray[np.float32], sample_rate: int) -> float:
        """Transcribe *audio* three times and return the mean latency in seconds.

        Raises:
            SpeechError: If the model is not loaded.
        """
        if not self.is_loaded():
            raise SpeechError("Model is not loaded. Call load() first.")
        latencies = [
            self.transcribe(audio, sample_rate).latency_seconds for _ in range(_BENCHMARK_RUNS)
        ]
        return sum(latencies) / len(latencies)

    def metadata(self) -> ModelMetadata:
        """Return metadata for the loaded model.

        Raises:
            SpeechError: If no model is loaded.
        """
        if not self.is_loaded():
            raise SpeechError("Model is not loaded. Call load() first.")
        info = get_model_registry().get_model(self._model_id)
        entry = get_catalog_entry(self._model_id)
        display_name = (
            info.name if info is not None else entry.name if entry is not None else self._model_id
        )
        uses_mlx = "mlx" in self._runtime.lower()
        return ModelMetadata(
            model_size=self._model_id,
            device="metal" if uses_mlx else PHONON_DEVICE,
            compute_type="bf16" if uses_mlx else self.COMPUTE_TYPE,
            supported_languages=list(self._supported_languages()),
            model_id=self._model_id,
            engine=self.ENGINE_ID,
            display_name=display_name,
            threads=self._effective_threads,
        )
