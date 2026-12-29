"""Inter-process communication helpers shared by the sidecar and its worker processes.

Exported symbols
----------------
read_frame, write_frame
    Length-prefixed JSON-header frame codec.
ProtocolError
    Raised for malformed frames.
MAX_HEADER_BYTES, MAX_PAYLOAD_BYTES, PAYLOAD_KEY
    Frame limits and the header key that carries the payload length.
"""

from __future__ import annotations

from groundcontrol_ipc.framing import (
    MAX_HEADER_BYTES,
    MAX_PAYLOAD_BYTES,
    PAYLOAD_KEY,
    ProtocolError,
    read_frame,
    write_frame,
)

__all__ = [
    "MAX_HEADER_BYTES",
    "MAX_PAYLOAD_BYTES",
    "PAYLOAD_KEY",
    "ProtocolError",
    "read_frame",
    "write_frame",
]
