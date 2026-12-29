"""Unit tests for the LLM provider layer (Task 6.x)."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from groundcontrol.llm import (
    LLMError,
    LLMProvider,
    LLMProviderMetadata,
    create_provider,
    detect_available_providers,
    get_llm_provider,
    set_llm_provider,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_provider(
    *,
    provider_id: str = "mock",
    display_name: str = "Mock Provider",
    is_local: bool = True,
    is_available: bool = True,
    generate_result: str = "generated text",
    validate_result: bool = True,
    initialize_raises: Exception | None = None,
    generate_raises: Exception | None = None,
) -> MagicMock:
    provider = MagicMock(spec=LLMProvider)
    meta = LLMProviderMetadata(
        provider_id=provider_id,
        display_name=display_name,
        is_local=is_local,
        is_available=is_available,
    )
    provider.metadata.return_value = meta
    provider.validate.return_value = validate_result
    if initialize_raises:
        provider.initialize.side_effect = initialize_raises
    else:
        provider.initialize.return_value = None
    if generate_raises:
        provider.generate.side_effect = generate_raises
    else:
        provider.generate.return_value = generate_result
    provider.shutdown.return_value = None
    return provider


def _make_client() -> TestClient:
    from groundcontrol.api.routes.llm import router

    app = FastAPI()
    app.include_router(router, prefix="/api")
    return TestClient(app)


# ---------------------------------------------------------------------------
# LLMProviderMetadata
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestLLMProviderMetadata:
    def test_defaults(self) -> None:
        meta = LLMProviderMetadata(
            provider_id="llama_cpp",
            display_name="llama.cpp",
            is_local=True,
        )
        assert meta.model_id is None
        assert meta.model_name is None
        assert meta.is_available is False

    def test_full_fields(self) -> None:
        meta = LLMProviderMetadata(
            provider_id="ollama",
            display_name="Ollama",
            is_local=True,
            model_id="llama2",
            model_name="Llama 2",
            is_available=True,
        )
        assert meta.provider_id == "ollama"
        assert meta.model_name == "Llama 2"
        assert meta.is_available is True


# ---------------------------------------------------------------------------
# Singleton accessors
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestLLMSingletonAccessors:
    def test_set_and_get(self) -> None:
        mock = _make_provider()
        set_llm_provider(mock)
        assert get_llm_provider() is mock

    def test_reset_to_none_triggers_create_on_next_get(self) -> None:
        mock = _make_provider()
        set_llm_provider(mock)
        set_llm_provider(None)
        # After reset, get_llm_provider should call create_provider().
        # Since settings default to a known provider, patch create_provider.
        new_mock = _make_provider(provider_id="ollama")
        with patch("groundcontrol.llm.create_provider", return_value=new_mock) as p:
            result = get_llm_provider()
            p.assert_called_once()
            assert result is new_mock

    def test_get_returns_existing_without_create(self) -> None:
        mock = _make_provider()
        set_llm_provider(mock)
        with patch("groundcontrol.llm.create_provider") as p:
            get_llm_provider()
            p.assert_not_called()


# ---------------------------------------------------------------------------
# create_provider
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestCreateProvider:
    def test_unknown_provider_id_raises(self) -> None:
        with pytest.raises(LLMError, match="Unknown LLM provider"):
            create_provider("nonexistent_provider")

    def test_ollama_provider_created(self) -> None:
        from groundcontrol.llm._http_providers import OllamaProvider

        with patch(
            "groundcontrol.llm._http_providers.OllamaProvider", spec=OllamaProvider
        ) as MockOllama:
            instance = MagicMock()
            MockOllama.return_value = instance
            result = create_provider("ollama")
            assert result is instance

    def test_lm_studio_provider_created(self) -> None:
        from groundcontrol.llm._http_providers import LMStudioProvider

        with patch(
            "groundcontrol.llm._http_providers.LMStudioProvider", spec=LMStudioProvider
        ) as MockLMS:
            instance = MagicMock()
            MockLMS.return_value = instance
            result = create_provider("lm_studio")
            assert result is instance

    def test_openai_compatible_provider_created(self) -> None:
        from groundcontrol.llm._http_providers import OpenAICompatibleProvider

        with patch(
            "groundcontrol.llm._http_providers.OpenAICompatibleProvider",
            spec=OpenAICompatibleProvider,
        ) as MockOAI:
            instance = MagicMock()
            MockOAI.return_value = instance
            result = create_provider("openai_compatible")
            assert result is instance

    def test_custom_rest_provider_created(self) -> None:
        from groundcontrol.llm._http_providers import CustomRESTProvider

        with patch(
            "groundcontrol.llm._http_providers.CustomRESTProvider",
            spec=CustomRESTProvider,
        ) as MockCR:
            instance = MagicMock()
            MockCR.return_value = instance
            result = create_provider("custom_rest")
            assert result is instance

    def test_llama_cpp_provider_created(self) -> None:
        from groundcontrol.llm._llama_cpp import LlamaCppProvider

        with patch(
            "groundcontrol.llm._llama_cpp.LlamaCppProvider", spec=LlamaCppProvider
        ) as MockLC:
            instance = MagicMock()
            MockLC.return_value = instance
            result = create_provider("llama_cpp")
            assert result is instance


@pytest.mark.unit
class TestLlamaCppChatCompletion:
    def test_generate_uses_chat_template_and_extracts_message(self) -> None:
        from groundcontrol.llm._llama_cpp import LlamaCppProvider

        model = MagicMock()
        model.create_chat_completion.return_value = {
            "choices": [{"message": {"content": "  revised text  "}}]
        }
        llama_class = MagicMock(return_value=model)
        with (
            patch("groundcontrol.llm._llama_cpp.Path.exists", return_value=True),
            patch.dict("sys.modules", {"llama_cpp": MagicMock(Llama=llama_class)}),
        ):
            provider = LlamaCppProvider(model_path="test.gguf")
            provider.initialize()

        assert provider.generate("correct this", temperature=0.7, max_tokens=50) == "revised text"
        model.create_chat_completion.assert_called_once_with(
            messages=[{"role": "user", "content": "correct this"}],
            temperature=0.7,
            max_tokens=50,
        )
        model.assert_not_called()

    def test_generate_wraps_chat_completion_failure(self) -> None:
        from groundcontrol.llm._llama_cpp import LlamaCppProvider

        model = MagicMock()
        model.create_chat_completion.side_effect = RuntimeError("inference failed")
        llama_class = MagicMock(return_value=model)
        with (
            patch("groundcontrol.llm._llama_cpp.Path.exists", return_value=True),
            patch.dict("sys.modules", {"llama_cpp": MagicMock(Llama=llama_class)}),
        ):
            provider = LlamaCppProvider(model_path="test.gguf")
            provider.initialize()

        with pytest.raises(LLMError, match=r"llama\.cpp generation failed: inference failed"):
            provider.generate("correct this")


# ---------------------------------------------------------------------------
# detect_available_providers
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_ollama_reuses_client_and_closes_on_shutdown() -> None:
    """Two generations use one connection pool, which shutdown releases."""
    from groundcontrol.llm._http_providers import OllamaProvider

    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"response": "done"})

    provider = OllamaProvider(transport=httpx.MockTransport(respond))
    provider.initialize()
    client = provider._client
    assert client is not None
    assert provider.generate("first") == "done"
    assert provider.generate("second") == "done"
    assert provider._client is client
    assert len(requests) == 3
    assert all(json.loads(request.content)["keep_alive"] == "30m" for request in requests[1:])
    assert not client.is_closed
    provider.shutdown()
    assert client.is_closed


@pytest.mark.unit
@pytest.mark.parametrize("kind", ["openai", "lm_studio", "custom", "azure"])
def test_http_provider_reuses_client_and_closes_on_shutdown(kind: str) -> None:
    """Each HTTP provider keeps its pool across requests and releases it."""
    from groundcontrol.llm._http_providers import (
        AzureOpenAIProvider,
        CustomRESTProvider,
        LMStudioProvider,
        OpenAICompatibleProvider,
    )

    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": []})
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "done"}}], "text": "done"}
        )

    transport = httpx.MockTransport(respond)
    if kind == "openai":
        provider = OpenAICompatibleProvider("http://localhost", "model", transport=transport)
    elif kind == "lm_studio":
        provider = LMStudioProvider(transport=transport)
    elif kind == "azure":
        provider = AzureOpenAIProvider("http://localhost", "key", "deployment", transport=transport)
    else:
        provider = CustomRESTProvider(
            "http://localhost/generate", response_path="text", transport=transport
        )

    provider.initialize()
    client = provider._client
    assert client is not None
    assert provider.generate("first") == "done"
    assert provider.generate("second") == "done"
    assert provider._client is client
    assert len(requests) == (2 if kind == "custom" else 3)
    provider.shutdown()
    assert client.is_closed
    assert provider._client is None


@pytest.mark.unit
def test_failed_http_initialization_closes_client() -> None:
    """A failed connectivity check must not leave an open pool behind."""
    from groundcontrol.llm._http_providers import OllamaProvider

    provider = OllamaProvider(transport=httpx.MockTransport(lambda request: httpx.Response(503)))
    with pytest.raises(LLMError, match="Ollama server unreachable"):
        provider.initialize()
    assert provider._client is None


@pytest.mark.unit
def test_standalone_validate_does_not_retain_client() -> None:
    """Availability detection constructs temporary probes, not persistent pools."""
    from groundcontrol.llm._http_providers import OllamaProvider

    provider = OllamaProvider(transport=httpx.MockTransport(lambda request: httpx.Response(200)))
    assert provider.validate()
    assert provider._client is None


@pytest.mark.unit
class TestDetectAvailableProviders:
    def test_returns_all_known_keys(self) -> None:
        mock_ollama = _make_provider(validate_result=False)
        mock_lms = _make_provider(validate_result=False)
        with (
            patch("groundcontrol.llm._http_providers.OllamaProvider", return_value=mock_ollama),
            patch("groundcontrol.llm._http_providers.LMStudioProvider", return_value=mock_lms),
        ):
            result = detect_available_providers()
        assert set(result.keys()) == {
            "llama_cpp",
            "ollama",
            "lm_studio",
            "openai_compatible",
            "custom_rest",
            "azure_openai",
        }

    def test_openai_compatible_always_false(self) -> None:
        mock_ollama = _make_provider(validate_result=False)
        mock_lms = _make_provider(validate_result=False)
        with (
            patch("groundcontrol.llm._http_providers.OllamaProvider", return_value=mock_ollama),
            patch("groundcontrol.llm._http_providers.LMStudioProvider", return_value=mock_lms),
        ):
            result = detect_available_providers()
        assert result["openai_compatible"] is False
        assert result["custom_rest"] is False

    def test_llama_cpp_true_when_package_available(self) -> None:
        mock_ollama = _make_provider(validate_result=False)
        mock_lms = _make_provider(validate_result=False)
        fake_llama = MagicMock()
        with (
            patch.dict("sys.modules", {"llama_cpp": fake_llama}),
            patch("groundcontrol.llm._http_providers.OllamaProvider", return_value=mock_ollama),
            patch("groundcontrol.llm._http_providers.LMStudioProvider", return_value=mock_lms),
        ):
            result = detect_available_providers()
        assert result["llama_cpp"] is True

    def test_llama_cpp_false_when_package_missing(self) -> None:
        mock_ollama = _make_provider(validate_result=False)
        mock_lms = _make_provider(validate_result=False)
        with (
            patch.dict("sys.modules", {"llama_cpp": None}),
            patch("groundcontrol.llm._http_providers.OllamaProvider", return_value=mock_ollama),
            patch("groundcontrol.llm._http_providers.LMStudioProvider", return_value=mock_lms),
        ):
            result = detect_available_providers()
        assert result["llama_cpp"] is False

    def test_ollama_availability_from_validate(self) -> None:
        mock_ollama = _make_provider(validate_result=True)
        mock_lms = _make_provider(validate_result=False)
        with (
            patch("groundcontrol.llm._http_providers.OllamaProvider", return_value=mock_ollama),
            patch("groundcontrol.llm._http_providers.LMStudioProvider", return_value=mock_lms),
        ):
            result = detect_available_providers()
        assert result["ollama"] is True
        assert result["lm_studio"] is False


# ---------------------------------------------------------------------------
# LLM API routes
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestLLMStatusRoute:
    def test_get_status_returns_provider_metadata(self) -> None:
        mock = _make_provider(provider_id="ollama", display_name="Ollama", is_available=True)
        set_llm_provider(mock)
        client = _make_client()
        resp = client.get("/api/llm/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["provider_id"] == "ollama"
        assert data["display_name"] == "Ollama"
        assert data["is_available"] is True

    def test_get_status_when_provider_raises(self) -> None:
        with patch("groundcontrol.llm.get_llm_provider", side_effect=LLMError("boom")):
            client = _make_client()
            resp = client.get("/api/llm/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_available"] is False


@pytest.mark.unit
class TestLLMInitializeRoute:
    def test_initialize_calls_provider(self) -> None:
        mock = _make_provider()
        set_llm_provider(mock)
        client = _make_client()
        resp = client.post("/api/llm/initialize")
        assert resp.status_code == 200
        mock.initialize.assert_called_once()

    def test_initialize_503_on_llm_error(self) -> None:
        mock = _make_provider(initialize_raises=LLMError("no model"))
        set_llm_provider(mock)
        client = _make_client()
        resp = client.post("/api/llm/initialize")
        assert resp.status_code == 503
        assert "no model" in resp.json()["detail"]


@pytest.mark.unit
class TestLLMShutdownRoute:
    def test_shutdown_calls_provider(self) -> None:
        mock = _make_provider()
        set_llm_provider(mock)
        client = _make_client()
        resp = client.post("/api/llm/shutdown")
        assert resp.status_code == 200
        mock.shutdown.assert_called_once()

    def test_shutdown_500_on_exception(self) -> None:
        mock = _make_provider()
        mock.shutdown.side_effect = RuntimeError("shutdown failed")
        set_llm_provider(mock)
        client = _make_client()
        resp = client.post("/api/llm/shutdown")
        assert resp.status_code == 500


@pytest.mark.unit
class TestLLMToggleRoute:
    def test_toggle_enable(self) -> None:
        mock = _make_provider()
        set_llm_provider(mock)
        with patch("groundcontrol.pipeline.set_pipeline") as mock_set:
            client = _make_client()
            resp = client.post("/api/llm/toggle", json={"enabled": True})
            mock_set.assert_called_once_with(None)
        assert resp.status_code == 200

    def test_toggle_disable(self) -> None:
        mock = _make_provider()
        set_llm_provider(mock)
        with patch("groundcontrol.pipeline.set_pipeline"):
            client = _make_client()
            resp = client.post("/api/llm/toggle", json={"enabled": False})
        assert resp.status_code == 200


@pytest.mark.unit
class TestLLMProvidersRoute:
    def test_list_providers_returns_dict(self) -> None:
        availability = {
            "llama_cpp": False,
            "ollama": True,
            "lm_studio": False,
            "openai_compatible": False,
            "custom_rest": False,
        }
        with patch(
            "groundcontrol.api.routes.llm.detect_available_providers", return_value=availability
        ):
            client = _make_client()
            resp = client.get("/api/llm/providers")
        assert resp.status_code == 200
        data = resp.json()
        assert data["providers"]["ollama"] is True
        assert data["providers"]["llama_cpp"] is False


@pytest.mark.unit
class TestLLMGenerateRoute:
    def test_generate_returns_text(self) -> None:
        mock = _make_provider(generate_result="Hello World")
        set_llm_provider(mock)
        client = _make_client()
        resp = client.post(
            "/api/llm/generate",
            json={"prompt": "Say hello", "temperature": 0.5, "max_tokens": 100},
        )
        assert resp.status_code == 200
        assert resp.json()["text"] == "Hello World"

    def test_generate_503_on_llm_error(self) -> None:
        mock = _make_provider(generate_raises=LLMError("inference failed"))
        set_llm_provider(mock)
        client = _make_client()
        resp = client.post(
            "/api/llm/generate",
            json={"prompt": "test", "temperature": 0.0, "max_tokens": 50},
        )
        assert resp.status_code == 503
        assert "inference failed" in resp.json()["detail"]

    def test_generate_passes_parameters(self) -> None:
        mock = _make_provider(generate_result="ok")
        set_llm_provider(mock)
        client = _make_client()
        client.post(
            "/api/llm/generate",
            json={"prompt": "test prompt", "temperature": 1.2, "max_tokens": 512},
        )
        mock.generate.assert_called_once_with("test prompt", temperature=1.2, max_tokens=512)

    def test_generate_validation_error_on_bad_temperature(self) -> None:
        mock = _make_provider()
        set_llm_provider(mock)
        client = _make_client()
        resp = client.post(
            "/api/llm/generate",
            json={"prompt": "test", "temperature": 99.0, "max_tokens": 50},
        )
        assert resp.status_code == 422
