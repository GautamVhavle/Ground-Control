"""WebSocket endpoint for real-time GUI communication.

Also exports :class:`ConnectionManager`, a module-level singleton that lets
background threads broadcast messages to all connected clients via
``asyncio.run_coroutine_threadsafe``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from typing import Final

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from loguru import logger
from websockets.exceptions import ConnectionClosed

from groundcontrol.api.models import WebSocketMessage, WebSocketMessageType

router = APIRouter()

_SEND_TIMEOUT_S: Final[float] = 1.0
_CLOSE_TIMEOUT_S: Final[float] = 1.0
# Uvicorn maps closed sockets to OSError (ClientDisconnected) and Starlette to WebSocketDisconnect.
_CLIENT_GONE_ERRORS: Final = (
    TimeoutError,
    WebSocketDisconnect,
    ConnectionClosed,
    RuntimeError,
    OSError,
)


class ConnectionManager:
    """Tracks active WebSocket connections and provides a broadcast helper.

    Designed for use from both async route handlers and background threads
    (via :meth:`broadcast_from_thread`).
    """

    def __init__(self, send_timeout_s: float = _SEND_TIMEOUT_S) -> None:
        """Initialise with an empty connection set.

        Args:
            send_timeout_s: Per-client send deadline; slower clients are dropped.
        """
        self._connections: list[WebSocket] = []
        self._send_locks: dict[WebSocket, asyncio.Lock] = {}
        self._send_timeout_s = send_timeout_s

    async def connect(self, websocket: WebSocket) -> None:
        """Accept *websocket* and register it."""
        await websocket.accept()
        self._connections.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove *websocket* from the connection set (idempotent)."""
        with contextlib.suppress(ValueError):
            self._connections.remove(websocket)
        self._send_locks.pop(websocket, None)

    async def _send(self, websocket: WebSocket, payload: str) -> None:
        """Send *payload* to one client, dropping the client if the send fails."""
        # Starlette sockets are not safe for concurrent sends; the FIFO lock keeps per-client order.
        if websocket not in self._connections:
            return
        lock = self._send_locks.setdefault(websocket, asyncio.Lock())
        async with lock:
            if websocket not in self._connections:
                return
            try:
                await asyncio.wait_for(websocket.send_text(payload), timeout=self._send_timeout_s)
            except _CLIENT_GONE_ERRORS as exc:
                logger.debug("Dropping WebSocket client after failed send: {!r}", exc)
                await self._drop(websocket)

    async def _drop(self, websocket: WebSocket) -> None:
        """Unregister *websocket* and close it on a best-effort basis."""
        # Remove first so queued sends for this client skip it.
        self.disconnect(websocket)
        await self._close_quietly(websocket)

    async def _close_quietly(self, websocket: WebSocket) -> None:
        """Best-effort close of a socket that failed a send."""
        try:
            await asyncio.wait_for(websocket.close(), timeout=_CLOSE_TIMEOUT_S)
        except _CLIENT_GONE_ERRORS as exc:
            logger.debug("WebSocket close after failed send did not complete: {!r}", exc)

    async def broadcast(self, message: WebSocketMessage) -> None:
        """Send *message* to all active connections concurrently.

        Clients that fail or exceed the send timeout are closed and removed.
        Unexpected send errors are logged and also drop the client, never the broadcast.
        """
        if not self._connections:
            return
        payload = message.model_dump_json()
        clients = list(self._connections)
        results = await asyncio.gather(
            *(self._send(c, payload) for c in clients), return_exceptions=True
        )
        for client, result in zip(clients, results, strict=True):
            if result is None:
                continue
            if not isinstance(result, Exception):
                raise result
            logger.opt(exception=result).warning(
                "Unexpected WebSocket send failure; dropping client"
            )
            await self._drop(client)

    def broadcast_from_thread(
        self,
        message: WebSocketMessage,
        loop: asyncio.AbstractEventLoop,
    ) -> None:
        """Schedule a broadcast on *loop* from a background thread.

        Safe to call from any thread; uses
        ``asyncio.run_coroutine_threadsafe`` internally. Does nothing when no
        client is connected.
        """
        if not self._connections:
            return
        asyncio.run_coroutine_threadsafe(self.broadcast(message), loop)


# Module-level singleton - wired at lifespan startup via ``set_connection_manager``.
_manager: ConnectionManager | None = None


def get_connection_manager() -> ConnectionManager:
    """Return the application-scoped :class:`ConnectionManager`.

    Creates a new instance if none has been set (mainly for test isolation).
    """
    global _manager
    if _manager is None:
        _manager = ConnectionManager()
    return _manager


def set_connection_manager(manager: ConnectionManager) -> None:
    """Replace the singleton (used by ``create_app`` lifespan and tests)."""
    global _manager
    _manager = manager


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Handle a single WebSocket connection from the GUI frontend."""
    manager = get_connection_manager()
    await manager.connect(websocket)
    client = websocket.client
    client_repr = f"{client.host}:{client.port}" if client else "unknown"
    logger.info("WebSocket client connected: {}", client_repr)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
                message = WebSocketMessage.model_validate(data)
            except (json.JSONDecodeError, ValueError) as exc:
                logger.warning("Malformed WebSocket message from {}: {}", client_repr, exc)
                error_msg = WebSocketMessage(
                    type=WebSocketMessageType.ERROR,
                    payload={"detail": "Invalid message format"},
                )
                await websocket.send_text(error_msg.model_dump_json())
                continue

            if message.type == WebSocketMessageType.PING:
                pong = WebSocketMessage(type=WebSocketMessageType.PONG, payload={})
                await websocket.send_text(pong.model_dump_json())
                logger.debug("Ping/pong exchange with {}", client_repr)
            else:
                logger.debug(
                    "Received unhandled message type '{}' from {}", message.type, client_repr
                )

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected: {}", client_repr)
    finally:
        manager.disconnect(websocket)
