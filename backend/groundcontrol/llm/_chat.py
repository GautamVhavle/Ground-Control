"""Shared helpers for streaming chat: message encoding, stream parsing and provider adapters.

Every HTTP provider streams through :func:`stream_json_lines`, so cancellation, error
classification (vision rejected, unsupported parameters) and response cleanup behave the same
everywhere.
"""

from __future__ import annotations

import base64
import json
from typing import TYPE_CHECKING, Any, Final

from loguru import logger

from groundcontrol.llm._types import (
    ChatLLMProvider,
    ChatMessage,
    LLMCancelledError,
    LLMError,
    LLMProvider,
    LLMVisionUnsupportedError,
)

if TYPE_CHECKING:
    import threading
    from collections.abc import Callable, Iterator, Sequence

    import httpx

_VISION_HINTS: Final = ("image", "vision", "multimodal", "content type", "image_url")
_VISION_STATUS: Final = frozenset({400, 415, 422})
_ERROR_BODY_LIMIT: Final = 300


# ---------------------------------------------------------------------------
# Message encoding
# ---------------------------------------------------------------------------


def _data_url(mime: str, data: bytes) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def openai_messages(messages: Sequence[ChatMessage]) -> list[dict[str, Any]]:
    """Encode *messages* for OpenAI-style chat completions (images as data-URL content parts)."""
    encoded: list[dict[str, Any]] = []
    for message in messages:
        if not message.images:
            encoded.append({"role": message.role, "content": message.content})
            continue
        parts: list[dict[str, Any]] = [{"type": "text", "text": message.content}]
        parts.extend(
            {
                "type": "image_url",
                "image_url": {"url": _data_url(image.mime, image.data), "detail": "auto"},
            }
            for image in message.images
        )
        encoded.append({"role": message.role, "content": parts})
    return encoded


def ollama_messages(messages: Sequence[ChatMessage]) -> list[dict[str, Any]]:
    """Encode *messages* for Ollama ``/api/chat`` (images as base64 strings per message)."""
    encoded: list[dict[str, Any]] = []
    for message in messages:
        item: dict[str, Any] = {"role": message.role, "content": message.content}
        if message.images:
            item["images"] = [
                base64.b64encode(image.data).decode("ascii") for image in message.images
            ]
        encoded.append(item)
    return encoded


def flatten_messages(messages: Sequence[ChatMessage]) -> str:
    """Render a conversation as one prompt for providers without a chat API."""
    labels = {"system": "System", "user": "User", "assistant": "Assistant"}
    lines = [f"{labels[m.role]}: {m.content}" for m in messages]
    lines.append("Assistant:")
    return "\n\n".join(lines)


def has_images(messages: Sequence[ChatMessage]) -> bool:
    """Return ``True`` when any message carries an image."""
    return any(message.images for message in messages)


# ---------------------------------------------------------------------------
# Streaming
# ---------------------------------------------------------------------------


def _check_cancel(cancel: threading.Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise LLMCancelledError("generation cancelled")


def classify_http_error(status: int, body: str, *, had_images: bool, provider: str) -> LLMError:
    """Map an HTTP error response to the most specific :class:`LLMError`."""
    snippet = body[:_ERROR_BODY_LIMIT]
    lowered = snippet.lower()
    if had_images and status in _VISION_STATUS and any(h in lowered for h in _VISION_HINTS):
        return LLMVisionUnsupportedError(f"{provider} rejected image input (HTTP {status})")
    return LLMError(f"{provider} request failed with HTTP {status}: {snippet}")


def stream_json_lines(
    client: httpx.Client,
    url: str,
    *,
    payload: dict[str, Any],
    headers: dict[str, str] | None,
    timeout: float,
    cancel: threading.Event | None,
    provider: str,
    extract: Callable[[dict[str, Any]], tuple[str | None, bool]],
) -> Iterator[str]:
    """POST *payload* and yield text extracted from each JSON line of the streamed response.

    Server-sent-event framing (``data: ...``, comments, ``[DONE]``) and newline-delimited JSON
    are both accepted. *extract* returns ``(delta, done)`` for one decoded object.

    Raises:
        LLMCancelledError: When *cancel* is set; the HTTP response is closed.
        LLMVisionUnsupportedError: When the server rejects image input.
        LLMError: For transport errors and other HTTP failures.
    """
    import httpx

    had_images = _payload_has_images(payload)
    _check_cancel(cancel)
    try:
        with client.stream("POST", url, json=payload, headers=headers, timeout=timeout) as resp:
            if resp.status_code >= 400:
                body = resp.read().decode("utf-8", errors="replace")
                raise classify_http_error(
                    resp.status_code, body, had_images=had_images, provider=provider
                )
            for raw_line in resp.iter_lines():
                _check_cancel(cancel)
                line = raw_line.strip()
                if not line or line.startswith(":"):
                    continue
                if line.startswith("data:"):
                    line = line[5:].strip()
                if line == "[DONE]":
                    return
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    logger.warning("Skipping malformed stream line", provider=provider)
                    continue
                if not isinstance(obj, dict):
                    continue
                delta, done = extract(obj)
                if delta:
                    yield delta
                if done:
                    return
    except LLMError:
        raise
    except httpx.HTTPError as exc:
        raise LLMError(f"{provider} streaming request failed: {exc}") from exc


def _payload_has_images(payload: dict[str, Any]) -> bool:
    messages = payload.get("messages")
    if not isinstance(messages, list):
        return False
    for message in messages:
        if not isinstance(message, dict):
            continue
        if message.get("images"):
            return True
        content = message.get("content")
        if isinstance(content, list) and any(
            isinstance(p, dict) and p.get("type") == "image_url" for p in content
        ):
            return True
    return False


def openai_delta(obj: dict[str, Any]) -> tuple[str | None, bool]:
    """Extract ``(delta, done)`` from an OpenAI-style ``chat.completion.chunk`` object."""
    choices = obj.get("choices")
    if not isinstance(choices, list) or not choices:
        return None, False
    choice = choices[0]
    if not isinstance(choice, dict):
        return None, False
    delta = choice.get("delta")
    content = delta.get("content") if isinstance(delta, dict) else None
    return (content if isinstance(content, str) else None), choice.get("finish_reason") is not None


def ollama_delta(obj: dict[str, Any]) -> tuple[str | None, bool]:
    """Extract ``(delta, done)`` from an Ollama ``/api/chat`` stream object."""
    if "error" in obj:
        raise LLMError(f"Ollama stream error: {str(obj['error'])[:_ERROR_BODY_LIMIT]}")
    message = obj.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return (content if isinstance(content, str) else None), obj.get("done") is True


def adapt_openai_parameters(payload: dict[str, Any], error: LLMError) -> dict[str, Any] | None:
    """Return a payload adjusted for models that reject ``max_tokens`` or ``temperature``.

    Newer OpenAI/Azure reasoning models require ``max_completion_tokens`` and accept only the
    default temperature. Returns ``None`` when the error is not about either parameter.
    """
    message = str(error).lower()
    adjusted = dict(payload)
    changed = False
    if "max_tokens" in message and "max_tokens" in adjusted:
        adjusted["max_completion_tokens"] = adjusted.pop("max_tokens")
        changed = True
    if "temperature" in message and "temperature" in adjusted:
        adjusted.pop("temperature")
        changed = True
    return adjusted if changed else None


def stream_openai_compatible(
    client: httpx.Client,
    url: str,
    *,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout: float,
    cancel: threading.Event | None,
    provider: str,
) -> Iterator[str]:
    """Stream an OpenAI-style chat completion, retrying once with adapted parameters."""
    yielded = False
    try:
        for delta in stream_json_lines(
            client,
            url,
            payload=payload,
            headers=headers,
            timeout=timeout,
            cancel=cancel,
            provider=provider,
            extract=openai_delta,
        ):
            yielded = True
            yield delta
    except (LLMCancelledError, LLMVisionUnsupportedError):
        raise
    except LLMError as exc:
        adjusted = None if yielded else adapt_openai_parameters(payload, exc)
        if adjusted is None:
            raise
        logger.info("Retrying chat stream with adapted parameters", provider=provider)
        yield from stream_json_lines(
            client,
            url,
            payload=adjusted,
            headers=headers,
            timeout=timeout,
            cancel=cancel,
            provider=provider,
            extract=openai_delta,
        )


# ---------------------------------------------------------------------------
# Adapter for providers without streaming chat
# ---------------------------------------------------------------------------


class GenerateChatAdapter:
    """Expose any :class:`LLMProvider` as a text-only :class:`ChatLLMProvider`."""

    def __init__(self, provider: LLMProvider) -> None:
        """Wrap *provider*."""
        self._provider = provider

    def supports_vision(self) -> bool:
        """Plain ``generate`` providers never accept images."""
        return False

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        cancel: threading.Event | None = None,
        reasoning_effort: str | None = None,
    ) -> Iterator[str]:
        """Yield the whole ``generate`` reply for the flattened conversation at once."""
        if has_images(messages):
            raise LLMVisionUnsupportedError("this provider does not accept images")
        _check_cancel(cancel)
        prompt = flatten_messages(messages)
        if reasoning_effort is None:
            text = self._provider.generate(prompt, temperature=temperature, max_tokens=max_tokens)
        else:
            text = self._provider.generate(
                prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                reasoning_effort=reasoning_effort,
            )
        _check_cancel(cancel)
        if text:
            yield text


def as_chat_provider(provider: LLMProvider) -> ChatLLMProvider:
    """Return *provider* itself when it streams chat, otherwise a text-only adapter."""
    if isinstance(provider, ChatLLMProvider):
        return provider
    return GenerateChatAdapter(provider)
