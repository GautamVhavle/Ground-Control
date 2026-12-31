"""Unit tests for HTTP provider connection warm-up (``warm_up`` / ``_warm_url``)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from unittest.mock import patch

import httpx
import pytest

from groundcontrol.llm import WarmableLLMProvider
from groundcontrol.llm import _http_providers as http_providers
from groundcontrol.llm._http_providers import (
    AzureOpenAIProvider,
    CustomRESTProvider,
    LMStudioProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    _HTTPClientProvider,  # pyright: ignore[reportPrivateUsage]
)
from groundcontrol.llm._llama_cpp import LlamaCppProvider

pytestmark = pytest.mark.unit


class _Transport:
    """Mock transport recording requests; optionally failing every one of them."""

    def __init__(self, error: Exception | None = None) -> None:
        self.requests: list[httpx.Request] = []
        self._error = error

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self._error is not None:
            raise self._error
        return httpx.Response(200)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


ProviderFactory = Callable[[httpx.BaseTransport | None], _HTTPClientProvider]

CASES: list[tuple[str, ProviderFactory, str]] = [
    (
        "ollama",
        lambda t: OllamaProvider(base_url="http://ollama.test:11434/", transport=t),
        "http://ollama.test:11434",
    ),
    (
        "openai",
        lambda t: OpenAICompatibleProvider(base_url="https://api.test/v1/", model="m", transport=t),
        "https://api.test/v1",
    ),
    (
        "lmstudio",
        lambda t: LMStudioProvider(base_url="http://lms.test:1234", model="m", transport=t),
        "http://lms.test:1234",
    ),
    (
        "custom",
        lambda t: CustomRESTProvider(url="http://rest.test/generate", transport=t),
        "http://rest.test/generate",
    ),
    (
        "azure",
        lambda t: AzureOpenAIProvider(
            endpoint="https://res.openai.azure.com/",
            api_key="k",
            deployment_name="dep",
            transport=t,
        ),
        "https://res.openai.azure.com",
    ),
]
IDS = [case[0] for case in CASES]


@pytest.mark.parametrize(("name", "factory", "expected"), CASES, ids=IDS)
def test_warm_up_sends_head_to_provider_host(
    name: str, factory: ProviderFactory, expected: str
) -> None:
    recorder = _Transport()
    provider = factory(recorder.transport())

    provider.warm_up()

    assert [r.method for r in recorder.requests] == ["HEAD"]
    assert str(recorder.requests[0].url).rstrip("/") == expected.rstrip("/")


@pytest.mark.parametrize(("name", "factory", "expected"), CASES, ids=IDS)
def test_warm_up_uses_short_timeout(name: str, factory: ProviderFactory, expected: str) -> None:
    recorder = _Transport()
    provider = factory(recorder.transport())

    provider.warm_up()

    timeout: dict[str, Any] = recorder.requests[0].extensions["timeout"]
    assert set(timeout.values()) == {3.0}


@pytest.mark.parametrize(("name", "factory", "expected"), CASES, ids=IDS)
def test_warm_up_swallows_connection_errors(
    name: str, factory: ProviderFactory, expected: str
) -> None:
    recorder = _Transport(error=httpx.ConnectError("refused"))
    provider = factory(recorder.transport())

    provider.warm_up()

    assert len(recorder.requests) == 1


def test_warm_up_swallows_unexpected_errors() -> None:
    recorder = _Transport(error=RuntimeError("boom"))
    provider = OllamaProvider(transport=recorder.transport())

    provider.warm_up()

    assert len(recorder.requests) == 1


def test_generate_applies_per_request_timeout_without_changing_provider_default() -> None:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "done"}}]},
        )

    provider = OpenAICompatibleProvider(
        base_url="https://api.test/v1",
        model="m",
        timeout=30.0,
        transport=httpx.MockTransport(respond),
    )
    assert provider.generate("first", timeout=4.0) == "done"
    assert provider.generate("second") == "done"
    assert set(requests[0].extensions["timeout"].values()) == {4.0}
    assert set(requests[1].extensions["timeout"].values()) == {30.0}


def test_warm_up_reuses_one_client_for_later_requests() -> None:
    recorder = _Transport()
    provider = OllamaProvider(transport=recorder.transport())

    provider.warm_up()
    first = provider._client  # pyright: ignore[reportPrivateUsage]
    provider.warm_up()

    assert first is not None
    assert provider._client is first  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize("url", ["", None])
def test_warm_up_without_url_sends_nothing(url: str | None) -> None:
    recorder = _Transport()
    provider = CustomRESTProvider(url="", transport=recorder.transport())
    with patch.object(provider, "_warm_url", return_value=url):
        provider.warm_up()

    assert recorder.requests == []
    assert provider._client is None  # pyright: ignore[reportPrivateUsage]


def test_custom_provider_with_empty_url_does_not_warm() -> None:
    recorder = _Transport()

    CustomRESTProvider(url="", transport=recorder.transport()).warm_up()

    assert recorder.requests == []


def test_base_provider_has_no_warm_url() -> None:
    recorder = _Transport()
    provider = _HTTPClientProvider(recorder.transport())

    provider.warm_up()

    assert provider._warm_url() is None  # pyright: ignore[reportPrivateUsage]
    assert recorder.requests == []


def test_client_created_with_long_keepalive_expiry() -> None:
    assert http_providers._KEEPALIVE_EXPIRY == 120.0  # pyright: ignore[reportPrivateUsage]
    real_limits = httpx.Limits
    provider = OllamaProvider(transport=_Transport().transport())

    with patch.object(httpx, "Limits", wraps=real_limits) as limits:
        provider._get_client()  # pyright: ignore[reportPrivateUsage]

    assert limits.call_args.kwargs["keepalive_expiry"] == 120.0


@pytest.mark.parametrize(("name", "factory", "expected"), CASES, ids=IDS)
def test_http_providers_are_warmable(name: str, factory: ProviderFactory, expected: str) -> None:
    assert isinstance(factory(None), WarmableLLMProvider)


def test_llama_cpp_provider_is_not_warmable() -> None:
    assert not isinstance(LlamaCppProvider(), WarmableLLMProvider)
