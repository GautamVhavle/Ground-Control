"""Shared types for the LLM provider layer.

Defines the :class:`LLMProvider` Protocol, :class:`LLMError`,
:class:`LLMProviderMetadata`, and :class:`GenerationResult` without importing
any concrete implementation, preventing circular imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

from groundcontrol.exceptions import GroundControlError

if TYPE_CHECKING:
    import threading
    from collections.abc import Iterator, Sequence

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class LLMError(GroundControlError):
    """Raised when an LLM provider encounters an error."""


class LLMVisionUnsupportedError(LLMError):
    """Raised when the provider or model rejects image input."""


class LLMCancelledError(LLMError):
    """Raised when a streaming generation is cancelled by the caller."""


# ---------------------------------------------------------------------------
# Chat messages
# ---------------------------------------------------------------------------

ChatRole = Literal["system", "user", "assistant"]
ImageMime = Literal["image/png", "image/jpeg"]


@dataclass(frozen=True)
class ImageAttachment:
    """An image sent to a vision-capable model. Held in memory only, never written to disk.

    Attributes:
        mime: Encoded image type.
        data: Encoded image bytes.
        width: Pixel width after preprocessing.
        height: Pixel height after preprocessing.
        source: Short origin label for the UI and logs (``"screenshot"``, a file name, ...).
    """

    mime: ImageMime
    data: bytes = field(repr=False)
    width: int
    height: int
    source: str


@dataclass(frozen=True)
class ChatMessage:
    """One message of a chat conversation.

    Attributes:
        role: Author of the message.
        content: Message text.
        images: Images attached to the message (user messages only).
    """

    role: ChatRole
    content: str
    images: tuple[ImageAttachment, ...] = ()


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class LLMProviderMetadata:
    """Descriptive information about a single LLM provider instance.

    Attributes:
        provider_id: Machine-readable provider key (e.g. ``"llama_cpp"``).
        display_name: Human-readable provider name shown in the UI.
        is_local: ``True`` when the provider runs entirely on the local machine.
        model_id: Model identifier used internally by the provider, if any.
        model_name: Human-readable model name, if any.
        is_available: ``True`` when the provider is currently operational.
    """

    provider_id: str
    display_name: str
    is_local: bool
    model_id: str | None = None
    model_name: str | None = None
    is_available: bool = False


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class LLMProvider(Protocol):
    """Abstraction over all LLM back-ends.

    Implementations must be safe to construct without loading a model -
    expensive resources are acquired in :meth:`initialize` and released in
    :meth:`shutdown`.
    """

    def initialize(self) -> None:
        """Acquire resources: load model, verify connectivity, etc.

        Raises:
            LLMError: If the provider cannot be made ready.
        """
        ...

    def generate(
        self,
        prompt: str,
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        timeout: float | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        """Generate a text completion for *prompt*.

        Args:
            prompt: The full input prompt string.
            temperature: Sampling temperature (0.0-2.0).
            max_tokens: Maximum tokens to generate.
            timeout: Optional per-request deadline; providers that do not use HTTP ignore it.
            reasoning_effort: Optional provider hint such as ``"none"`` for fast edits.
                Providers without a reasoning control ignore it.

        Returns:
            The generated text, stripped of leading/trailing whitespace.

        Raises:
            LLMError: If generation fails.
        """
        ...

    def shutdown(self) -> None:
        """Release all resources held by this provider."""
        ...

    def validate(self) -> bool:
        """Return ``True`` if the provider is currently usable.

        Returns ``False`` if the provider cannot handle requests at this time
        (e.g. model not loaded, server unreachable).
        """
        ...

    def metadata(self) -> LLMProviderMetadata:
        """Return a snapshot of provider metadata."""
        ...


@runtime_checkable
class WarmableLLMProvider(Protocol):
    """Optional capability: open the connection before the first request to cut its latency."""

    def warm_up(self) -> None:
        """Open the connection ahead of time. Never raises."""
        ...


@runtime_checkable
class ChatLLMProvider(Protocol):
    """Streaming chat with optional images; implemented by every built-in provider.

    Kept separate from :class:`LLMProvider` so single-shot transformations do not depend on it.
    """

    def supports_vision(self) -> bool:
        """Return ``True`` when the provider can accept images (the model may still refuse)."""
        ...

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        cancel: threading.Event | None = None,
        reasoning_effort: str | None = None,
    ) -> Iterator[str]:
        """Yield text deltas of the assistant reply as they are generated.

        Raises:
            LLMVisionUnsupportedError: If the request contained images the model cannot take.
            LLMCancelledError: If *cancel* was set; the underlying request is closed.
            LLMError: For any other failure.
            reasoning_effort: Optional provider hint such as ``"none"`` for fast spoken replies.
        """
        ...


# Satisfy Protocol at import time so mypy/pyright know implementations comply.
def _check_protocol() -> None:
    from groundcontrol.llm._llama_cpp import LlamaCppProvider

    _: LLMProvider = LlamaCppProvider()  # type: ignore[assignment]
