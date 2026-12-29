"""Wire protocol (v1) between the sidecar and the voice (TTS) worker.

Frames use the shared codec in :mod:`groundcontrol_ipc.framing`. Unlike the Phonon worker, the
protocol is event driven: the sidecar sends *ops* (``{"op": ...}``) and the worker emits
*events* (``{"event": ...}``) whenever something happens, so audio can play while new text keeps
arriving. No PCM crosses the pipe: the worker synthesises and plays audio itself.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

if TYPE_CHECKING:
    from collections.abc import Mapping

PROTOCOL_VERSION: Final = 1
SAMPLE_RATE: Final = 24_000
MAX_TEXT_CHARS: Final = 2_000
MIN_SPEED: Final = 0.5
MAX_SPEED: Final = 2.0

OP_HELLO: Final = "hello"
OP_LOAD: Final = "load"
OP_SPEAK: Final = "speak"
OP_STOP: Final = "stop"
OP_SET_OUTPUT: Final = "set_output"
OP_REPLAY: Final = "replay"
OP_SHUTDOWN: Final = "shutdown"

EVENT_HELLO: Final = "hello"
EVENT_READY: Final = "ready"
EVENT_CHUNK_SYNTHESIZED: Final = "chunk_synthesized"
EVENT_UTTERANCE_STARTED: Final = "utterance_started"
EVENT_CHUNK_STARTED: Final = "chunk_started"
EVENT_LEVEL: Final = "level"
EVENT_UTTERANCE_FINISHED: Final = "utterance_finished"
EVENT_ERROR: Final = "error"

ERR_BAD_REQUEST: Final = "bad_request"
ERR_UNKNOWN_OP: Final = "unknown_op"
ERR_NOT_LOADED: Final = "not_loaded"
ERR_LOAD_FAILED: Final = "load_failed"
ERR_SYNTH_FAILED: Final = "synth_failed"
ERR_DEVICE: Final = "device_error"
ERR_PROTOCOL: Final = "protocol_error"
ERR_INTERNAL: Final = "internal_error"

GraphOptimization = Literal["basic", "all"]
GRAPH_OPTIMIZATIONS: Final[frozenset[str]] = frozenset({"basic", "all"})


class RequestError(Exception):
    """An op could not be parsed; carries the protocol error code."""

    def __init__(self, code: str, message: str) -> None:
        """Create the error with a protocol error *code* and a human-readable *message*."""
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class HelloRequest:
    """Ask the worker for its protocol and version information."""


@dataclass(frozen=True)
class LoadRequest:
    """Load the Kokoro model and voices pack, then warm up.

    Attributes:
        model_path: Absolute path of the ONNX model.
        voices_path: Absolute path of the voices pack (``.npz``).
        threads: Intra-op thread count; 0 keeps the onnxruntime default.
        graph_opt: onnxruntime graph optimisation level.
    """

    model_path: str
    voices_path: str
    threads: int
    graph_opt: GraphOptimization


@dataclass(frozen=True)
class SpeakRequest:
    """Queue one text chunk of an utterance.

    Attributes:
        utterance_id: Identifier shared by every chunk of one spoken answer.
        seq: Chunk index within the utterance, starting at 0.
        text: Text to speak; may be empty only for the final marker chunk.
        voice: Kokoro voice id.
        speed: Speaking speed (0.5-2.0).
        lang: espeak-ng language code.
        final: ``True`` for the last chunk of the utterance.
    """

    utterance_id: str
    seq: int
    text: str
    voice: str
    speed: float
    lang: str
    final: bool


@dataclass(frozen=True)
class StopRequest:
    """Stop one utterance, or every utterance when ``utterance_id`` is ``None``."""

    utterance_id: str | None


@dataclass(frozen=True)
class SetOutputRequest:
    """Select the output device (``None`` = system default) and the playback volume (0-1)."""

    device: str | None
    volume: float


@dataclass(frozen=True)
class ReplayRequest:
    """Replay the cached audio of the last finished utterance."""

    utterance_id: str


@dataclass(frozen=True)
class ShutdownRequest:
    """Stop playback and exit cleanly."""


Request = (
    HelloRequest
    | LoadRequest
    | SpeakRequest
    | StopRequest
    | SetOutputRequest
    | ReplayRequest
    | ShutdownRequest
)


def _str(header: Mapping[str, object], key: str, *, allow_empty: bool = False) -> str:
    value = header.get(key)
    if not isinstance(value, str) or (not allow_empty and not value):
        raise RequestError(ERR_BAD_REQUEST, f"{key} must be a non-empty string")
    return value


def _optional_str(header: Mapping[str, object], key: str) -> str | None:
    value = header.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise RequestError(ERR_BAD_REQUEST, f"{key} must be a non-empty string or null")
    return value


def _int(header: Mapping[str, object], key: str, *, minimum: int) -> int:
    value = header.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise RequestError(ERR_BAD_REQUEST, f"{key} must be an integer >= {minimum}")
    return value


def _float(header: Mapping[str, object], key: str, low: float, high: float) -> float:
    value = header.get(key)
    if not isinstance(value, int | float) or isinstance(value, bool):
        raise RequestError(ERR_BAD_REQUEST, f"{key} must be a number")
    number = float(value)
    if not low <= number <= high:
        raise RequestError(ERR_BAD_REQUEST, f"{key} must be between {low} and {high}")
    return number


def _bool(header: Mapping[str, object], key: str) -> bool:
    value = header.get(key)
    if not isinstance(value, bool):
        raise RequestError(ERR_BAD_REQUEST, f"{key} must be a boolean")
    return value


def _parse_load(header: Mapping[str, object]) -> LoadRequest:
    graph_opt = header.get("graph_opt", "basic")
    if graph_opt == "basic":
        level: GraphOptimization = "basic"
    elif graph_opt == "all":
        level = "all"
    else:
        raise RequestError(
            ERR_BAD_REQUEST, f"graph_opt must be one of {sorted(GRAPH_OPTIMIZATIONS)}"
        )
    return LoadRequest(
        model_path=_str(header, "model_path"),
        voices_path=_str(header, "voices_path"),
        threads=_int(header, "threads", minimum=0),
        graph_opt=level,
    )


def _parse_speak(header: Mapping[str, object]) -> SpeakRequest:
    final = _bool(header, "final")
    text = _str(header, "text", allow_empty=True)
    if not text.strip() and not final:
        raise RequestError(ERR_BAD_REQUEST, "text may only be empty for the final chunk")
    if len(text) > MAX_TEXT_CHARS:
        raise RequestError(ERR_BAD_REQUEST, f"text exceeds {MAX_TEXT_CHARS} characters")
    return SpeakRequest(
        utterance_id=_str(header, "utterance_id"),
        seq=_int(header, "seq", minimum=0),
        text=text,
        voice=_str(header, "voice"),
        speed=_float(header, "speed", MIN_SPEED, MAX_SPEED),
        lang=_str(header, "lang"),
        final=final,
    )


def parse_request(header: Mapping[str, object]) -> Request:
    """Validate a decoded frame header and return the typed request.

    Raises:
        RequestError: The op is unknown or a field is missing or invalid.
    """
    op = header.get("op")
    if op == OP_HELLO:
        return HelloRequest()
    if op == OP_LOAD:
        return _parse_load(header)
    if op == OP_SPEAK:
        return _parse_speak(header)
    if op == OP_STOP:
        return StopRequest(utterance_id=_optional_str(header, "utterance_id"))
    if op == OP_SET_OUTPUT:
        return SetOutputRequest(
            device=_optional_str(header, "device"),
            volume=_float(header, "volume", 0.0, 1.0),
        )
    if op == OP_REPLAY:
        return ReplayRequest(utterance_id=_str(header, "utterance_id"))
    if op == OP_SHUTDOWN:
        return ShutdownRequest()
    raise RequestError(ERR_UNKNOWN_OP, f"unknown op {op!r}")


def error_event(code: str, message: str, utterance_id: str | None = None) -> dict[str, object]:
    """Build an ``error`` event header."""
    event: dict[str, object] = {"event": EVENT_ERROR, "code": code, "message": message}
    if utterance_id is not None:
        event["utterance_id"] = utterance_id
    return event
