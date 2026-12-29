"""LLM provider abstraction and implementations.

Exported symbols
----------------
LLMProvider
    Protocol that all provider implementations must satisfy.
ChatLLMProvider, ChatMessage, ImageAttachment
    Streaming chat with optional images (every built-in provider implements it).
WarmableLLMProvider
    Optional ``warm_up()`` capability of the HTTP providers.
LLMError, LLMVisionUnsupportedError, LLMCancelledError
    Exceptions raised by provider operations.
as_chat_provider
    View any provider as a :class:`ChatLLMProvider`.
LLMProviderMetadata
    Snapshot of provider descriptive information.
get_llm_provider
    Return (and lazily create) the process-wide provider singleton.
set_llm_provider
    Replace the singleton - primarily used in tests.
create_provider
    Instantiate any registered provider by ID without touching the singleton.
detect_available_providers
    Return a mapping of provider_id → availability status.
"""

from __future__ import annotations

from groundcontrol.llm._types import (
    ChatLLMProvider,
    ChatMessage,
    ImageAttachment,
    LLMCancelledError,
    LLMError,
    LLMProvider,
    LLMProviderMetadata,
    LLMVisionUnsupportedError,
    WarmableLLMProvider,
)

__all__ = [
    "ChatLLMProvider",
    "ChatMessage",
    "ImageAttachment",
    "LLMCancelledError",
    "LLMError",
    "LLMProvider",
    "LLMProviderMetadata",
    "LLMVisionUnsupportedError",
    "WarmableLLMProvider",
    "as_chat_provider",
    "create_provider",
    "detect_available_providers",
    "get_llm_provider",
    "set_llm_provider",
]


def as_chat_provider(provider: LLMProvider) -> ChatLLMProvider:
    """Return *provider* as a streaming chat provider (text-only adapter when unsupported)."""
    from groundcontrol.llm._chat import as_chat_provider as _as_chat_provider

    return _as_chat_provider(provider)


_llm_provider: LLMProvider | None = None


def get_llm_provider() -> LLMProvider:
    """Return the global LLM provider instance, creating it if necessary.

    On first call, constructs the appropriate provider based on the current
    :class:`~groundcontrol.config.settings.LLMSettings`.
    """
    global _llm_provider
    if _llm_provider is None:
        _llm_provider = create_provider()
    return _llm_provider


def set_llm_provider(provider: LLMProvider | None) -> None:
    """Replace the global LLM provider instance.

    Pass ``None`` to reset to the default lazy-initialised provider on the
    next :func:`get_llm_provider` call.  Primarily used in tests.
    """
    global _llm_provider
    _llm_provider = provider


def create_provider(provider_id: str | None = None) -> LLMProvider:
    """Instantiate a provider by *provider_id* (or current settings if omitted).

    Args:
        provider_id: One of ``"llama_cpp"``, ``"ollama"``, ``"lm_studio"``,
            ``"openai_compatible"``, or ``"custom_rest"``.  Defaults to
            ``settings.llm.provider``.

    Returns:
        A new, uninitialised provider instance.

    Raises:
        LLMError: If *provider_id* is unknown.
    """
    from groundcontrol.config.settings import get_settings

    settings = get_settings()
    pid = provider_id or settings.llm.provider

    if pid == "llama_cpp":
        from groundcontrol.config.settings import get_settings as _gs
        from groundcontrol.llm._llama_cpp import LlamaCppProvider

        cfg = _gs()
        return LlamaCppProvider(
            model_path=cfg.llm.active_model_id,
            n_threads=cfg.advanced.cpu_threads,
            n_gpu_layers=64 if cfg.advanced.gpu_enabled else 0,
        )

    if pid == "azure_openai":
        from groundcontrol.llm._http_providers import AzureOpenAIProvider

        cfg = settings
        return AzureOpenAIProvider(
            endpoint=cfg.llm.azure_endpoint or "",
            api_key=cfg.llm.api_key or "",
            deployment_name=cfg.llm.azure_deployment_name or "",
            model_name=cfg.llm.api_model_name or "",
            api_version=cfg.llm.azure_api_version,
        )

    if pid == "opencode_go":
        from groundcontrol.llm._http_providers import OpenCodeGoProvider

        return OpenCodeGoProvider(
            api_key=settings.llm.api_key or "",
            model=settings.llm.api_model_name or "",
        )

    if pid == "anthropic":
        from groundcontrol.llm._http_providers import AnthropicProvider

        return AnthropicProvider(
            api_key=settings.llm.api_key or "",
            model=settings.llm.api_model_name or "claude-sonnet-4-5",
            base_url=settings.llm.api_base_url or "https://api.anthropic.com",
        )

    if pid in {"ollama", "lm_studio", "openai_compatible", "custom_rest"}:
        from groundcontrol.llm._http_providers import (
            CustomRESTProvider,
            LMStudioProvider,
            OllamaProvider,
            OpenAICompatibleProvider,
        )

        cfg = settings
        base_url = cfg.llm.api_base_url
        model_name = cfg.llm.api_model_name
        api_key = cfg.llm.api_key

        if pid == "ollama":
            return OllamaProvider(
                base_url=base_url or "http://localhost:11434",
                model=model_name or "llama2",
            )
        if pid == "lm_studio":
            return LMStudioProvider(
                base_url=base_url or "http://localhost:1234",
                model=model_name or "",
            )
        if pid == "openai_compatible":
            return OpenAICompatibleProvider(
                base_url=base_url or "http://localhost:8080",
                model=model_name or "",
                api_key=api_key,
            )
        # custom_rest
        return CustomRESTProvider(
            url=base_url or "",
            request_template=cfg.llm.custom_request_template,
            response_path=cfg.llm.custom_response_path,
        )

    raise LLMError(
        f"Unknown LLM provider {pid!r}. "
        "Valid values: llama_cpp, azure_openai, opencode_go, anthropic, ollama, lm_studio, "
        "openai_compatible, custom_rest"
    )


def detect_available_providers() -> dict[str, bool]:
    """Return a mapping of provider_id → is_available for all known providers.

    Availability is determined without initialising the provider:
    - ``llama_cpp``: always ``True`` if the package is installed.
    - HTTP providers: ``True`` if the server responds to a lightweight probe.

    This function is safe to call from the main thread; HTTP probes use a
    short timeout so the call returns quickly even when servers are offline.
    """
    from groundcontrol.config.settings import get_settings
    from groundcontrol.llm._http_providers import (
        LMStudioProvider,
        OllamaProvider,
    )

    cfg = get_settings()
    result: dict[str, bool] = {}

    # llama_cpp - available if package is installed
    try:
        import llama_cpp  # noqa: F401  # type: ignore[import-untyped,import-not-found]

        result["llama_cpp"] = True
    except ImportError:
        result["llama_cpp"] = False

    # HTTP-based providers - probe their base URLs
    result["ollama"] = OllamaProvider(
        base_url=cfg.llm.api_base_url or "http://localhost:11434",
        model=cfg.llm.api_model_name or "llama2",
    ).validate()

    result["lm_studio"] = LMStudioProvider(
        base_url=cfg.llm.api_base_url or "http://localhost:1234",
        model=cfg.llm.api_model_name or "",
    ).validate()

    # openai_compatible and custom_rest cannot be auto-probed without config
    result["openai_compatible"] = False
    result["custom_rest"] = False

    # Azure OpenAI - probe if endpoint and key are configured
    if cfg.llm.azure_endpoint and cfg.llm.api_key:
        from groundcontrol.llm._http_providers import AzureOpenAIProvider

        result["azure_openai"] = AzureOpenAIProvider(
            endpoint=cfg.llm.azure_endpoint,
            api_key=cfg.llm.api_key,
            deployment_name=cfg.llm.azure_deployment_name or "",
            api_version=cfg.llm.azure_api_version,
        ).validate()
    else:
        result["azure_openai"] = False

    return result
