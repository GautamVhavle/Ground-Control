"""Unit tests for the shared frame codec in groundcontrol_ipc.framing.

The Phonon protocol tests exercise the same codec through its re-exports; these tests pin the
codec contract at its own module boundary.
"""

from __future__ import annotations

import io
import struct

import pytest

from groundcontrol_ipc import framing
from groundcontrol_ipc.framing import (
    MAX_HEADER_BYTES,
    PAYLOAD_KEY,
    ProtocolError,
    read_frame,
    write_frame,
)

pytestmark = pytest.mark.unit


class _TrickleStream(io.BytesIO):
    """Returns at most one byte per read to exercise short-read reassembly."""

    def read(self, size: int | None = -1, /) -> bytes:
        return super().read(1 if size is None or size < 0 else min(size, 1))


def _raw(header: bytes, payload: bytes = b"") -> io.BytesIO:
    return io.BytesIO(struct.pack("<I", len(header)) + header + payload)


def test_round_trip_with_and_without_payload() -> None:
    buf = io.BytesIO()
    write_frame(buf, {"event": "hello", "n": 1})
    write_frame(buf, {"event": "data"}, b"\x00\xff")
    buf.seek(0)
    assert read_frame(buf) == ({"event": "hello", "n": 1}, b"")
    assert read_frame(buf) == ({"event": "data", PAYLOAD_KEY: 2}, b"\x00\xff")
    with pytest.raises(EOFError):
        read_frame(buf)


def test_empty_payload_omits_payload_key() -> None:
    buf = io.BytesIO()
    write_frame(buf, {"a": 1})
    assert PAYLOAD_KEY.encode() not in buf.getvalue()


def test_explicit_zero_payload_bytes_is_accepted() -> None:
    buf = io.BytesIO()
    write_frame(buf, {PAYLOAD_KEY: 0})
    buf.seek(0)
    assert read_frame(buf) == ({PAYLOAD_KEY: 0}, b"")


def test_short_reads_are_reassembled() -> None:
    buf = io.BytesIO()
    write_frame(buf, {"k": "v"}, b"payload")
    header, payload = read_frame(_TrickleStream(buf.getvalue()))
    assert header["k"] == "v"
    assert payload == b"payload"


def test_write_rejects_conflicting_payload_bytes() -> None:
    with pytest.raises(ValueError, match=PAYLOAD_KEY):
        write_frame(io.BytesIO(), {PAYLOAD_KEY: 5}, b"ab")


def test_write_rejects_oversize_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(framing, "MAX_PAYLOAD_BYTES", 1)
    with pytest.raises(ValueError, match="MAX_PAYLOAD_BYTES"):
        write_frame(io.BytesIO(), {}, b"ab")


def test_write_rejects_oversize_header() -> None:
    with pytest.raises(ValueError, match="MAX_HEADER_BYTES"):
        write_frame(io.BytesIO(), {"blob": "x" * MAX_HEADER_BYTES})


def test_write_rejects_nan() -> None:
    with pytest.raises(ValueError):
        write_frame(io.BytesIO(), {"x": float("nan")})


@pytest.mark.parametrize(
    ("stream", "message"),
    [
        (io.BytesIO(b"\x01\x00"), "truncated header length"),
        (io.BytesIO(struct.pack("<I", MAX_HEADER_BYTES + 1)), "exceeds"),
        (io.BytesIO(struct.pack("<I", 10) + b"{}"), "truncated header"),
        (_raw(b"\xff\xfe"), "not valid UTF-8 JSON"),
        (_raw(b"{not json"), "not valid UTF-8 JSON"),
        (_raw(b'"text"'), "not a JSON object"),
        (_raw(b'{"payload_bytes":"3"}'), "invalid payload_bytes"),
        (_raw(b'{"payload_bytes":true}'), "invalid payload_bytes"),
        (_raw(b'{"payload_bytes":-1}'), "invalid payload_bytes"),
        (_raw(b'{"payload_bytes":4}', b"ab"), "truncated payload"),
    ],
)
def test_read_rejects_malformed_frames(stream: io.BytesIO, message: str) -> None:
    with pytest.raises(ProtocolError, match=message):
        read_frame(stream)
