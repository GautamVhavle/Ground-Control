"""Tests for OpenCode Go, Anthropic and live provider model discovery."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from groundcontrol.llm._http_providers import (
    AnthropicProvider,
    OpenCodeGoProvider,
    _openai_api_root,
)
from groundcontrol.llm._types import ChatMessage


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
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "ready"}}]},
        )

    provider = OpenCodeGoProvider("go-secret", "glm-5", transport=httpx.MockTransport(respond))
    provider.initialize()
    assert provider.generate("hello") == "ready"

    usage, chat = requests
    assert str(usage.url) == "https://opencode.ai/inference/go/v1/usage"
    assert str(chat.url) == "https://opencode.ai/inference/go/openai/v1/chat/completions"
    assert usage.headers["authorization"] == "Bearer go-secret"
    assert usage.headers["user-agent"] == "GroundControl/1.2.0"
    assert usage.headers["x-opencode-session"] == chat.headers["x-opencode-session"]
    assert chat.headers["x-opencode-session"]
    payload = json.loads(chat.content)
    assert payload["model"] == "glm-5"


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
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "data": [
                    {"id": "glm-5", "name": "GLM 5", "type": "chat", "description": "General"},
                    {"id": "embed-1", "name": "Embed", "type": "embedding"},
                ]
            }

    class FakeClient:
        def __init__(self, **_kwargs: object) -> None:
            pass

        async def __aenter__(self) -> FakeClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def get(self, url: str, headers: dict[str, str] | None = None) -> FakeResponse:
            calls.append((url, headers or {}))
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    response = asyncio.run(
        llm_routes.list_provider_models(llm_routes.ProviderModelsRequest(provider_id="opencode_go"))
    )
    assert calls[0][0] == "https://opencode.ai/inference/go/v1/models"
    assert calls[0][1]["User-Agent"] == "GroundControl/1.2.0"
    assert [model.id for model in response.models] == ["glm-5"]
