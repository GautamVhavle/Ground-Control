"""HTTP-based LLM providers.

All providers in this module communicate with external services over HTTP using
``httpx`` (synchronous client, suitable for use on background threads).

Providers
---------
- :class:`OllamaProvider` - Ollama native REST API (``/api/generate``)
- :class:`LMStudioProvider` - LM Studio, which exposes an OpenAI-compatible API
- :class:`OpenAICompatibleProvider` - any server implementing the OpenAI
  ``/v1/chat/completions`` endpoint
- :class:`CustomRESTProvider` - arbitrary REST endpoint with a configurable
  request body template and JSON response extraction path

Install httpx with: ``pip install groundcontrol[llm]``
"""

from __future__ import annotations

import json
import re
import uuid
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, Final

from loguru import logger

from groundcontrol import __version__
from groundcontrol.llm._chat import (
    flatten_messages,
    has_images,
    ollama_delta,
    ollama_messages,
    openai_messages,
    stream_json_lines,
    stream_openai_compatible,
)
from groundcontrol.llm._types import LLMError, LLMProviderMetadata, LLMVisionUnsupportedError

if TYPE_CHECKING:
    import threading
    from collections.abc import Generator, Iterator, Sequence

    import httpx

    from groundcontrol.llm._types import ChatMessage

_PROBE_TIMEOUT: float = 3.0  # seconds - used for availability checks
_GENERATE_TIMEOUT: float = 120.0  # seconds - used for generation requests
_OLLAMA_KEEP_ALIVE: Final[str] = "30m"
# httpx closes idle connections after 5 s by default, which made every voice turn pay a fresh
# TLS handshake (~0.5 s to Azure). Keep them for two minutes instead.
_KEEPALIVE_EXPIRY: float = 120.0
_WARM_TIMEOUT: float = 3.0


def _openai_api_root(base_url: str) -> str:
    """Return a versioned OpenAI API root without duplicating ``/v1``."""
    base = base_url.rstrip("/")
    if re.search(r"/v\d+[a-z0-9]*(?:/openai)?$", base, re.IGNORECASE):
        return base
    return f"{base}/v1"


class _HTTPClientProvider:
    """Own a reusable HTTP client and temporary clients for standalone probes."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport
        self._client: httpx.Client | None = None

    def _new_client(self) -> httpx.Client:
        try:
            import httpx
        except ImportError as exc:
            raise LLMError(
                "httpx is not installed. Install with: pip install groundcontrol[llm]"
            ) from exc
        return httpx.Client(
            timeout=httpx.Timeout(connect=5.0, read=60.0, write=10.0, pool=5.0),
            limits=httpx.Limits(max_keepalive_connections=2, keepalive_expiry=_KEEPALIVE_EXPIRY),
            transport=self._transport,
        )

    def _get_client(self) -> httpx.Client:
        if self._client is None:
            self._client = self._new_client()
        return self._client

    @contextmanager
    def _probe_client(self) -> Generator[httpx.Client]:
        if self._client is not None:
            yield self._client
        else:
            with self._new_client() as client:
                yield client

    def _close_client(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def _warm_url(self) -> str | None:
        """URL whose host the provider talks to; ``None`` disables connection warm-up."""
        return None

    def warm_up(self) -> None:
        """Open the connection (DNS + TLS) ahead of the next request. Never raises.

        Called while the user is still speaking, so the answer's first request reuses a warm
        connection instead of paying the handshake.
        """
        url = self._warm_url()
        if not url:
            return
        try:
            self._get_client().head(url, timeout=_WARM_TIMEOUT)
        except Exception as exc:
            logger.debug("LLM connection warm-up failed", error=type(exc).__name__)


def _extract_json_path(data: Any, path: str) -> str:
    """Walk *data* using dot-separated *path* and return the final string value.

    Example: ``_extract_json_path(obj, "choices.0.message.content")``
    """
    parts = path.split(".")
    current: Any = data
    for part in parts:
        if isinstance(current, list):
            try:
                current = current[int(part)]
            except (IndexError, ValueError) as exc:
                raise LLMError(f"Response path {path!r}: index {part!r} out of range") from exc
        elif isinstance(current, dict):
            if part not in current:
                raise LLMError(f"Response path {path!r}: key {part!r} not found in response")
            current = current[part]
        else:
            raise LLMError(f"Response path {path!r}: cannot index into {type(current).__name__}")
    if not isinstance(current, str):
        return str(current)
    return current


def _openai_message_text(data: Any) -> str:
    """Read assistant text from an OpenAI-compatible response.

    Reasoning models can return ``content: null`` when their entire budget was spent on
    hidden reasoning. Returning ``""`` keeps that failure explicit instead of turning
    ``None`` into the literal word ``"None"``.
    """
    try:
        choices = data["choices"]
        if not choices:
            return ""
        content = choices[0]["message"].get("content")
    except (KeyError, TypeError, IndexError) as exc:
        raise LLMError("OpenAI-compatible response did not contain assistant content") from exc
    if content is None:
        return ""
    if isinstance(content, list):
        return "".join(
            str(block.get("text", ""))
            for block in content
            if isinstance(block, dict) and block.get("type") in {None, "text", "output_text"}
        ).strip()
    return str(content).strip()


# ---------------------------------------------------------------------------
# OllamaProvider
# ---------------------------------------------------------------------------


class OllamaProvider(_HTTPClientProvider):
    """LLM provider backed by a locally running Ollama server.

    Ollama API reference: ``POST /api/generate`` with ``stream: false``.

    Args:
        base_url: Ollama server base URL (default ``http://localhost:11434``).
        model: Ollama model tag to use for generation (e.g. ``"llama3.2"``).
        timeout: HTTP request timeout in seconds for generation calls.
    """

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "llama2",
        timeout: float = _GENERATE_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Initialise without connecting."""
        super().__init__(transport)
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout
        self._reachable: bool = False

    # ------------------------------------------------------------------
    # LLMProvider protocol
    # ------------------------------------------------------------------

    def initialize(self) -> None:
        """Verify Ollama is reachable and the configured model is available.

        Raises:
            LLMError: If the server is unreachable or the model is not present.
        """
        try:
            resp = self._get_client().get(f"{self._base_url}/api/tags", timeout=_PROBE_TIMEOUT)
            resp.raise_for_status()
        except Exception as exc:
            self._close_client()
            raise LLMError(f"Ollama server unreachable at {self._base_url}: {exc}") from exc

        self._reachable = True
        logger.info("Ollama provider initialised", base_url=self._base_url, model=self._model)

    def generate(
        self,
        prompt: str,
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        timeout: float | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        """Generate text via ``POST /api/generate``.

        Raises:
            LLMError: If the request fails or the response cannot be parsed.
        """
        del reasoning_effort
        payload: dict[str, Any] = {
            "model": self._model,
            "prompt": prompt,
            "stream": False,
            "keep_alive": _OLLAMA_KEEP_ALIVE,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        try:
            resp = self._get_client().post(
                f"{self._base_url}/api/generate",
                json=payload,
                timeout=timeout if timeout is not None else self._timeout,
            )
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
            return str(data.get("response", "")).strip()
        except LLMError:
            raise
        except Exception as exc:
            raise LLMError(f"Ollama generation failed: {exc}") from exc

    def _warm_url(self) -> str | None:
        """Host the provider talks to, used by :meth:`warm_up`."""
        return self._base_url

    def supports_vision(self) -> bool:
        """Ollama accepts images for multimodal models (e.g. llava, gemma3, llama3.2-vision)."""
        return True

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        cancel: threading.Event | None = None,
        reasoning_effort: str | None = None,
    ) -> Iterator[str]:
        """Stream a reply via ``POST /api/chat`` (newline-delimited JSON)."""
        del reasoning_effort
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": ollama_messages(messages),
            "stream": True,
            "keep_alive": _OLLAMA_KEEP_ALIVE,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        yield from stream_json_lines(
            self._get_client(),
            f"{self._base_url}/api/chat",
            payload=payload,
            headers=None,
            timeout=self._timeout,
            cancel=cancel,
            provider="Ollama",
            extract=ollama_delta,
        )

    def shutdown(self) -> None:
        """Close the HTTP client without stopping the Ollama process."""
        self._close_client()
        self._reachable = False

    def validate(self) -> bool:
        """Return ``True`` if the Ollama server responds to a lightweight probe."""
        try:
            with self._probe_client() as client:
                resp = client.get(f"{self._base_url}/api/tags", timeout=_PROBE_TIMEOUT)
            return resp.status_code == 200
        except Exception:
            return False

    def metadata(self) -> LLMProviderMetadata:
        """Return provider metadata."""
        return LLMProviderMetadata(
            provider_id="ollama",
            display_name="Ollama",
            is_local=True,
            model_id=self._model,
            model_name=self._model,
            is_available=self._reachable,
        )


# ---------------------------------------------------------------------------
# OpenAICompatibleProvider
# ---------------------------------------------------------------------------


class OpenAICompatibleProvider(_HTTPClientProvider):
    """LLM provider for any server exposing the OpenAI ``/v1/chat/completions`` API.

    Works with OpenAI, Azure OpenAI, Groq, Mistral, and any other compatible
    endpoint.

    Args:
        base_url: Server base URL (e.g. ``https://api.openai.com``).
        model: Model identifier sent in the request body.
        api_key: Bearer token for the ``Authorization`` header.  Optional for
            local servers that do not require authentication.
        timeout: HTTP request timeout in seconds for generation calls.
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout: float = _GENERATE_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Initialise without connecting."""
        super().__init__(transport)
        self._base_url = base_url.rstrip("/")
        self._api_root = _openai_api_root(self._base_url)
        self._model = model
        self._api_key = api_key
        self._timeout = timeout
        self._reachable: bool = False

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    # ------------------------------------------------------------------
    # LLMProvider protocol
    # ------------------------------------------------------------------

    def initialize(self) -> None:
        """Probe the ``/v1/models`` endpoint to verify connectivity.

        Raises:
            LLMError: If the server cannot be reached or rejects authentication.
        """
        try:
            resp = self._get_client().get(
                f"{self._api_root}/models",
                headers=self._headers(),
                timeout=_PROBE_TIMEOUT,
            )
            if resp.status_code in {401, 403}:
                raise LLMError(
                    f"{self.metadata().display_name}: authentication failed "
                    f"(HTTP {resp.status_code}). Check the API key in AI Providers."
                )
            resp.raise_for_status()
        except LLMError:
            self._close_client()
            raise
        except Exception as exc:
            self._close_client()
            raise LLMError(
                f"OpenAI-compatible server unreachable at {self._base_url}: {exc}"
            ) from exc

        self._reachable = True
        logger.info(
            "OpenAI-compatible provider initialised",
            base_url=self._base_url,
            model=self._model,
        )

    def generate(
        self,
        prompt: str,
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        timeout: float | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        """Generate text from a single user prompt."""
        return self.generate_messages(
            [{"role": "user", "content": prompt}],
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
            reasoning_effort=reasoning_effort,
        )

    def generate_messages(
        self,
        messages: Sequence[dict[str, str]],
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        timeout: float | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        """Generate text via ``POST /v1/chat/completions``.

        Raises:
            LLMError: If the request fails or the response cannot be parsed.
        """
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [dict(message) for message in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if reasoning_effort is not None:
            payload["reasoning_effort"] = reasoning_effort
        try:
            resp = self._get_client().post(
                f"{self._api_root}/chat/completions",
                json=payload,
                headers=self._headers(),
                timeout=timeout if timeout is not None else self._timeout,
            )
            resp.raise_for_status()
            return _openai_message_text(resp.json())
        except LLMError:
            raise
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in {401, 403}:
                raise LLMError(
                    f"{self.metadata().display_name}: authentication failed "
                    f"(HTTP {status}). Check the API key in AI Providers and test the connection."
                ) from exc
            if reasoning_effort is not None and status in {400, 422}:
                # Older compatible servers reject reasoning_effort. Retry once with the
                # standard payload so a provider rollout cannot break cloud polish.
                payload.pop("reasoning_effort", None)
                try:
                    retry = self._get_client().post(
                        f"{self._api_root}/chat/completions",
                        json=payload,
                        headers=self._headers(),
                        timeout=timeout if timeout is not None else self._timeout,
                    )
                    retry.raise_for_status()
                    return _openai_message_text(retry.json())
                except Exception as retry_exc:
                    raise LLMError(
                        f"OpenAI-compatible generation failed: {retry_exc}"
                    ) from retry_exc
            raise LLMError(f"OpenAI-compatible generation failed: {exc}") from exc

    def _warm_url(self) -> str | None:
        """Host the provider talks to, used by :meth:`warm_up`."""
        return self._base_url

    def supports_vision(self) -> bool:
        """OpenAI-compatible servers accept image content parts for vision models."""
        return True

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        cancel: threading.Event | None = None,
        reasoning_effort: str | None = None,
    ) -> Iterator[str]:
        """Stream a reply via ``POST /v1/chat/completions`` with ``stream: true``."""
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": openai_messages(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if reasoning_effort is not None:
            payload["reasoning_effort"] = reasoning_effort
        yield from stream_openai_compatible(
            self._get_client(),
            f"{self._api_root}/chat/completions",
            payload=payload,
            headers=self._headers(),
            timeout=self._timeout,
            cancel=cancel,
            provider=self.metadata().display_name,
        )

    def shutdown(self) -> None:
        """Close the HTTP client without affecting the remote server."""
        self._close_client()
        self._reachable = False

    def validate(self) -> bool:
        """Return ``True`` if the server responds to a lightweight probe."""
        try:
            with self._probe_client() as client:
                resp = client.get(
                    f"{self._api_root}/models",
                    headers=self._headers(),
                    timeout=_PROBE_TIMEOUT,
                )
            return resp.status_code in {200, 401, 403, 404}
        except Exception:
            return False

    def metadata(self) -> LLMProviderMetadata:
        """Return provider metadata."""
        return LLMProviderMetadata(
            provider_id="openai_compatible",
            display_name="OpenAI-Compatible",
            is_local=False,
            model_id=self._model,
            model_name=self._model,
            is_available=self._reachable,
        )


# ---------------------------------------------------------------------------
# OpenCodeGoProvider
# ---------------------------------------------------------------------------


class OpenCodeGoProvider(OpenAICompatibleProvider):
    """OpenCode Go subscription through its OpenAI-compatible inference endpoint."""

    BASE_URL: Final = "https://opencode.ai/inference/go/openai/v1"
    USAGE_URL: Final = "https://opencode.ai/inference/go/v1/usage"
    MODELS_URL: Final = "https://opencode.ai/inference/go/v1/models"

    def __init__(
        self,
        api_key: str,
        model: str = "",
        session_id: str | None = None,
        timeout: float = _GENERATE_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        super().__init__(
            self.BASE_URL,
            model.strip(),
            api_key=api_key.strip() or None,
            timeout=timeout,
            transport=transport,
        )
        self._session_id = session_id or str(uuid.uuid4())

    def _headers(self) -> dict[str, str]:
        if not self._api_key:
            raise LLMError(
                "OpenCode Go: enter your Go API key from opencode.ai/console/go#api "
                "before connecting."
            )
        if not self._model:
            raise LLMError("OpenCode Go: choose a model from the live catalog before connecting.")
        headers = super()._headers()
        headers.update(
            {
                "User-Agent": f"GroundControl/{__version__}",
                "x-opencode-session": self._session_id,
            }
        )
        return headers

    def initialize(self) -> None:
        if not self._api_key:
            raise LLMError(
                "OpenCode Go: enter your Go API key from opencode.ai/console/go#api "
                "before connecting."
            )
        if not self._model:
            raise LLMError("OpenCode Go: choose a model from the live catalog before connecting.")
        try:
            client = self._get_client()
            response = client.get(
                self.USAGE_URL,
                headers=self._headers(),
                timeout=_PROBE_TIMEOUT,
            )
            if response.status_code in {401, 403}:
                raise LLMError(
                    "OpenCode Go rejected the API key. Use a personal or service-account key "
                    "from opencode.ai/console/go#api."
                )
            response.raise_for_status()
            catalog_response = client.get(
                self.MODELS_URL,
                headers=self._headers(),
                timeout=_PROBE_TIMEOUT,
            )
            catalog_response.raise_for_status()
            catalog = catalog_response.json()
            items = catalog.get("data") if isinstance(catalog, dict) else None
            available = {
                str(item.get("id") or "")
                for item in (items if isinstance(items, list) else [])
                if isinstance(item, dict)
                and str(item.get("id") or "")
                and item.get("type") in (None, "chat", "language")
            }
            if self._model not in available:
                raise LLMError(
                    f"OpenCode Go: model '{self._model}' is not available for chat. "
                    "Fetch models and choose another."
                )
        except LLMError:
            self._close_client()
            raise
        except Exception as exc:
            self._close_client()
            raise LLMError(f"OpenCode Go is unreachable: {exc}") from exc
        self._reachable = True
        logger.info("OpenCode Go provider initialised", model=self._model)

    def metadata(self) -> LLMProviderMetadata:
        return LLMProviderMetadata(
            provider_id="opencode_go",
            display_name="OpenCode Go",
            is_local=False,
            model_id=self._model or None,
            model_name=self._model or None,
            is_available=self._reachable,
        )


# ---------------------------------------------------------------------------
# AnthropicProvider
# ---------------------------------------------------------------------------


class AnthropicProvider(_HTTPClientProvider):
    """Anthropic Messages API provider with text streaming and image input."""

    def __init__(
        self,
        api_key: str,
        model: str = "claude-sonnet-4-5",
        base_url: str = "https://api.anthropic.com",
        timeout: float = _GENERATE_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        super().__init__(transport)
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._reachable = False

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "User-Agent": "GroundControl/1.2.0",
        }

    def _payload(
        self, messages: Sequence[ChatMessage], *, stream: bool, max_tokens: int, temperature: float
    ) -> dict[str, Any]:
        import base64

        system_parts = [m.content for m in messages if m.role == "system"]
        payload_messages: list[dict[str, Any]] = []
        for message in messages:
            if message.role == "system":
                continue
            if not message.images:
                content: Any = message.content
            else:
                content = [{"type": "text", "text": message.content}]
                for image in message.images:
                    content.append(
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": image.mime,
                                "data": base64.b64encode(image.data).decode("ascii"),
                            },
                        }
                    )
            payload_messages.append({"role": message.role, "content": content})
        payload: dict[str, Any] = {
            "model": self._model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": payload_messages,
            "stream": stream,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        return payload

    def initialize(self) -> None:
        if not self._api_key:
            raise LLMError("Anthropic: an API key is required")
        try:
            response = self._get_client().get(
                f"{self._base_url}/v1/models?limit=1",
                headers=self._headers(),
                timeout=_PROBE_TIMEOUT,
            )
            if response.status_code in {401, 403}:
                raise LLMError("Anthropic rejected the API key")
            response.raise_for_status()
        except LLMError:
            self._close_client()
            raise
        except Exception as exc:
            self._close_client()
            raise LLMError(f"Anthropic is unreachable: {exc}") from exc
        self._reachable = True
        logger.info("Anthropic provider initialised", model=self._model)

    def _text_from_response(self, data: dict[str, Any]) -> str:
        return "".join(
            str(block.get("text", ""))
            for block in data.get("content", [])
            if isinstance(block, dict) and block.get("type") == "text"
        ).strip()

    def generate(
        self,
        prompt: str,
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        timeout: float | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        del reasoning_effort
        from groundcontrol.llm._types import ChatMessage as _ChatMessage

        message = _ChatMessage(role="user", content=prompt)
        payload = self._payload(
            [message], stream=False, max_tokens=max_tokens, temperature=temperature
        )
        try:
            response = self._get_client().post(
                f"{self._base_url}/v1/messages",
                json=payload,
                headers=self._headers(),
                timeout=timeout if timeout is not None else self._timeout,
            )
            response.raise_for_status()
            return self._text_from_response(response.json())
        except Exception as exc:
            raise LLMError(f"Anthropic generation failed: {exc}") from exc

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        cancel: threading.Event | None = None,
        reasoning_effort: str | None = None,
    ) -> Iterator[str]:
        del reasoning_effort
        payload = self._payload(
            messages, stream=True, max_tokens=max_tokens, temperature=temperature
        )
        try:
            with self._get_client().stream(
                "POST",
                f"{self._base_url}/v1/messages",
                json=payload,
                headers=self._headers(),
                timeout=self._timeout,
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if cancel is not None and cancel.is_set():
                        return
                    if not line.startswith("data: "):
                        continue
                    event = json.loads(line[6:])
                    if event.get("type") == "content_block_delta":
                        delta = event.get("delta", {})
                        if delta.get("type") == "text_delta" and delta.get("text"):
                            yield str(delta["text"])
        except Exception as exc:
            raise LLMError(f"Anthropic streaming failed: {exc}") from exc

    def shutdown(self) -> None:
        self._close_client()
        self._reachable = False

    def validate(self) -> bool:
        try:
            with self._probe_client() as client:
                response = client.get(
                    f"{self._base_url}/v1/models?limit=1",
                    headers=self._headers(),
                    timeout=_PROBE_TIMEOUT,
                )
            return response.status_code in {200, 401, 403}
        except Exception:
            return False

    def supports_vision(self) -> bool:
        return True

    def metadata(self) -> LLMProviderMetadata:
        return LLMProviderMetadata(
            provider_id="anthropic",
            display_name="Anthropic",
            is_local=False,
            model_id=self._model or None,
            model_name=self._model or None,
            is_available=self._reachable,
        )


# ---------------------------------------------------------------------------
# LMStudioProvider
# ---------------------------------------------------------------------------


class LMStudioProvider(OpenAICompatibleProvider):
    """LLM provider backed by a locally running LM Studio server.

    LM Studio exposes an OpenAI-compatible API at ``http://localhost:1234``
    by default.  This class is a thin specialisation of
    :class:`OpenAICompatibleProvider` with LM Studio defaults and a distinct
    ``provider_id``.

    Args:
        base_url: LM Studio server base URL (default ``http://localhost:1234``).
        model: Model identifier to request.  LM Studio typically ignores this
            and uses whatever model is currently loaded in the UI.
        timeout: HTTP request timeout in seconds for generation calls.
    """

    def __init__(
        self,
        base_url: str = "http://localhost:1234",
        model: str = "",
        timeout: float = _GENERATE_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Initialise without connecting."""
        super().__init__(
            base_url=base_url, model=model, api_key=None, timeout=timeout, transport=transport
        )

    def metadata(self) -> LLMProviderMetadata:
        """Return provider metadata with LM Studio branding."""
        return LLMProviderMetadata(
            provider_id="lm_studio",
            display_name="LM Studio",
            is_local=True,
            model_id=self._model or None,
            model_name=self._model or None,
            is_available=self._reachable,
        )


# ---------------------------------------------------------------------------
# CustomRESTProvider
# ---------------------------------------------------------------------------


class CustomRESTProvider(_HTTPClientProvider):
    """LLM provider for arbitrary REST endpoints.

    The request body is produced by rendering *request_template* as a Python
    format string with the key ``prompt`` replaced by the user's input.  The
    response text is extracted by walking the JSON response using a dot-
    separated *response_path*.

    Example configuration::

        url = "http://my-server/generate"
        request_template = '{{"input": "{prompt}"}}'
        response_path = "output.text"

    Args:
        url: Full URL of the generation endpoint (``POST`` method).
        request_template: JSON body template.  Must contain ``{prompt}`` as a
            placeholder.  If ``None``, a minimal ``{"prompt": "<text>"}`` body
            is sent.
        response_path: Dot-separated path to the generated text in the JSON
            response (e.g. ``"choices.0.text"``).  If ``None``, the entire
            response body is returned as a string.
        headers: Extra HTTP headers to include in every request.
        timeout: HTTP request timeout in seconds.
    """

    def __init__(
        self,
        url: str,
        request_template: str | None = None,
        response_path: str | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = _GENERATE_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Initialise without connecting."""
        super().__init__(transport)
        self._url = url
        self._request_template = request_template
        self._response_path = response_path
        self._extra_headers = headers or {}
        self._timeout = timeout
        self._reachable: bool = False

    # ------------------------------------------------------------------
    # LLMProvider protocol
    # ------------------------------------------------------------------

    def initialize(self) -> None:
        """Validate configuration and mark provider as ready.

        Raises:
            LLMError: If no URL is configured.
        """
        if not self._url:
            raise LLMError("CustomRESTProvider: no URL configured")
        self._get_client()
        self._reachable = True
        logger.info("Custom REST provider initialised", url=self._url)

    def generate(
        self,
        prompt: str,
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        timeout: float | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        """Send a POST request and extract the generated text.

        Raises:
            LLMError: If the request fails or extraction fails.
        """
        del reasoning_effort
        if self._request_template is not None:
            try:
                body_str = self._request_template.format(
                    prompt=prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                body: Any = json.loads(body_str)
            except Exception as exc:
                raise LLMError(
                    f"CustomRESTProvider: failed to render request template: {exc}"
                ) from exc
        else:
            body = {"prompt": prompt}

        headers = {"Content-Type": "application/json", **self._extra_headers}
        try:
            resp = self._get_client().post(
                self._url,
                json=body,
                headers=headers,
                timeout=timeout if timeout is not None else self._timeout,
            )
            resp.raise_for_status()
            data: Any = resp.json()
        except LLMError:
            raise
        except Exception as exc:
            raise LLMError(f"CustomRESTProvider: request failed: {exc}") from exc

        if self._response_path is not None:
            return _extract_json_path(data, self._response_path)

        if isinstance(data, str):
            return data.strip()
        return str(data).strip()

    def _warm_url(self) -> str | None:
        """Host the provider talks to, used by :meth:`warm_up`."""
        return self._url

    def supports_vision(self) -> bool:
        """A custom request template cannot carry images."""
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
        """Yield the single non-streaming reply for the flattened conversation."""
        if has_images(messages):
            raise LLMVisionUnsupportedError("Custom REST provider does not accept images")
        text = self.generate(
            flatten_messages(messages),
            temperature=temperature,
            max_tokens=max_tokens,
            reasoning_effort=reasoning_effort,
        )
        if cancel is None or not cancel.is_set():
            yield text

    def shutdown(self) -> None:
        """Close the HTTP client."""
        self._close_client()
        self._reachable = False

    def validate(self) -> bool:
        """Return ``True`` if a URL is configured (cannot be probed without a payload)."""
        return bool(self._url)

    def metadata(self) -> LLMProviderMetadata:
        """Return provider metadata."""
        return LLMProviderMetadata(
            provider_id="custom_rest",
            display_name="Custom REST",
            is_local=False,
            model_id=None,
            model_name=None,
            is_available=self._reachable,
        )


# ---------------------------------------------------------------------------
# AzureOpenAIProvider
# ---------------------------------------------------------------------------


class AzureOpenAIProvider(_HTTPClientProvider):
    """LLM provider for the Azure OpenAI Service.

    Azure OpenAI uses a different URL scheme and authentication header than the
    standard OpenAI API::

        POST {endpoint}/openai/deployments/{deployment}/chat/completions?api-version={version}
        Header: api-key: <key>

    Args:
        endpoint: Azure OpenAI resource endpoint
            (e.g. ``https://my-resource.openai.azure.com/``).
        api_key: Azure API key for the ``api-key`` header.
        deployment_name: Deployment name (e.g. ``"gpt-4o-2024-11-20"``).
        model_name: Model identifier for display purposes (e.g. ``"gpt-4o"``).
        api_version: Azure API version string
            (e.g. ``"2024-12-01-preview"``).
        timeout: HTTP request timeout in seconds for generation calls.
    """

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        deployment_name: str,
        model_name: str = "",
        api_version: str = "2024-12-01-preview",
        timeout: float = _GENERATE_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Initialise without connecting."""
        super().__init__(transport)
        self._endpoint = endpoint.rstrip("/")
        self._api_key = api_key
        self._deployment_name = deployment_name
        self._model_name = model_name or deployment_name
        self._api_version = api_version
        self._timeout = timeout
        self._reachable: bool = False

    def _url(self) -> str:
        return (
            f"{self._endpoint}/openai/deployments/{self._deployment_name}"
            f"/chat/completions?api-version={self._api_version}"
        )

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "api-key": self._api_key,
        }

    # ------------------------------------------------------------------
    # LLMProvider protocol
    # ------------------------------------------------------------------

    def initialize(self) -> None:
        """Verify the Azure endpoint is reachable.

        Raises:
            LLMError: If the endpoint cannot be reached.
        """
        if not self._endpoint or not self._api_key:
            raise LLMError("Azure OpenAI: endpoint and api_key are required")

        try:
            # Probe with a minimal completions call to check connectivity
            resp = self._get_client().post(
                self._url(),
                json={
                    "messages": [{"role": "user", "content": "test"}],
                    "max_tokens": 1,
                },
                headers=self._headers(),
                timeout=_PROBE_TIMEOUT,
            )
            if resp.status_code in {401, 403}:
                raise LLMError(
                    "Azure OpenAI: authentication failed "
                    f"(HTTP {resp.status_code}). Check the endpoint, API key and deployment."
                )
            # 200 = working, 429 = rate limited but reachable
            if resp.status_code not in {200, 429}:
                resp.raise_for_status()
        except LLMError:
            self._close_client()
            raise
        except Exception as exc:
            self._close_client()
            raise LLMError(f"Azure OpenAI endpoint unreachable at {self._endpoint}: {exc}") from exc

        self._reachable = True
        logger.info(
            "Azure OpenAI provider initialised",
            endpoint=self._endpoint,
            deployment=self._deployment_name,
        )

    def generate(
        self,
        prompt: str,
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        timeout: float | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        """Generate text from a single user prompt."""
        return self.generate_messages(
            [{"role": "user", "content": prompt}],
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
            reasoning_effort=reasoning_effort,
        )

    def generate_messages(
        self,
        messages: Sequence[dict[str, str]],
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        timeout: float | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        """Generate text via the Azure OpenAI chat completions API.

        Raises:
            LLMError: If the request fails or the response cannot be parsed.
        """
        payload: dict[str, Any] = {
            "messages": [dict(message) for message in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if reasoning_effort is not None:
            payload["reasoning_effort"] = reasoning_effort
        try:
            resp = self._get_client().post(
                self._url(),
                json=payload,
                headers=self._headers(),
                timeout=timeout if timeout is not None else self._timeout,
            )
            resp.raise_for_status()
            return _openai_message_text(resp.json())
        except LLMError:
            raise
        except Exception as exc:
            raise LLMError(f"Azure OpenAI generation failed: {exc}") from exc

    def _warm_url(self) -> str | None:
        """Host the provider talks to, used by :meth:`warm_up`."""
        return self._endpoint

    def supports_vision(self) -> bool:
        """Azure OpenAI vision deployments (e.g. gpt-4o) accept image content parts."""
        return True

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        cancel: threading.Event | None = None,
        reasoning_effort: str | None = None,
    ) -> Iterator[str]:
        """Stream a reply from the deployment's chat completions endpoint."""
        payload: dict[str, Any] = {
            "messages": openai_messages(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if reasoning_effort is not None:
            payload["reasoning_effort"] = reasoning_effort
        yield from stream_openai_compatible(
            self._get_client(),
            self._url(),
            payload=payload,
            headers=self._headers(),
            timeout=self._timeout,
            cancel=cancel,
            provider="Azure OpenAI",
        )

    def shutdown(self) -> None:
        """Close the HTTP client without affecting the remote service."""
        self._close_client()
        self._reachable = False

    def validate(self) -> bool:
        """Return ``True`` if the endpoint responds."""
        try:
            with self._probe_client() as client:
                resp = client.post(
                    self._url(),
                    json={
                        "messages": [{"role": "user", "content": "test"}],
                        "max_tokens": 1,
                    },
                    headers=self._headers(),
                    timeout=_PROBE_TIMEOUT,
                )
            return resp.status_code in {200, 401, 403, 429}
        except Exception:
            return False

    def metadata(self) -> LLMProviderMetadata:
        """Return provider metadata."""
        return LLMProviderMetadata(
            provider_id="azure_openai",
            display_name="Azure OpenAI",
            is_local=False,
            model_id=self._deployment_name,
            model_name=self._model_name,
            is_available=self._reachable,
        )
