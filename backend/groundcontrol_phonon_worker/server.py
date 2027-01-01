"""Request loop of the Phonon-2 worker: hello / load / transcribe / shutdown over framed pipes."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Final, Protocol

from loguru import logger

from groundcontrol_phonon_worker.protocol import (
    ERR_BAD_REQUEST,
    ERR_INTERNAL,
    ERR_LOAD_FAILED,
    ERR_NOT_LOADED,
    ERR_POLISH_FAILED,
    ERR_PROTOCOL,
    ERR_TRANSCRIBE_FAILED,
    ERR_UNKNOWN_OP,
    OP_HELLO,
    OP_LOAD,
    OP_POLISH,
    OP_POLISH_UNLOAD,
    OP_SHUTDOWN,
    OP_TRANSCRIBE,
    PROTOCOL_VERSION,
    SAMPLE_RATE,
    ErrorResponse,
    HelloResponse,
    LoadResponse,
    ProtocolError,
    ShutdownResponse,
    TimedText,
    TranscribeResponse,
    decode_audio,
    read_frame,
    write_frame,
)

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

_UNKNOWN: Final = "unknown"
_FAILURE_TYPES: Final[Mapping[str, str]] = {
    OP_LOAD: ERR_LOAD_FAILED,
    OP_TRANSCRIBE: ERR_TRANSCRIBE_FAILED,
    OP_POLISH: ERR_POLISH_FAILED,
}


def _clear_mlx_allocator_cache() -> None:
    """Release freed Metal buffers without touching loaded model weights."""
    try:
        import mlx.core as mx

        mx.clear_cache()
    except Exception:
        return


class TranscriptLike(Protocol):
    """The slice of ``fermion`` ``Transcript`` the worker reads."""

    @property
    def text(self) -> str:
        """Transcript text (windows joined with single spaces)."""
        ...

    @property
    def audio_seconds(self) -> float:
        """Duration of the decoded audio in seconds."""
        ...

    @property
    def segments(self) -> Sequence[Mapping[str, object]]:
        """Sentence- or pause-sized segments with ``text``, ``start``, ``end``."""
        ...

    @property
    def words(self) -> Sequence[Mapping[str, object]]:
        """Words with ``text``, ``start``, ``end``."""
        ...

    @property
    def truncated(self) -> bool:
        """True when any window exhausted its token budget."""
        ...


class SpeechModelLike(Protocol):
    """A loaded speech model (``fermion`` ``SpeechModel`` or a test double)."""

    def transcribe_array_detailed(self, audio: NDArray[np.float32]) -> TranscriptLike:
        """Transcribe 16 kHz mono float32 audio."""
        ...

    def describe(self) -> Mapping[str, object]:
        """Runtime facts (threads, runtime string, kernel tier)."""
        ...


ModelLoader = Callable[[Path, int], SpeechModelLike]


class _RequestError(Exception):
    """A request the worker refuses; becomes an ``{ok: false}`` response."""

    def __init__(self, error_type: str, message: str) -> None:
        super().__init__(message)
        self.error_type = error_type


def _error_response(error_type: str, message: str, request_id: str | None = None) -> ErrorResponse:
    response: ErrorResponse = {"ok": False, "error": {"type": error_type, "message": message}}
    if request_id is not None:
        response["request_id"] = request_id
    return response


def _as_float(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("expected a number")
    return float(value)


def _timed_text(item: Mapping[str, object]) -> TimedText:
    return {
        "text": str(item["text"]),
        "start": _as_float(item["start"]),
        "end": _as_float(item["end"]),
    }


def _int_field(header: Mapping[str, object], key: str, default: int | None = None) -> int:
    value = header.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise _RequestError(ERR_BAD_REQUEST, f"{key} must be an integer")
    return value


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


class WorkerServer:
    """Serves protocol v1 requests from ``instream`` and writes responses to ``outstream``."""

    def __init__(
        self,
        loader: ModelLoader,
        instream: BinaryIO,
        outstream: BinaryIO,
        *,
        worker_version: str = _UNKNOWN,
        fermion_version: str | None = None,
    ) -> None:
        """Create a server; ``loader(model_dir, threads)`` builds the speech model on ``load``."""
        self._loader = loader
        self._in = instream
        self._out = outstream
        self._worker_version = worker_version
        self._fermion_version = fermion_version
        self._model: SpeechModelLike | None = None
        self._polisher: object | None = None

    def serve_forever(self) -> int:
        """Handle requests until ``shutdown`` or EOF; return the process exit code.

        Returns 0 on ``shutdown`` and on a clean EOF, 1 when the stream is corrupt or the
        response pipe is gone.
        """
        while True:
            try:
                header, payload = read_frame(self._in)
            except EOFError:
                logger.info("Worker input closed; exiting")
                return 0
            except ProtocolError as exc:
                logger.error("Corrupt request stream; exiting", error=str(exc))
                self._send(_error_response(ERR_PROTOCOL, str(exc)))
                return 1
            response, stop = self._dispatch(header, payload)
            if not self._send(response):
                return 1
            if stop:
                logger.info("Worker shutdown requested; exiting")
                return 0

    def _send(self, response: Mapping[str, object]) -> bool:
        """Write one response frame; return False when the pipe is unusable."""
        try:
            try:
                write_frame(self._out, response)
            except ValueError as exc:
                logger.error("Response could not be framed", error=str(exc))
                write_frame(self._out, _error_response(ERR_INTERNAL, str(exc)))
        except (OSError, ValueError):
            logger.exception("Failed to write the response frame")
            return False
        return True

    def _dispatch(
        self, header: Mapping[str, object], payload: bytes
    ) -> tuple[Mapping[str, object], bool]:
        """Run one request; return the response and whether the loop should stop."""
        op = header.get("op")
        raw_id = header.get("request_id")
        request_id = raw_id if isinstance(raw_id, str) else None
        try:
            if op == OP_HELLO:
                return self._hello(), False
            if op == OP_LOAD:
                return self._load(header), False
            if op == OP_TRANSCRIBE:
                return self._transcribe(header, payload), False
            if op == OP_POLISH:
                return self._polish(header), False
            if op == OP_POLISH_UNLOAD:
                self._polisher = None
                return {"ok": True}, False
            if op == OP_SHUTDOWN:
                shutdown: ShutdownResponse = {"ok": True}
                return shutdown, True
            raise _RequestError(ERR_UNKNOWN_OP, "unknown op")
        except _RequestError as exc:
            logger.warning("Request rejected", op=str(op), error_type=exc.error_type)
            return _error_response(exc.error_type, str(exc), request_id), False
        # fermion signals a bad model directory with SystemExit, which must not kill the worker.
        except (Exception, SystemExit) as exc:
            logger.exception("Request failed", op=str(op))
            error_type = _FAILURE_TYPES.get(str(op), ERR_INTERNAL)
            message = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
            return _error_response(error_type, message, request_id), False

    def _hello(self) -> HelloResponse:
        return {
            "ok": True,
            "protocol": PROTOCOL_VERSION,
            "worker_version": self._worker_version,
            "fermion_version": self._fermion_version,
        }

    def _load(self, header: Mapping[str, object]) -> LoadResponse:
        model_dir = header.get("model_dir")
        if not isinstance(model_dir, str) or not model_dir:
            raise _RequestError(ERR_BAD_REQUEST, "model_dir must be a non-empty string")
        threads = _int_field(header, "threads", 0)
        if threads < 0:
            raise _RequestError(ERR_BAD_REQUEST, "threads must not be negative")

        previous = self._model
        if previous is not None:
            close = getattr(previous, "close", None)
            if callable(close):
                close()
        self._model = None
        started = time.perf_counter()
        model = self._loader(Path(model_dir), threads)
        load_ms = _elapsed_ms(started)
        self._model = model

        info = model.describe()
        reported_threads = info.get("threads")
        packed = info.get("packed")
        tier = packed.get("tier") if isinstance(packed, Mapping) else None  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]
        runtime = info.get("runtime")
        logger.info("Speech model loaded", load_ms=load_ms, threads=threads)
        response: LoadResponse = {
            "ok": True,
            "load_ms": load_ms,
            "threads": reported_threads
            if isinstance(reported_threads, int) and not isinstance(reported_threads, bool)
            else threads,
            "kernel_tier": tier if isinstance(tier, str) else _UNKNOWN,
            "runtime": runtime if isinstance(runtime, str) else _UNKNOWN,
        }
        raw_languages = info.get("languages")
        if isinstance(raw_languages, (list, tuple)) and all(
            isinstance(item, str) for item in raw_languages
        ):
            response["languages"] = [str(item) for item in raw_languages]
        return response

    def _transcribe(self, header: Mapping[str, object], payload: bytes) -> TranscribeResponse:
        model = self._model
        if model is None:
            raise _RequestError(ERR_NOT_LOADED, "no model is loaded")
        request_id = header.get("request_id")
        if not isinstance(request_id, str):
            raise _RequestError(ERR_BAD_REQUEST, "request_id must be a string")
        if _int_field(header, "sample_rate", SAMPLE_RATE) != SAMPLE_RATE:
            raise _RequestError(ERR_BAD_REQUEST, f"sample_rate must be {SAMPLE_RATE}")
        samples = _int_field(header, "samples")
        if samples <= 0:
            raise _RequestError(ERR_BAD_REQUEST, "samples must be positive")
        try:
            audio = decode_audio(payload, samples)
        except ProtocolError as exc:
            raise _RequestError(ERR_BAD_REQUEST, str(exc)) from exc

        started = time.perf_counter()
        raw_language = header.get("language")
        language = raw_language.strip() if isinstance(raw_language, str) else ""
        if language and getattr(model, "supports_language", False):
            model_with_language: Any = model
            transcript = model_with_language.transcribe_array_detailed(audio, language=language)
        else:
            transcript = model.transcribe_array_detailed(audio)
        decode_ms = _elapsed_ms(started)

        words = [_timed_text(word) for word in transcript.words]
        logger.debug(
            "Transcription decoded",
            request_id=request_id,
            audio_seconds=transcript.audio_seconds,
            decode_ms=decode_ms,
            words=len(words),
        )
        response: TranscribeResponse = {
            "ok": True,
            "request_id": request_id,
            "text": transcript.text,
            "decode_ms": decode_ms,
            "audio_seconds": float(transcript.audio_seconds),
            "segments": [_timed_text(segment) for segment in transcript.segments],
            "words": words,
            "truncated": bool(transcript.truncated),
        }
        transcript_language = getattr(transcript, "language", None)
        if isinstance(transcript_language, str) and transcript_language:
            response["language"] = transcript_language
        # Drop the transcript and its decoder intermediates before clearing Metal's
        # reusable-buffer cache. Clearing while they are still referenced leaves most
        # of the first warm-up allocation resident until a later request.
        del transcript
        _clear_mlx_allocator_cache()
        return response

    def _polish(self, header: Mapping[str, object]) -> Mapping[str, object]:
        """Run the optional on-device MLX polish model over a chat message list."""
        model_dir = header.get("model_dir")
        if not isinstance(model_dir, str) or not model_dir:
            raise _RequestError(ERR_BAD_REQUEST, "model_dir must be a non-empty string")
        raw_messages = header.get("messages")
        if not isinstance(raw_messages, list) or not raw_messages:
            raise _RequestError(ERR_BAD_REQUEST, "messages must be a non-empty list")
        messages: list[dict[str, str]] = []
        for item in raw_messages:
            if not isinstance(item, Mapping):
                raise _RequestError(ERR_BAD_REQUEST, "each message must be an object")
            role = item.get("role")
            content = item.get("content")
            if not isinstance(role, str) or not isinstance(content, str):
                raise _RequestError(ERR_BAD_REQUEST, "message role and content must be strings")
            messages.append({"role": role, "content": content})
        max_tokens = _int_field(header, "max_tokens", 192)
        if max_tokens <= 0:
            raise _RequestError(ERR_BAD_REQUEST, "max_tokens must be positive")
        raw_temperature = header.get("temperature", 0.0)
        if isinstance(raw_temperature, bool) or not isinstance(raw_temperature, (int, float)):
            raise _RequestError(ERR_BAD_REQUEST, "temperature must be a number")

        from groundcontrol_phonon_worker.mlx_polish import MlxPolisher

        model_path = Path(model_dir)
        polisher = self._polisher
        if not isinstance(polisher, MlxPolisher) or polisher.model_dir != model_path:
            polisher = MlxPolisher(model_path)
            self._polisher = polisher
        try:
            text, latency_ms, load_ms = polisher.generate(
                messages,
                max_tokens=max_tokens,
                temperature=float(raw_temperature),
            )
        finally:
            _clear_mlx_allocator_cache()
        return {
            "ok": True,
            "text": text,
            "latency_ms": latency_ms,
            "load_ms": load_ms,
        }
