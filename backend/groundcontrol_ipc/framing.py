"""Length-prefixed frame codec shared by the sidecar and its worker processes.

A frame is a 4-byte little-endian ``uint32`` header length, a UTF-8 JSON object header, and an
optional binary payload of exactly ``header["payload_bytes"]`` bytes. This module depends on
the standard library only, so every worker can import it without pulling in the sidecar.
"""

from __future__ import annotations

import json
import struct
from typing import TYPE_CHECKING, BinaryIO, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

MAX_HEADER_BYTES: Final = 1 << 20
MAX_PAYLOAD_BYTES: Final = 1 << 30
PAYLOAD_KEY: Final = "payload_bytes"

_LENGTH_STRUCT: Final = struct.Struct("<I")


class ProtocolError(Exception):
    """Raised when the byte stream does not contain a well-formed frame."""


def write_frame(stream: BinaryIO, header: Mapping[str, object], payload: bytes = b"") -> None:
    """Write one frame and flush; ``payload_bytes`` is derived from ``payload``.

    Raises:
        ValueError: ``header`` already carries a conflicting ``payload_bytes``, or the encoded
            header or payload exceeds its limit.
    """
    full: dict[str, object] = dict(header)
    if PAYLOAD_KEY in full and full[PAYLOAD_KEY] != len(payload):
        raise ValueError(f"{PAYLOAD_KEY} does not match the payload length")
    if payload:
        full[PAYLOAD_KEY] = len(payload)
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise ValueError("payload exceeds MAX_PAYLOAD_BYTES")
    encoded = json.dumps(full, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(encoded) > MAX_HEADER_BYTES:
        raise ValueError("header exceeds MAX_HEADER_BYTES")
    stream.write(_LENGTH_STRUCT.pack(len(encoded)) + encoded + payload)
    stream.flush()


def _read_exact(stream: BinaryIO, size: int) -> bytes:
    """Read up to ``size`` bytes, looping over short reads; fewer bytes means EOF."""
    chunks: list[bytes] = []
    remaining = size
    while remaining > 0:
        chunk = stream.read(remaining)
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def read_frame(stream: BinaryIO) -> tuple[dict[str, object], bytes]:
    """Read one frame and return ``(header, payload)``.

    Raises:
        EOFError: the stream ended cleanly before the first byte of a frame.
        ProtocolError: short read, oversize header, invalid JSON, non-object header, or an
            invalid ``payload_bytes`` value.
    """
    prefix = _read_exact(stream, _LENGTH_STRUCT.size)
    if not prefix:
        raise EOFError("stream closed")
    if len(prefix) != _LENGTH_STRUCT.size:
        raise ProtocolError("truncated header length")
    (header_len,) = _LENGTH_STRUCT.unpack(prefix)
    if header_len > MAX_HEADER_BYTES:
        raise ProtocolError(f"header of {header_len} bytes exceeds the {MAX_HEADER_BYTES} limit")
    raw = _read_exact(stream, header_len)
    if len(raw) != header_len:
        raise ProtocolError("truncated header")
    try:
        parsed: object = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError("header is not valid UTF-8 JSON") from exc
    if not isinstance(parsed, dict):
        raise ProtocolError("header is not a JSON object")
    header: dict[str, object] = {str(k): v for k, v in parsed.items()}  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    payload_len = header.get(PAYLOAD_KEY, 0)
    if (
        not isinstance(payload_len, int)
        or isinstance(payload_len, bool)
        or not 0 <= payload_len <= MAX_PAYLOAD_BYTES
    ):
        raise ProtocolError(f"invalid {PAYLOAD_KEY}")
    payload = _read_exact(stream, payload_len)
    if len(payload) != payload_len:
        raise ProtocolError("truncated payload")
    return header, payload
