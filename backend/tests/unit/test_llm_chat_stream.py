"""Unit tests for streaming chat: message encoding, stream parsing and provider ``stream_chat``."""

from __future__ import annotations

import base64
import json
import threading
from collections.abc import Callable, Iterator, Sequence
from typing import Any

import httpx
import pytest

from groundcontrol.llm import (
    ChatLLMProvider,
    ChatMessage,
    ImageAttachment,
    LLMCancelledError,
    LLMError,
    LLMProviderMetadata,
    LLMVisionUnsupportedError,
    as_chat_provider,
)
from groundcontrol.llm._chat import (
    GenerateChatAdapter,
    _payload_has_images,  # pyright: ignore[reportPrivateUsage]
    adapt_openai_parameters,
    classify_http_error,
    flatten_messages,
    has_images,
    ollama_delta,
    ollama_messages,
    openai_delta,
    openai_messages,
)
from groundcontrol.llm._http_providers import (
    AzureOpenAIProvider,
    CustomRESTProvider,
    LMStudioProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
)
from groundcontrol.llm._llama_cpp import LlamaCppProvider

pytestmark = pytest.mark.unit

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_PNG = ImageAttachment("image/png", b"\x89PNG-fake", 10, 20, "screenshot")
_JPEG = ImageAttachment("image/jpeg", b"\xff\xd8jpeg", 30, 40, "photo.jpg")

Handler = Callable[[httpx.Request], httpx.Response]


class _Recorder:
    """Mock transport handler returning queued responses and recording requests."""

    def __init__(self, *responses: httpx.Response | Exception) -> None:
        self._responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def payload(self, index: int = 0) -> dict[str, Any]:
        """Return the decoded JSON body of request *index*."""
        body: dict[str, Any] = json.loads(self.requests[index].content)
        return body

    @property
    def transport(self) -> httpx.MockTransport:
        """Return a transport routed through this recorder."""
        return httpx.MockTransport(self)


def _sse(*objects: dict[str, Any] | str) -> bytes:
    """Encode *objects* as server-sent events (strings are emitted verbatim as data)."""
    lines: list[str] = []
    for obj in objects:
        data = obj if isinstance(obj, str) else json.dumps(obj)
        lines.append(f"data: {data}\n\n")
    return "".join(lines).encode()


def _chunk(content: str | None = None, finish: str | None = None) -> dict[str, Any]:
    delta: dict[str, Any] = {} if content is None else {"content": content}
    return {"choices": [{"delta": delta, "finish_reason": finish}]}


def _ndjson(*objects: dict[str, Any]) -> bytes:
    return "".join(json.dumps(obj) + "\n" for obj in objects).encode()


def _consume_and_cancel(
    stream: Iterator[str], cancel: threading.Event, received: list[str]
) -> None:
    """Collect deltas from *stream*, setting *cancel* after the first one."""
    for delta in stream:
        received.append(delta)
        cancel.set()


def _user(text: str = "hi", images: tuple[ImageAttachment, ...] = ()) -> ChatMessage:
    return ChatMessage("user", text, images)


def _openai(recorder: _Recorder, api_key: str | None = "sk-test") -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        base_url="http://llm.local/",
        model="gpt-x",
        api_key=api_key,
        transport=recorder.transport,
    )


def _azure(recorder: _Recorder) -> AzureOpenAIProvider:
    return AzureOpenAIProvider(
        endpoint="https://res.openai.azure.com/",
        api_key="azure-key",
        deployment_name="gpt4o-dep",
        api_version="2024-12-01-preview",
        transport=recorder.transport,
    )


def _ollama(recorder: _Recorder) -> OllamaProvider:
    return OllamaProvider(
        base_url="http://ollama.local", model="llava", transport=recorder.transport
    )


# ---------------------------------------------------------------------------
# Message encoding
# ---------------------------------------------------------------------------


class TestEncoding:
    def test_openai_messages_text_only_keeps_plain_string(self) -> None:
        encoded = openai_messages([ChatMessage("system", "sys"), _user("hello")])
        assert encoded == [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "hello"},
        ]

    def test_openai_messages_images_become_data_url_parts(self) -> None:
        encoded = openai_messages([_user("look", (_PNG, _JPEG))])
        content = encoded[0]["content"]
        assert content[0] == {"type": "text", "text": "look"}
        png_b64 = base64.b64encode(_PNG.data).decode("ascii")
        jpeg_b64 = base64.b64encode(_JPEG.data).decode("ascii")
        assert content[1] == {
            "type": "image_url",
            "image_url": {"url": f"data:image/png;base64,{png_b64}", "detail": "auto"},
        }
        assert content[2]["image_url"]["url"] == f"data:image/jpeg;base64,{jpeg_b64}"

    def test_ollama_messages_text_only_has_no_images_key(self) -> None:
        assert ollama_messages([_user("x")]) == [{"role": "user", "content": "x"}]

    def test_ollama_messages_images_are_base64(self) -> None:
        encoded = ollama_messages([_user("x", (_PNG,))])
        assert encoded[0]["images"] == [base64.b64encode(_PNG.data).decode("ascii")]
        assert encoded[0]["content"] == "x"

    def test_flatten_messages(self) -> None:
        flat = flatten_messages(
            [ChatMessage("system", "s"), _user("u"), ChatMessage("assistant", "a")]
        )
        assert flat == "System: s\n\nUser: u\n\nAssistant: a\n\nAssistant:"

    def test_has_images(self) -> None:
        assert not has_images([_user("a"), ChatMessage("assistant", "b")])
        assert has_images([_user("a"), _user("b", (_PNG,))])
        assert not has_images([])


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------


class TestHelpers:
    def test_classify_vision_error_requires_images_and_hint(self) -> None:
        err = classify_http_error(400, "Image input not supported", had_images=True, provider="P")
        assert isinstance(err, LLMVisionUnsupportedError)
        plain = classify_http_error(
            400, "Image input not supported", had_images=False, provider="P"
        )
        assert type(plain) is LLMError
        other = classify_http_error(500, "image", had_images=True, provider="P")
        assert type(other) is LLMError

    def test_classify_truncates_body(self) -> None:
        err = classify_http_error(500, "x" * 1000, had_images=False, provider="P")
        assert "x" * 300 in str(err)
        assert "x" * 301 not in str(err)

    def test_openai_delta_variants(self) -> None:
        assert openai_delta({"choices": []}) == (None, False)
        assert openai_delta({}) == (None, False)
        assert openai_delta({"choices": ["bad"]}) == (None, False)
        assert openai_delta(_chunk("hi")) == ("hi", False)
        assert openai_delta(_chunk(None, "stop")) == (None, True)
        assert openai_delta({"choices": [{"delta": {"content": 5}}]}) == (None, False)

    def test_ollama_delta_variants(self) -> None:
        assert ollama_delta({"message": {"content": "a"}, "done": False}) == ("a", False)
        assert ollama_delta({"done": True}) == (None, True)
        with pytest.raises(LLMError, match="model not found"):
            ollama_delta({"error": "model not found"})

    @pytest.mark.parametrize(
        ("payload", "expected"),
        [
            ({}, False),
            ({"messages": "not a list"}, False),
            ({"messages": ["not a dict", {"role": "user", "content": "x"}]}, False),
            ({"messages": [{"content": [{"type": "text", "text": "x"}]}]}, False),
            ({"messages": [{"content": [{"type": "image_url"}]}]}, True),
            ({"messages": [{"content": "x", "images": ["abc"]}]}, True),
        ],
    )
    def test_payload_has_images(self, payload: dict[str, Any], expected: bool) -> None:
        assert _payload_has_images(payload) is expected

    def test_adapt_parameters(self) -> None:
        payload = {"max_tokens": 5, "temperature": 0.3, "stream": True}
        adapted = adapt_openai_parameters(payload, LLMError("Unsupported parameter: 'max_tokens'"))
        assert adapted == {"max_completion_tokens": 5, "temperature": 0.3, "stream": True}
        adapted_t = adapt_openai_parameters(payload, LLMError("'temperature' unsupported"))
        assert adapted_t == {"max_tokens": 5, "stream": True}
        assert adapt_openai_parameters(payload, LLMError("rate limited")) is None
        assert payload == {"max_tokens": 5, "temperature": 0.3, "stream": True}


# ---------------------------------------------------------------------------
# OpenAI-compatible streaming
# ---------------------------------------------------------------------------


class TestOpenAICompatibleStream:
    def test_streams_deltas_and_sends_stream_payload(self) -> None:
        body = (
            b": keep-alive comment\n\n"
            + _sse(_chunk("Hel"), _chunk("lo"))
            + b"\n\n"
            + b"data: {not json}\n\n"
            + _sse(_chunk(" world"), _chunk(None, "stop"), "[DONE]")
        )
        rec = _Recorder(httpx.Response(200, content=body))
        provider = _openai(rec)
        out = list(provider.stream_chat([_user("hi")], temperature=0.5, max_tokens=7))
        assert out == ["Hel", "lo", " world"]
        request = rec.requests[0]
        assert str(request.url) == "http://llm.local/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer sk-test"
        payload = rec.payload()
        assert payload["stream"] is True
        assert payload["model"] == "gpt-x"
        assert payload["max_tokens"] == 7
        assert payload["temperature"] == 0.5
        assert payload["messages"] == [{"role": "user", "content": "hi"}]
        assert "reasoning_effort" not in payload

    def test_stream_reasoning_effort_is_opt_in(self) -> None:
        rec = _Recorder(httpx.Response(200, content=_sse(_chunk("ok"), "[DONE]")))
        out = list(_openai(rec).stream_chat([_user()], reasoning_effort="none"))
        assert out == ["ok"]
        assert rec.payload()["reasoning_effort"] == "none"

    def test_no_auth_header_without_key(self) -> None:
        rec = _Recorder(httpx.Response(200, content=_sse("[DONE]")))
        list(_openai(rec, api_key=None).stream_chat([_user()]))
        assert "authorization" not in rec.requests[0].headers

    def test_done_marker_stops_stream(self) -> None:
        rec = _Recorder(httpx.Response(200, content=_sse(_chunk("a"), "[DONE]", _chunk("b"))))
        assert list(_openai(rec).stream_chat([_user()])) == ["a"]

    def test_finish_reason_stops_stream(self) -> None:
        body = _sse(_chunk("a", "stop"), _chunk("ignored"))
        rec = _Recorder(httpx.Response(200, content=body))
        assert list(_openai(rec).stream_chat([_user()])) == ["a"]

    def test_non_object_json_line_skipped(self) -> None:
        rec = _Recorder(httpx.Response(200, content=_sse("[1, 2]", _chunk("ok"), "[DONE]")))
        assert list(_openai(rec).stream_chat([_user()])) == ["ok"]

    def test_chunks_split_across_network_reads(self) -> None:
        raw = _sse(_chunk("abc"), _chunk("def"), "[DONE]")
        pieces = [raw[i : i + 7] for i in range(0, len(raw), 7)]
        rec = _Recorder(httpx.Response(200, content=iter(pieces)))
        assert list(_openai(rec).stream_chat([_user()])) == ["abc", "def"]

    def test_http_500_raises_llm_error(self) -> None:
        rec = _Recorder(httpx.Response(500, content=b"internal boom"))
        with pytest.raises(LLMError, match="HTTP 500") as info:
            list(_openai(rec).stream_chat([_user()]))
        assert type(info.value) is LLMError
        assert len(rec.requests) == 1

    def test_vision_rejection_with_images(self) -> None:
        rec = _Recorder(httpx.Response(400, content=b"This model does not support image input"))
        with pytest.raises(LLMVisionUnsupportedError):
            list(_openai(rec).stream_chat([_user("x", (_PNG,))]))
        assert len(rec.requests) == 1
        content = rec.payload()["messages"][0]["content"]
        assert content[1]["type"] == "image_url"

    def test_same_400_without_images_is_plain_error(self) -> None:
        rec = _Recorder(httpx.Response(400, content=b"This model does not support image input"))
        with pytest.raises(LLMError) as info:
            list(_openai(rec).stream_chat([_user("x")]))
        assert type(info.value) is LLMError

    def test_retries_with_max_completion_tokens(self) -> None:
        rec = _Recorder(
            httpx.Response(
                400,
                content=b"Unsupported parameter: 'max_tokens' is not supported with this model. "
                b"Use 'max_completion_tokens' instead.",
            ),
            httpx.Response(200, content=_sse(_chunk("ok"), "[DONE]")),
        )
        out = list(_openai(rec).stream_chat([_user()], max_tokens=11))
        assert out == ["ok"]
        assert len(rec.requests) == 2
        second = rec.payload(1)
        assert "max_tokens" not in second
        assert second["max_completion_tokens"] == 11
        assert second["temperature"] == 0.3

    def test_retries_without_temperature(self) -> None:
        rec = _Recorder(
            httpx.Response(400, content=b"Unsupported value: 'temperature' does not support 0.3"),
            httpx.Response(200, content=_sse(_chunk("ok"), "[DONE]")),
        )
        assert list(_openai(rec).stream_chat([_user()])) == ["ok"]
        second = rec.payload(1)
        assert "temperature" not in second
        assert second["max_tokens"] == 1024

    def test_retry_failure_propagates(self) -> None:
        rec = _Recorder(
            httpx.Response(400, content=b"Unsupported parameter: 'max_tokens'"),
            httpx.Response(500, content=b"still broken"),
        )
        with pytest.raises(LLMError, match="still broken"):
            list(_openai(rec).stream_chat([_user()]))
        assert len(rec.requests) == 2

    def test_no_retry_after_deltas_yielded(self) -> None:
        def broken_stream() -> Iterator[bytes]:
            yield _sse(_chunk("partial"))
            raise httpx.ReadError("connection reset: max_tokens")

        rec = _Recorder(httpx.Response(200, content=broken_stream()))
        received: list[str] = []
        with pytest.raises(LLMError):
            received.extend(_openai(rec).stream_chat([_user()]))
        assert received == ["partial"]
        assert len(rec.requests) == 1

    def test_cancel_before_stream(self) -> None:
        rec = _Recorder(httpx.Response(200, content=_sse(_chunk("a"))))
        cancel = threading.Event()
        cancel.set()
        with pytest.raises(LLMCancelledError):
            list(_openai(rec).stream_chat([_user()], cancel=cancel))
        assert rec.requests == []

    def test_cancel_mid_stream(self) -> None:
        rec = _Recorder(httpx.Response(200, content=_sse(_chunk("a"), _chunk("b"), _chunk("c"))))
        cancel = threading.Event()
        received: list[str] = []
        with pytest.raises(LLMCancelledError):
            _consume_and_cancel(
                _openai(rec).stream_chat([_user()], cancel=cancel), cancel, received
            )
        assert received == ["a"]
        assert len(rec.requests) == 1

    def test_connect_error_becomes_llm_error(self) -> None:
        rec = _Recorder(httpx.ConnectError("refused"))
        with pytest.raises(LLMError, match="streaming request failed"):
            list(_openai(rec).stream_chat([_user()]))

    def test_lm_studio_uses_openai_stream(self) -> None:
        rec = _Recorder(httpx.Response(200, content=_sse(_chunk("x"), "[DONE]")))
        provider = LMStudioProvider(base_url="http://lms.local", transport=rec.transport)
        assert list(provider.stream_chat([_user()])) == ["x"]
        assert str(rec.requests[0].url) == "http://lms.local/v1/chat/completions"
        assert "authorization" not in rec.requests[0].headers

    def test_lm_studio_error_uses_display_name(self) -> None:
        rec = _Recorder(httpx.Response(503, content=b"down"))
        provider = LMStudioProvider(base_url="http://lms.local", transport=rec.transport)
        with pytest.raises(LLMError, match="LM Studio"):
            list(provider.stream_chat([_user()]))


# ---------------------------------------------------------------------------
# Azure
# ---------------------------------------------------------------------------


class TestAzureStream:
    def test_url_headers_and_content_filter_chunks(self) -> None:
        body = _sse(
            {"choices": [], "prompt_filter_results": [{"prompt_index": 0}]},
            _chunk("Hi"),
            _chunk(" there"),
            _chunk(None, "stop"),
            "[DONE]",
        )
        rec = _Recorder(httpx.Response(200, content=body))
        out = list(_azure(rec).stream_chat([_user("q", (_PNG,))]))
        assert out == ["Hi", " there"]
        request = rec.requests[0]
        assert str(request.url) == (
            "https://res.openai.azure.com/openai/deployments/gpt4o-dep/chat/completions"
            "?api-version=2024-12-01-preview"
        )
        assert request.headers["api-key"] == "azure-key"
        assert "authorization" not in request.headers
        payload = rec.payload()
        assert payload["stream"] is True
        assert "model" not in payload
        assert payload["messages"][0]["content"][1]["type"] == "image_url"

    def test_azure_max_tokens_adaptation(self) -> None:
        rec = _Recorder(
            httpx.Response(
                400,
                content=b'{"error":{"message":"Unsupported parameter: \'max_tokens\' is not '
                b"supported with this model. Use 'max_completion_tokens' instead.\"}}",
            ),
            httpx.Response(200, content=_sse(_chunk("ok"), "[DONE]")),
        )
        assert list(_azure(rec).stream_chat([_user()], max_tokens=3)) == ["ok"]
        assert rec.payload(1)["max_completion_tokens"] == 3

    def test_azure_error_mentions_provider(self) -> None:
        rec = _Recorder(httpx.Response(500, content=b"oops"))
        with pytest.raises(LLMError, match="Azure OpenAI"):
            list(_azure(rec).stream_chat([_user()]))


# ---------------------------------------------------------------------------
# Ollama
# ---------------------------------------------------------------------------


class TestOllamaStream:
    def test_ndjson_stream_and_payload(self) -> None:
        body = _ndjson(
            {"message": {"role": "assistant", "content": "Hel"}, "done": False},
            {"message": {"role": "assistant", "content": "lo"}, "done": False},
            {"message": {"role": "assistant", "content": ""}, "done": True},
            {"message": {"content": "after done"}, "done": False},
        )
        rec = _Recorder(httpx.Response(200, content=body))
        out = list(_ollama(rec).stream_chat([_user("x", (_PNG,))], temperature=0.1, max_tokens=9))
        assert out == ["Hel", "lo"]
        assert str(rec.requests[0].url) == "http://ollama.local/api/chat"
        payload = rec.payload()
        assert payload["stream"] is True
        assert payload["model"] == "llava"
        assert payload["options"] == {"temperature": 0.1, "num_predict": 9}
        assert payload["messages"][0]["images"] == [base64.b64encode(_PNG.data).decode("ascii")]

    def test_error_object_raises(self) -> None:
        body = _ndjson({"message": {"content": "a"}}, {"error": "out of memory"})
        rec = _Recorder(httpx.Response(200, content=body))
        received: list[str] = []
        with pytest.raises(LLMError, match="out of memory"):
            received.extend(_ollama(rec).stream_chat([_user()]))
        assert received == ["a"]

    def test_vision_rejection(self) -> None:
        rec = _Recorder(httpx.Response(400, content=b'{"error":"model does not support images"}'))
        with pytest.raises(LLMVisionUnsupportedError):
            list(_ollama(rec).stream_chat([_user("x", (_PNG,))]))

    def test_http_500(self) -> None:
        rec = _Recorder(httpx.Response(500, content=b"boom"))
        with pytest.raises(LLMError, match="Ollama request failed with HTTP 500"):
            list(_ollama(rec).stream_chat([_user()]))

    def test_connect_error(self) -> None:
        rec = _Recorder(httpx.ConnectError("refused"))
        with pytest.raises(LLMError, match="Ollama streaming request failed"):
            list(_ollama(rec).stream_chat([_user()]))


# ---------------------------------------------------------------------------
# Custom REST
# ---------------------------------------------------------------------------


class TestCustomRESTStream:
    def _provider(self, rec: _Recorder) -> CustomRESTProvider:
        return CustomRESTProvider(
            url="http://custom.local/gen", response_path="out", transport=rec.transport
        )

    def test_yields_single_generate_result(self) -> None:
        rec = _Recorder(httpx.Response(200, json={"out": "whole reply"}))
        out = list(self._provider(rec).stream_chat([ChatMessage("system", "s"), _user("u")]))
        assert out == ["whole reply"]
        assert rec.payload() == {"prompt": "System: s\n\nUser: u\n\nAssistant:"}

    def test_images_rejected_without_request(self) -> None:
        rec = _Recorder()
        with pytest.raises(LLMVisionUnsupportedError):
            list(self._provider(rec).stream_chat([_user("x", (_PNG,))]))
        assert rec.requests == []

    def test_cancelled_after_generate_yields_nothing(self) -> None:
        rec = _Recorder(httpx.Response(200, json={"out": "reply"}))
        cancel = threading.Event()
        cancel.set()
        assert list(self._provider(rec).stream_chat([_user()], cancel=cancel)) == []


# ---------------------------------------------------------------------------
# llama.cpp
# ---------------------------------------------------------------------------


class _FakeLlama:
    """Stand-in for ``llama_cpp.Llama`` streaming chat completions."""

    def __init__(self, chunks: Sequence[dict[str, Any]], *, fail: Exception | None = None) -> None:
        self._chunks = list(chunks)
        self._fail = fail
        self.calls: list[dict[str, Any]] = []

    def create_chat_completion(self, **kwargs: Any) -> Iterator[dict[str, Any]]:
        self.calls.append(kwargs)
        if self._fail is not None:
            raise self._fail
        return iter(self._chunks)


def _llama_chunk(content: str | None) -> dict[str, Any]:
    delta: dict[str, Any] = {"role": "assistant"} if content is None else {"content": content}
    return {"choices": [{"delta": delta}]}


class TestLlamaCppStream:
    def test_yields_deltas(self) -> None:
        fake = _FakeLlama(
            [_llama_chunk(None), _llama_chunk("a"), _llama_chunk(""), _llama_chunk("b")]
        )
        provider = LlamaCppProvider()
        provider._model = fake  # pyright: ignore[reportPrivateUsage]
        out = list(
            provider.stream_chat(
                [ChatMessage("system", "s"), _user("u")], temperature=0.2, max_tokens=5
            )
        )
        assert out == ["a", "b"]
        assert fake.calls == [
            {
                "messages": [
                    {"role": "system", "content": "s"},
                    {"role": "user", "content": "u"},
                ],
                "temperature": 0.2,
                "max_tokens": 5,
                "stream": True,
            }
        ]

    def test_not_initialised(self) -> None:
        with pytest.raises(LLMError, match="not initialized"):
            list(LlamaCppProvider().stream_chat([_user()]))

    def test_images_rejected(self) -> None:
        provider = LlamaCppProvider()
        provider._model = _FakeLlama([])  # pyright: ignore[reportPrivateUsage]
        with pytest.raises(LLMVisionUnsupportedError):
            list(provider.stream_chat([_user("x", (_PNG,))]))

    def test_cancel(self) -> None:
        provider = LlamaCppProvider()
        provider._model = _FakeLlama(  # pyright: ignore[reportPrivateUsage]
            [_llama_chunk("a"), _llama_chunk("b")]
        )
        cancel = threading.Event()
        received: list[str] = []
        with pytest.raises(LLMCancelledError):
            _consume_and_cancel(provider.stream_chat([_user()], cancel=cancel), cancel, received)
        assert received == ["a"]

    def test_backend_failure_wrapped(self) -> None:
        provider = LlamaCppProvider()
        provider._model = _FakeLlama(  # pyright: ignore[reportPrivateUsage]
            [], fail=RuntimeError("kv cache full")
        )
        with pytest.raises(LLMError, match="kv cache full"):
            list(provider.stream_chat([_user()]))

    def test_malformed_chunk_wrapped(self) -> None:
        provider = LlamaCppProvider()
        provider._model = _FakeLlama([{"choices": []}])  # pyright: ignore[reportPrivateUsage]
        with pytest.raises(LLMError, match="generation failed"):
            list(provider.stream_chat([_user()]))


# ---------------------------------------------------------------------------
# Adapter and supports_vision
# ---------------------------------------------------------------------------


class _GenerateOnly:
    """Provider implementing only the :class:`LLMProvider` methods."""

    def __init__(self, reply: str = "reply") -> None:
        self.reply = reply
        self.prompts: list[tuple[str, float, int]] = []

    def initialize(self) -> None:
        """No-op."""

    def generate(self, prompt: str, *, temperature: float = 0.3, max_tokens: int = 1024) -> str:
        self.prompts.append((prompt, temperature, max_tokens))
        return self.reply

    def shutdown(self) -> None:
        """No-op."""

    def validate(self) -> bool:
        return True

    def metadata(self) -> LLMProviderMetadata:
        return LLMProviderMetadata(provider_id="plain", display_name="Plain", is_local=True)


class TestAdapter:
    @pytest.mark.parametrize(
        "provider",
        [
            OllamaProvider(),
            OpenAICompatibleProvider(base_url="http://x", model="m"),
            LMStudioProvider(),
            CustomRESTProvider(url="http://x"),
            AzureOpenAIProvider(endpoint="https://x", api_key="k", deployment_name="d"),
            LlamaCppProvider(),
        ],
    )
    def test_builtin_providers_are_returned_as_is(self, provider: Any) -> None:
        assert as_chat_provider(provider) is provider
        assert isinstance(provider, ChatLLMProvider)

    @pytest.mark.parametrize(
        ("provider", "expected"),
        [
            (OllamaProvider(), True),
            (OpenAICompatibleProvider(base_url="http://x", model="m"), True),
            (LMStudioProvider(), True),
            (AzureOpenAIProvider(endpoint="https://x", api_key="k", deployment_name="d"), True),
            (CustomRESTProvider(url="http://x"), False),
            (LlamaCppProvider(), False),
        ],
    )
    def test_supports_vision(self, provider: ChatLLMProvider, expected: bool) -> None:
        assert provider.supports_vision() is expected

    def test_plain_provider_is_wrapped(self) -> None:
        plain = _GenerateOnly()
        chat = as_chat_provider(plain)
        assert isinstance(chat, GenerateChatAdapter)
        assert chat.supports_vision() is False
        out = list(chat.stream_chat([_user("hello")], temperature=0.7, max_tokens=12))
        assert out == ["reply"]
        assert plain.prompts == [("User: hello\n\nAssistant:", 0.7, 12)]

    def test_adapter_empty_reply_yields_nothing(self) -> None:
        assert list(GenerateChatAdapter(_GenerateOnly("")).stream_chat([_user()])) == []

    def test_adapter_rejects_images(self) -> None:
        plain = _GenerateOnly()
        with pytest.raises(LLMVisionUnsupportedError):
            list(GenerateChatAdapter(plain).stream_chat([_user("x", (_PNG,))]))
        assert plain.prompts == []

    def test_adapter_cancel_before_generate(self) -> None:
        plain = _GenerateOnly()
        cancel = threading.Event()
        cancel.set()
        with pytest.raises(LLMCancelledError):
            list(GenerateChatAdapter(plain).stream_chat([_user()], cancel=cancel))
        assert plain.prompts == []

    def test_adapter_cancel_during_generate(self) -> None:
        cancel = threading.Event()

        class _Cancelling(_GenerateOnly):
            def generate(
                self, prompt: str, *, temperature: float = 0.3, max_tokens: int = 1024
            ) -> str:
                cancel.set()
                return "late"

        with pytest.raises(LLMCancelledError):
            list(GenerateChatAdapter(_Cancelling()).stream_chat([_user()], cancel=cancel))
