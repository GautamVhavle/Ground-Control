"""Tests for OpenCode Go, Anthropic and live provider model discovery."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from groundcontrol import __version__
from groundcontrol.llm._http_providers import (
    AnthropicProvider,
    AzureOpenAIProvider,
    OpenAICompatibleProvider,
    OpenCodeGoProvider,
    _openai_api_root,
)
from groundcontrol.llm._types import ChatMessage, LLMError


@pytest.mark.unit
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("https://api.openai.com", "https://api.openai.com/v1"),
        ("https://api.openai.com/v1", "https://api.openai.com/v1"),
        (
            "https://opencode.ai/inference/go/openai/v1",
            "https://opencode.ai/inference/go/openai/v1",
        ),
        (
            "https://generativelanguage.googleapis.com/v1beta/openai",
            "https://generativelanguage.googleapis.com/v1beta/openai",
        ),
    ],
)
def test_openai_api_root_does_not_duplicate_version(value: str, expected: str) -> None:
    assert _openai_api_root(value) == expected


@pytest.mark.unit
def test_opencode_go_usage_chat_headers_and_endpoints() -> None:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("/usage"):
            return httpx.Response(200, json={"usage": {}})
        if request.url.path.endswith("/models"):
            return httpx.Response(
                200,
                json={"data": [{"id": "glm-5", "type": "chat", "name": "GLM 5"}]},
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "ready"}}]},
        )

    provider = OpenCodeGoProvider("go-secret", "glm-5", transport=httpx.MockTransport(respond))
    provider.initialize()
    assert provider.generate("hello") == "ready"

    usage, catalog, chat = requests
    assert str(usage.url) == "https://opencode.ai/inference/go/v1/usage"
    assert str(catalog.url) == "https://opencode.ai/inference/go/v1/models"
    assert str(chat.url) == "https://opencode.ai/inference/go/openai/v1/chat/completions"
    assert usage.headers["authorization"] == "Bearer go-secret"
    assert usage.headers["user-agent"] == f"GroundControl/{__version__}"
    assert catalog.headers["authorization"] == "Bearer go-secret"
    assert usage.headers["x-opencode-session"] == chat.headers["x-opencode-session"]
    assert chat.headers["x-opencode-session"]
    payload = json.loads(chat.content)
    assert payload["model"] == "glm-5"


@pytest.mark.unit
def test_opencode_go_requires_key_model_and_live_catalog_membership() -> None:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("/usage"):
            return httpx.Response(200, json={"usage": {}})
        return httpx.Response(
            200,
            json={"data": [{"id": "glm-5", "type": "chat", "name": "GLM 5"}]},
        )

    missing_key = OpenCodeGoProvider("", "glm-5", transport=httpx.MockTransport(respond))
    with pytest.raises(LLMError, match="enter your Go API key"):
        missing_key.initialize()

    missing_model = OpenCodeGoProvider("go-secret", "", transport=httpx.MockTransport(respond))
    with pytest.raises(LLMError, match="choose a model"):
        missing_model.initialize()
    assert requests == []

    wrong_model = OpenCodeGoProvider(
        " go-secret ", "not-in-catalog", transport=httpx.MockTransport(respond)
    )
    with pytest.raises(LLMError, match="not available for chat"):
        wrong_model.initialize()
    assert len(requests) == 2
    assert requests[0].headers["authorization"] == "Bearer go-secret"


@pytest.mark.unit
def test_opencode_go_rejects_bad_key_during_connection_check() -> None:
    provider = OpenCodeGoProvider(
        "bad-key",
        "glm-5",
        transport=httpx.MockTransport(lambda _request: httpx.Response(401, json={"error": "bad"})),
    )
    with pytest.raises(LLMError, match="rejected the API key"):
        provider.initialize()
    assert provider._reachable is False
    assert provider._client is None


@pytest.mark.unit
def test_opencode_go_generate_guards_missing_key_and_model_before_network() -> None:
    requests: list[httpx.Request] = []
    transport = httpx.MockTransport(lambda request: requests.append(request) or httpx.Response(500))

    with pytest.raises(LLMError, match="enter your Go API key"):
        OpenCodeGoProvider("", "glm-5", transport=transport).generate("hello")
    with pytest.raises(LLMError, match="choose a model"):
        OpenCodeGoProvider("go-secret", "", transport=transport).generate("hello")
    assert requests == []


@pytest.mark.unit
def test_openai_compatible_connection_check_rejects_unauthorized_key() -> None:
    provider = OpenAICompatibleProvider(
        "https://api.example.test/v1",
        "model",
        api_key="bad-key",
        transport=httpx.MockTransport(lambda _request: httpx.Response(401, json={"error": "bad"})),
    )
    with pytest.raises(LLMError, match="authentication failed"):
        provider.initialize()
    assert provider._reachable is False
    assert provider._client is None


@pytest.mark.unit
def test_azure_connection_check_rejects_unauthorized_key() -> None:
    provider = AzureOpenAIProvider(
        endpoint="https://example.openai.azure.com",
        api_key="bad-key",
        deployment_name="deployment",
        transport=httpx.MockTransport(lambda _request: httpx.Response(401, json={"error": "bad"})),
    )
    with pytest.raises(LLMError, match="authentication failed"):
        provider.initialize()
    assert provider._reachable is False
    assert provider._client is None


@pytest.mark.unit
def test_openai_compatible_generation_reports_auth_failure_clearly() -> None:
    provider = OpenAICompatibleProvider(
        "https://api.example.test/v1",
        "model",
        api_key="bad-key",
        transport=httpx.MockTransport(lambda _request: httpx.Response(401, json={"error": "bad"})),
    )
    with pytest.raises(LLMError, match="authentication failed"):
        provider.generate("hello")


@pytest.mark.unit
def test_openai_null_reasoning_content_is_empty_not_the_word_none() -> None:
    provider = OpenAICompatibleProvider(
        base_url="https://api.test/v1",
        model="reasoner",
        transport=httpx.MockTransport(
            lambda _request: httpx.Response(200, json={"choices": [{"message": {"content": None}}]})
        ),
    )

    assert provider.generate("hello") == ""


@pytest.mark.unit
def test_openai_reasoning_effort_is_sent_and_retried_when_unsupported() -> None:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        payload = json.loads(request.content)
        if payload.get("reasoning_effort") == "none":
            return httpx.Response(400, json={"error": "unknown parameter"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "ready"}}]})

    provider = OpenAICompatibleProvider(
        base_url="https://api.test/v1",
        model="reasoner",
        transport=httpx.MockTransport(respond),
    )

    assert provider.generate("hello", reasoning_effort="none") == "ready"
    assert len(requests) == 2
    assert json.loads(requests[0].content)["reasoning_effort"] == "none"
    assert "reasoning_effort" not in json.loads(requests[1].content)


@pytest.mark.unit
def test_openai_generate_messages_preserves_system_and_user_roles() -> None:
    captured: list[dict[str, object]] = []

    def respond(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "cleaned"}}]})

    provider = OpenAICompatibleProvider(
        base_url="https://api.test/v1",
        model="editor",
        transport=httpx.MockTransport(respond),
    )
    messages = [
        {"role": "system", "content": "Copy words exactly."},
        {"role": "user", "content": "Input: raw text\nOutput:"},
    ]

    assert provider.generate_messages(messages, reasoning_effort="none") == "cleaned"
    assert captured[0]["messages"] == messages
    assert captured[0]["reasoning_effort"] == "none"


@pytest.mark.unit
def test_anthropic_generate_and_stream_use_messages_api() -> None:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        payload = json.loads(request.content)
        if payload["stream"]:
            event = {
                "type": "content_block_delta",
                "delta": {"type": "text_delta", "text": "streamed"},
            }
            return httpx.Response(
                200, text=f"event: content_block_delta\ndata: {json.dumps(event)}\n\n"
            )
        return httpx.Response(200, json={"content": [{"type": "text", "text": "generated"}]})

    provider = AnthropicProvider(
        "anthropic-secret",
        "claude-test",
        transport=httpx.MockTransport(respond),
    )
    assert provider.generate("hello") == "generated"
    streamed = "".join(provider.stream_chat([ChatMessage(role="user", content="hello")]))
    assert streamed == "streamed"
    assert requests[0].url.path == "/v1/messages"
    assert requests[0].headers["x-api-key"] == "anthropic-secret"
    assert requests[0].headers["anthropic-version"] == "2023-06-01"
    assert json.loads(requests[0].content)["model"] == "claude-test"


@pytest.mark.unit
def test_provider_models_route_fetches_and_filters_opencode_catalog(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import groundcontrol.api.routes.llm as llm_routes

    calls: list[tuple[str, dict[str, str]]] = []

    class FakeResponse:
        status_code = 200

        def __init__(self, body: dict[str, object]) -> None:
            self._body = body

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return self._body

    class FakeClient:
        def __init__(self, **_kwargs: object) -> None:
            pass

        async def __aenter__(self) -> FakeClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def get(self, url: str, headers: dict[str, str] | None = None) -> FakeResponse:
            calls.append((url, headers or {}))
            if url.endswith("/usage"):
                return FakeResponse({"usage": {}})
            return FakeResponse(
                {
                    "data": [
                        {
                            "id": "glm-5",
                            "name": "GLM 5",
                            "type": "chat",
                            "description": "General",
                        },
                        {"id": "embed-1", "name": "Embed", "type": "embedding"},
                    ]
                }
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    response = asyncio.run(
        llm_routes.list_provider_models(
            llm_routes.ProviderModelsRequest(provider_id="opencode_go", api_key="go-secret")
        )
    )
    assert calls[0][0] == "https://opencode.ai/inference/go/v1/usage"
    assert calls[0][1]["Authorization"] == "Bearer go-secret"
    assert calls[0][1]["User-Agent"] == f"GroundControl/{__version__}"
    assert calls[1][0] == "https://opencode.ai/inference/go/v1/models"
    assert [model.id for model in response.models] == ["glm-5"]


@pytest.mark.unit
def test_provider_models_route_requires_opencode_key() -> None:
    from fastapi import HTTPException

    import groundcontrol.api.routes.llm as llm_routes

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            llm_routes.list_provider_models(
                llm_routes.ProviderModelsRequest(provider_id="opencode_go")
            )
        )
    assert exc_info.value.status_code == 400
    assert "API key" in str(exc_info.value.detail)


@pytest.mark.unit
def test_provider_models_route_rejects_invalid_opencode_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi import HTTPException

    import groundcontrol.api.routes.llm as llm_routes

    class UnauthorizedResponse:
        status_code = 401

        def raise_for_status(self) -> None:
            raise AssertionError("401 should be handled before raise_for_status")

    class FakeClient:
        def __init__(self, **_kwargs: object) -> None:
            pass

        async def __aenter__(self) -> FakeClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def get(
            self, _url: str, headers: dict[str, str] | None = None
        ) -> UnauthorizedResponse:
            _ = headers
            return UnauthorizedResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            llm_routes.list_provider_models(
                llm_routes.ProviderModelsRequest(provider_id="opencode_go", api_key="bad")
            )
        )
    assert exc_info.value.status_code == 401
    assert "rejected" in str(exc_info.value.detail)
