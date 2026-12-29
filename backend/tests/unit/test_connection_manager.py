"""Unit tests for ``ConnectionManager`` broadcast behaviour."""

from __future__ import annotations

import asyncio
import time
from typing import cast
from unittest.mock import MagicMock

import pytest
from fastapi import WebSocket, WebSocketDisconnect
from loguru import logger
from uvicorn.protocols.utils import ClientDisconnected
from websockets.exceptions import ConnectionClosed

from groundcontrol.api.models import WebSocketMessage, WebSocketMessageType
from groundcontrol.api.routes.websocket import ConnectionManager

pytestmark = pytest.mark.unit


class FakeSocket:
    """Minimal stand-in for a Starlette WebSocket."""

    def __init__(
        self,
        send_delays: list[float] | None = None,
        send_error: Exception | None = None,
        close_error: Exception | None = None,
    ) -> None:
        self.send_delays = list(send_delays or [])
        self.send_error = send_error
        self.close_error = close_error
        self.received: list[str] = []
        self.closed = False
        self.active_sends = 0
        self.max_active_sends = 0

    async def accept(self) -> None:
        """Accept the connection."""

    async def send_text(self, payload: str) -> None:
        """Record *payload* after the configured delay."""
        self.active_sends += 1
        self.max_active_sends = max(self.max_active_sends, self.active_sends)
        try:
            if self.send_error is not None:
                raise self.send_error
            if self.send_delays:
                await asyncio.sleep(self.send_delays.pop(0))
            self.received.append(payload)
        finally:
            self.active_sends -= 1

    async def close(self) -> None:
        """Record that the socket was closed."""
        self.closed = True
        if self.close_error is not None:
            raise self.close_error


def _msg(text: str) -> WebSocketMessage:
    return WebSocketMessage(type=WebSocketMessageType.STATUS_UPDATE, payload={"n": text})


async def _connect(manager: ConnectionManager, socket: FakeSocket) -> WebSocket:
    ws = cast("WebSocket", socket)
    await manager.connect(ws)
    return ws


async def test_slow_client_does_not_delay_others_and_is_removed() -> None:
    manager = ConnectionManager(send_timeout_s=0.2)
    slow, fast = FakeSocket(send_delays=[5.0]), FakeSocket()
    slow_ws = await _connect(manager, slow)
    fast_ws = await _connect(manager, fast)

    started = time.monotonic()
    await manager.broadcast(_msg("a"))
    elapsed = time.monotonic() - started

    assert elapsed < 1.0
    assert len(fast.received) == 1
    assert slow.received == []
    assert slow.closed
    assert slow_ws not in manager._connections
    assert fast_ws in manager._connections
    assert slow_ws not in manager._send_locks


async def test_overlapping_broadcasts_arrive_in_order_without_concurrent_sends() -> None:
    manager = ConnectionManager(send_timeout_s=1.0)
    client = FakeSocket(send_delays=[0.15, 0.0])
    await _connect(manager, client)
    first, second = _msg("first"), _msg("second")

    await asyncio.gather(manager.broadcast(first), manager.broadcast(second))

    assert client.received == [first.model_dump_json(), second.model_dump_json()]
    assert client.max_active_sends == 1


@pytest.mark.parametrize(
    "error",
    [
        WebSocketDisconnect(),
        RuntimeError("closed"),
        OSError("broken pipe"),
        ClientDisconnected(),
        ConnectionClosed(None, None),
    ],
)
async def test_failing_client_is_removed_and_others_still_receive(error: Exception) -> None:
    manager = ConnectionManager()
    bad, good = FakeSocket(send_error=error), FakeSocket()
    bad_ws = await _connect(manager, bad)
    await _connect(manager, good)

    await manager.broadcast(_msg("a"))

    assert bad_ws not in manager._connections
    assert len(good.received) == 1


async def test_unexpected_send_error_is_logged_and_client_dropped() -> None:
    manager = ConnectionManager()
    bad, good = FakeSocket(send_error=ValueError("boom")), FakeSocket()
    bad_ws = await _connect(manager, bad)
    good_ws = await _connect(manager, good)
    records: list[str] = []
    sink_id = logger.add(lambda m: records.append(str(m)), level="WARNING")
    try:
        await manager.broadcast(_msg("a"))
    finally:
        logger.remove(sink_id)

    assert bad.closed
    assert bad_ws not in manager._connections
    assert good_ws in manager._connections
    assert len(good.received) == 1
    assert any("Unexpected WebSocket send failure" in r and "ValueError" in r for r in records)


async def test_close_raising_disconnect_does_not_escape_broadcast() -> None:
    manager = ConnectionManager()
    bad = FakeSocket(send_error=OSError("reset"), close_error=WebSocketDisconnect())
    bad_ws = await _connect(manager, bad)

    await manager.broadcast(_msg("a"))

    assert bad_ws not in manager._connections


async def test_close_failure_still_drops_client() -> None:
    manager = ConnectionManager()
    bad = FakeSocket(send_error=RuntimeError("closed"), close_error=RuntimeError("already closed"))
    bad_ws = await _connect(manager, bad)

    await manager.broadcast(_msg("a"))

    assert bad.closed
    assert bad_ws not in manager._connections


async def test_disconnect_is_idempotent() -> None:
    manager = ConnectionManager()
    ws = await _connect(manager, FakeSocket())
    await manager.broadcast(_msg("a"))
    assert ws in manager._send_locks

    manager.disconnect(ws)
    manager.disconnect(ws)

    assert manager._connections == []
    assert manager._send_locks == {}


async def test_broadcast_without_connections_skips_serialisation() -> None:
    manager = ConnectionManager()
    message = MagicMock(spec=WebSocketMessage)

    await manager.broadcast(message)

    message.model_dump_json.assert_not_called()


async def test_broadcast_from_thread_skips_scheduling_without_connections() -> None:
    manager = ConnectionManager()
    loop = MagicMock(spec=asyncio.AbstractEventLoop)

    manager.broadcast_from_thread(_msg("a"), loop)

    loop.call_soon_threadsafe.assert_not_called()


async def test_broadcast_from_thread_delivers_to_connected_clients() -> None:
    manager = ConnectionManager()
    client = FakeSocket()
    await _connect(manager, client)
    loop = asyncio.get_running_loop()
    message = _msg("a")

    await asyncio.to_thread(manager.broadcast_from_thread, message, loop)
    for _ in range(50):
        if client.received:
            break
        await asyncio.sleep(0.01)

    assert client.received == [message.model_dump_json()]
