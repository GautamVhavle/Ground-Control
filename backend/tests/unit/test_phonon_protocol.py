"""Unit tests for the Phonon worker framed protocol."""

from __future__ import annotations

import io
import json
import struct

import numpy as np
import pytest

from groundcontrol_phonon_worker.protocol import (
    MAX_HEADER_BYTES,
    PROTOCOL_VERSION,
    ProtocolError,
    decode_audio,
    encode_audio,
    read_frame,
    write_frame,
)


def _raw_frame(header: bytes, payload: bytes = b"") -> io.BytesIO:
    return io.BytesIO(struct.pack("<I", len(header)) + header + payload)


class _TrickleStream(io.BytesIO):
    """Returns at most three bytes per read, like a slow pipe."""

    def read(self, size: int | None = -1) -> bytes:
        return super().read(min(size if size and size > 0 else 3, 3))


def test_protocol_version_is_one() -> None:
    assert PROTOCOL_VERSION == 1


def test_frame_round_trip_without_payload() -> None:
    buf = io.BytesIO()
    write_frame(buf, {"op": "hello"})
    buf.seek(0)
    header, payload = read_frame(buf)
    assert header == {"op": "hello"}
    assert payload == b""


def test_frame_round_trip_with_payload() -> None:
    buf = io.BytesIO()
    write_frame(buf, {"op": "transcribe", "request_id": "r1"}, b"\x00\x01\n\x1a\xff")
    buf.seek(0)
    header, payload = read_frame(buf)
    assert header == {"op": "transcribe", "request_id": "r1", "payload_bytes": 5}
    assert payload == b"\x00\x01\n\x1a\xff"


def test_header_length_prefix_is_little_endian_uint32() -> None:
    buf = io.BytesIO()
    write_frame(buf, {"op": "hello"})
    data = buf.getvalue()
    (length,) = struct.unpack("<I", data[:4])
    assert length == len(data) - 4
    assert json.loads(data[4:]) == {"op": "hello"}


def test_two_frames_are_read_in_order() -> None:
    buf = io.BytesIO()
    write_frame(buf, {"n": 1}, b"ab")
    write_frame(buf, {"n": 2})
    buf.seek(0)
    assert read_frame(buf)[0]["n"] == 1
    assert read_frame(buf)[0]["n"] == 2
    with pytest.raises(EOFError):
        read_frame(buf)


def test_short_reads_are_reassembled() -> None:
    buf = io.BytesIO()
    write_frame(buf, {"op": "x"}, b"0123456789")
    stream = _TrickleStream(buf.getvalue())
    header, payload = read_frame(stream)
    assert header["op"] == "x"
    assert payload == b"0123456789"


def test_matching_explicit_payload_bytes_is_accepted() -> None:
    buf = io.BytesIO()
    write_frame(buf, {"payload_bytes": 2}, b"ab")
    buf.seek(0)
    assert read_frame(buf)[1] == b"ab"


def test_write_rejects_mismatched_payload_bytes() -> None:
    with pytest.raises(ValueError, match="payload_bytes"):
        write_frame(io.BytesIO(), {"payload_bytes": 3}, b"ab")


def test_write_rejects_oversize_header() -> None:
    with pytest.raises(ValueError, match="MAX_HEADER_BYTES"):
        write_frame(io.BytesIO(), {"blob": "x" * MAX_HEADER_BYTES})


def test_read_clean_eof_raises_eoferror() -> None:
    with pytest.raises(EOFError):
        read_frame(io.BytesIO())


def test_read_truncated_length_prefix() -> None:
    with pytest.raises(ProtocolError, match="length"):
        read_frame(io.BytesIO(b"\x05\x00"))


def test_read_oversize_header() -> None:
    stream = io.BytesIO(struct.pack("<I", MAX_HEADER_BYTES + 1))
    with pytest.raises(ProtocolError, match="exceeds"):
        read_frame(stream)


def test_read_truncated_header() -> None:
    stream = io.BytesIO(struct.pack("<I", 50) + b'{"op":')
    with pytest.raises(ProtocolError, match="truncated header"):
        read_frame(stream)


def test_read_truncated_payload() -> None:
    with pytest.raises(ProtocolError, match="truncated payload"):
        read_frame(_raw_frame(b'{"payload_bytes":10}', b"abc"))


@pytest.mark.parametrize("raw", [b"{not json", b"\xff\xfe"])
def test_read_bad_json(raw: bytes) -> None:
    with pytest.raises(ProtocolError, match="JSON"):
        read_frame(_raw_frame(raw))


def test_read_non_object_header() -> None:
    with pytest.raises(ProtocolError, match="object"):
        read_frame(_raw_frame(b"[1,2]"))


@pytest.mark.parametrize("value", ["3", -1, True, 1.5, 1 << 40])
def test_read_invalid_payload_bytes(value: object) -> None:
    raw = json.dumps({"payload_bytes": value}).encode()
    with pytest.raises(ProtocolError, match="payload_bytes"):
        read_frame(_raw_frame(raw))


def test_audio_round_trip_equality() -> None:
    audio = np.random.default_rng(7).uniform(-1, 1, 1234).astype(np.float32)
    data = encode_audio(audio)
    assert len(data) == audio.size * 4
    decoded = decode_audio(data, audio.size)
    assert decoded.dtype == np.float32
    np.testing.assert_array_equal(decoded, audio)
    assert decoded.flags.writeable


def test_encode_audio_converts_dtype_and_flattens() -> None:
    audio = np.arange(6, dtype=np.float64).reshape(2, 3)
    decoded = decode_audio(encode_audio(audio), 6)
    np.testing.assert_array_equal(decoded, np.arange(6, dtype=np.float32))


def test_decode_audio_rejects_length_mismatch() -> None:
    with pytest.raises(ProtocolError, match="sample count"):
        decode_audio(b"\x00" * 7, 2)


def test_decode_audio_rejects_negative_samples() -> None:
    with pytest.raises(ProtocolError, match="sample count"):
        decode_audio(b"", -1)
