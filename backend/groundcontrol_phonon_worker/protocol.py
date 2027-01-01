"""Framed stdin/stdout wire protocol (v1) between the sidecar and the Phonon-2 worker.

A frame is a 4-byte little-endian ``uint32`` header length, a UTF-8 JSON object header, and an
optional binary payload of exactly ``header["payload_bytes"]`` bytes. Audio travels as
little-endian float32 mono samples. The frame codec lives in :mod:`groundcontrol_ipc.framing`; this
module depends on it, the standard library and numpy only, so the main sidecar and the worker can
share it without pulling in torch or fermion.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final, Literal, NotRequired, TypedDict

import numpy as np

# Re-exported so existing callers keep importing the codec from this module.
from groundcontrol_ipc.framing import MAX_HEADER_BYTES as MAX_HEADER_BYTES
from groundcontrol_ipc.framing import MAX_PAYLOAD_BYTES as MAX_PAYLOAD_BYTES
from groundcontrol_ipc.framing import PAYLOAD_KEY as PAYLOAD_KEY
from groundcontrol_ipc.framing import ProtocolError as ProtocolError
from groundcontrol_ipc.framing import read_frame as read_frame
from groundcontrol_ipc.framing import write_frame as write_frame

if TYPE_CHECKING:
    from numpy.typing import NDArray

PROTOCOL_VERSION: Final = 1
SAMPLE_RATE: Final = 16_000
AUDIO_DTYPE: Final = "<f4"
BYTES_PER_SAMPLE: Final = 4

OP_HELLO: Final = "hello"
OP_LOAD: Final = "load"
OP_TRANSCRIBE: Final = "transcribe"
OP_POLISH: Final = "polish"
OP_POLISH_UNLOAD: Final = "polish_unload"
OP_SHUTDOWN: Final = "shutdown"

ERR_BAD_REQUEST: Final = "bad_request"
ERR_UNKNOWN_OP: Final = "unknown_op"
ERR_NOT_LOADED: Final = "not_loaded"
ERR_LOAD_FAILED: Final = "load_failed"
ERR_TRANSCRIBE_FAILED: Final = "transcribe_failed"
ERR_POLISH_FAILED: Final = "polish_failed"
ERR_PROTOCOL: Final = "protocol_error"
ERR_INTERNAL: Final = "internal_error"


class HelloRequest(TypedDict):
    """Request ``hello``: no fields besides ``op``."""

    op: Literal["hello"]


class LoadRequest(TypedDict):
    """Request ``load``: model directory and CPU thread count (0 = worker default)."""

    op: Literal["load"]
    model_dir: str
    threads: int


class TranscribeRequest(TypedDict):
    """Request ``transcribe``: float32 LE mono samples follow as the frame payload."""

    op: Literal["transcribe"]
    request_id: str
    sample_rate: int
    samples: int
    payload_bytes: int
    language: NotRequired[str]


class ShutdownRequest(TypedDict):
    """Request ``shutdown``: no fields besides ``op``."""

    op: Literal["shutdown"]


class PolishRequest(TypedDict):
    """Request polish: run the on-device MLX language model over chat messages."""

    op: Literal["polish"]
    model_dir: str
    messages: list[dict[str, str]]
    max_tokens: int
    temperature: float


class ErrorDetail(TypedDict):
    """Machine-readable error type plus a human-readable message."""

    type: str
    message: str


class ErrorResponse(TypedDict):
    """Any failed request; ``request_id`` is echoed for ``transcribe`` when it was readable."""

    ok: Literal[False]
    error: ErrorDetail
    request_id: NotRequired[str]


class HelloResponse(TypedDict):
    """Successful ``hello``; ``fermion_version`` is null when fermion is not importable."""

    ok: Literal[True]
    protocol: int
    worker_version: str
    fermion_version: str | None


class LoadResponse(TypedDict):
    """Successful ``load`` with the runtime facts reported by the model."""

    ok: Literal[True]
    load_ms: int
    threads: int
    kernel_tier: str
    runtime: str
    languages: NotRequired[list[str]]


class TimedText(TypedDict):
    """A segment or word with start/end offsets in seconds from the start of the audio."""

    text: str
    start: float
    end: float


class TranscribeResponse(TypedDict):
    """Successful ``transcribe``."""

    ok: Literal[True]
    request_id: str
    text: str
    decode_ms: int
    audio_seconds: float
    segments: list[TimedText]
    words: list[TimedText]
    truncated: bool
    language: NotRequired[str]


class ShutdownResponse(TypedDict):
    """Successful ``shutdown``; the worker exits with code 0 right after sending it."""

    ok: Literal[True]


class PolishResponse(TypedDict):
    """Successful polish with generated text and timings in milliseconds."""

    ok: Literal[True]
    text: str
    latency_ms: int
    load_ms: int


def encode_audio(audio: NDArray[np.floating]) -> bytes:
    """Encode audio as little-endian float32 mono bytes (any shape is flattened)."""
    return np.ascontiguousarray(audio, dtype=AUDIO_DTYPE).reshape(-1).tobytes()


def decode_audio(data: bytes, samples: int) -> NDArray[np.float32]:
    """Decode ``samples`` little-endian float32 values into a writable array.

    Raises:
        ProtocolError: ``samples`` is negative or does not match ``len(data)``.
    """
    if samples < 0 or len(data) != samples * BYTES_PER_SAMPLE:
        raise ProtocolError("audio payload length does not match the sample count")
    return np.frombuffer(data, dtype=AUDIO_DTYPE).astype(np.float32)
