"""Unit tests for the Voice Agent REST routes (``/api/agent``)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from groundcontrol.config.settings import (
    DEFAULT_VOICE_AGENT_PROMPT,
    Settings,
    get_settings,
    override_settings,
)
from groundcontrol.voice import list_voices
from groundcontrol.voice_agent import (
    AgentQuestion,
    AgentStatus,
    ConversationMemory,
    VoiceAgentError,
    router,
)
from groundcontrol.voice_agent._routes import MAX_TYPED_QUESTION_CHARS
from tests.unit.test_conversation_memory import FakeAgentTurnRepository, make_turn

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.unit


class FakeVoiceAgent:
    """Records calls made by the routes."""

    def __init__(self) -> None:
        """Start with nothing recorded."""
        self.questions: list[AgentQuestion] = []
        self.interrupts: list[str] = []
        self.previews: list[tuple[str, float, str | None]] = []
        self.preview_error: VoiceAgentError | None = None
        self.interrupt_result = True
        self.replay_result = False
        self.new_conversations = 0
        self.warm_ups = 0
        self.shutdowns = 0

    def ask(self, question: AgentQuestion) -> str:
        """Record the question."""
        self.questions.append(question)
        return "turn-1"

    def interrupt(self, reason: str) -> bool:
        """Record the interrupt."""
        self.interrupts.append(reason)
        return self.interrupt_result

    def replay_last(self) -> bool:
        """Return the scripted replay result."""
        return self.replay_result

    def preview_voice(self, voice: str, speed: float, text: str | None = None) -> None:
        """Record the preview or raise the scripted error."""
        if self.preview_error is not None:
            raise self.preview_error
        self.previews.append((voice, speed, text))

    def new_conversation(self) -> None:
        """Count the call."""
        self.new_conversations += 1

    def warm_up(self) -> None:
        """Count the call."""
        self.warm_ups += 1

    def status(self) -> AgentStatus:
        """Return a fixed status."""
        return AgentStatus(
            engine_state="ready",
            engine_error=None,
            thinking=False,
            speaking=True,
            conversation_id="conv",
            turns=2,
            max_turns=5,
            last_question="q?",
            last_answer="a.",
        )

    def shutdown(self) -> None:
        """Count the call."""
        self.shutdowns += 1


def _settings(*, llm_enabled: bool) -> Settings:
    base = Settings()
    return base.model_copy(update={"llm": base.llm.model_copy(update={"enabled": llm_enabled})})


@pytest.fixture(autouse=True)
def restore_settings() -> Iterator[None]:
    """Restore the settings singleton after each test."""
    original = get_settings()
    yield
    override_settings(original)


@pytest.fixture
def agent() -> FakeVoiceAgent:
    """Return a fake agent."""
    return FakeVoiceAgent()


@pytest.fixture
def repo() -> FakeAgentTurnRepository:
    """Return an empty fake repository."""
    return FakeAgentTurnRepository()


@pytest.fixture
def memory(repo: FakeAgentTurnRepository) -> ConversationMemory:
    """Return a memory over the fake repository."""
    return ConversationMemory(repo, lambda: get_settings().voice_agent)


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(router, prefix="/api")
    return app


@pytest.fixture
def client(agent: FakeVoiceAgent, memory: ConversationMemory) -> TestClient:
    """Return a client for an app with the agent and memory installed."""
    app = _app()
    app.state.voice_agent = agent
    app.state.agent_memory = memory
    return TestClient(app)


@pytest.fixture
def bare_client() -> TestClient:
    """Return a client for an app without the agent."""
    return TestClient(_app())


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/agent/status"),
        ("POST", "/api/agent/stop"),
        ("POST", "/api/agent/replay"),
        ("POST", "/api/agent/engine/start"),
        ("GET", "/api/agent/conversation"),
        ("DELETE", "/api/agent/conversation"),
    ],
)
def test_unavailable_returns_503(bare_client: TestClient, method: str, path: str) -> None:
    response = bare_client.request(method, path)

    assert response.status_code == 503
    assert response.json()["detail"] == "The Voice Agent is not available"


def test_ask_and_preview_unavailable_return_503(bare_client: TestClient) -> None:
    override_settings(_settings(llm_enabled=True))

    ask = bare_client.post("/api/agent/ask", json={"text": "hi"})
    preview = bare_client.post("/api/agent/voices/preview", json={"voice": "af_heart"})

    assert ask.status_code == 503
    assert preview.status_code == 503


def test_status(client: TestClient) -> None:
    response = client.get("/api/agent/status")

    assert response.status_code == 200
    assert response.json() == {
        "engine_state": "ready",
        "engine_error": None,
        "thinking": False,
        "speaking": True,
        "conversation_id": "conv",
        "turns": 2,
        "max_turns": 5,
        "last_question": "q?",
        "last_answer": "a.",
        "default_system_prompt": DEFAULT_VOICE_AGENT_PROMPT,
    }


def test_voices_lists_catalog(client: TestClient) -> None:
    response = client.get("/api/agent/voices")

    assert response.status_code == 200
    body = response.json()
    assert [v["id"] for v in body] == [v.id for v in list_voices()]
    assert set(body[0]) == {
        "id",
        "display_name",
        "language_code",
        "language_label",
        "gender",
        "grade",
        "beta",
    }


class TestPreview:
    def test_preview_accepted(self, client: TestClient, agent: FakeVoiceAgent) -> None:
        response = client.post(
            "/api/agent/voices/preview", json={"voice": "af_heart", "speed": 1.5, "text": "Hi"}
        )

        assert response.status_code == 202
        assert response.json() == {"ok": True}
        assert agent.previews == [("af_heart", 1.5, "Hi")]

    def test_preview_defaults(self, client: TestClient, agent: FakeVoiceAgent) -> None:
        response = client.post("/api/agent/voices/preview", json={"voice": "af_heart"})

        assert response.status_code == 202
        assert agent.previews == [("af_heart", 1.0, None)]

    def test_unknown_voice_is_422(self, client: TestClient, agent: FakeVoiceAgent) -> None:
        response = client.post("/api/agent/voices/preview", json={"voice": "zz_nobody"})

        assert response.status_code == 422
        assert "zz_nobody" in response.json()["detail"]
        assert agent.previews == []

    @pytest.mark.parametrize(
        "body",
        [
            {"voice": "af_heart", "speed": 0.1},
            {"voice": "af_heart", "speed": 3.0},
            {"voice": "af_heart", "text": "x" * 201},
            {},
        ],
    )
    def test_invalid_body_is_422(self, client: TestClient, body: dict[str, object]) -> None:
        assert client.post("/api/agent/voices/preview", json=body).status_code == 422

    def test_engine_not_ready_is_409(self, client: TestClient, agent: FakeVoiceAgent) -> None:
        agent.preview_error = VoiceAgentError("voice_not_ready", "Still loading.")

        response = client.post("/api/agent/voices/preview", json={"voice": "af_heart"})

        assert response.status_code == 409
        assert response.json()["detail"] == "Still loading."

    def test_missing_kokoro_model_is_412(self, client: TestClient, agent: FakeVoiceAgent) -> None:
        agent.preview_error = VoiceAgentError(
            "voice_unavailable", "The Kokoro-82M voice model is not installed."
        )

        response = client.post("/api/agent/voices/preview", json={"voice": "af_heart"})

        assert response.status_code == 412
        assert response.json()["detail"] == "The Kokoro-82M voice model is not installed."


class TestAsk:
    def test_llm_disabled_is_409(self, client: TestClient, agent: FakeVoiceAgent) -> None:
        override_settings(_settings(llm_enabled=False))

        response = client.post("/api/agent/ask", json={"text": "hello"})

        assert response.status_code == 409
        assert agent.questions == []

    def test_accepted_with_trimmed_typed_question(
        self, client: TestClient, agent: FakeVoiceAgent
    ) -> None:
        override_settings(_settings(llm_enabled=True))

        response = client.post("/api/agent/ask", json={"text": "  hello there  "})

        assert response.status_code == 202
        assert response.json() == {"turn_id": "turn-1"}
        assert len(agent.questions) == 1
        question = agent.questions[0]
        assert question.text == "hello there"
        assert question.source == "typed"
        assert question.context is None

    @pytest.mark.parametrize("text", ["", "x" * (MAX_TYPED_QUESTION_CHARS + 1)])
    def test_invalid_text_is_422(self, client: TestClient, text: str) -> None:
        override_settings(_settings(llm_enabled=True))

        assert client.post("/api/agent/ask", json={"text": text}).status_code == 422


class TestControls:
    @pytest.mark.parametrize("active", [True, False])
    def test_stop(self, client: TestClient, agent: FakeVoiceAgent, active: bool) -> None:
        agent.interrupt_result = active

        response = client.post("/api/agent/stop")

        assert response.status_code == 200
        assert response.json() == {"ok": active}
        assert agent.interrupts == ["api"]

    @pytest.mark.parametrize("replayed", [True, False])
    def test_replay(self, client: TestClient, agent: FakeVoiceAgent, replayed: bool) -> None:
        agent.replay_result = replayed

        response = client.post("/api/agent/replay")

        assert response.status_code == 200
        assert response.json() == {"ok": replayed}

    def test_engine_start(self, client: TestClient, agent: FakeVoiceAgent) -> None:
        response = client.post("/api/agent/engine/start")

        assert response.status_code == 202
        assert response.json() == {"ok": True}
        assert agent.warm_ups == 1


class TestConversation:
    def test_get_conversation(
        self, client: TestClient, memory: ConversationMemory, repo: FakeAgentTurnRepository
    ) -> None:
        conversation_id = memory.conversation_id
        memory.record(make_turn(conversation_id, question="first?"))
        repo.add(make_turn("other", question="not mine"))
        memory.record(make_turn(conversation_id, question="second?"))

        response = client.get("/api/agent/conversation")

        assert response.status_code == 200
        body = response.json()
        assert body["conversation_id"] == conversation_id
        assert body["max_turns"] == get_settings().voice_agent.memory_turns
        assert [t["question"] for t in body["turns"]] == ["first?", "second?"]
        assert set(body["turns"][0]) == {
            "id",
            "created_at",
            "question",
            "answer",
            "interrupted",
            "context_summary",
        }

    def test_get_empty_conversation(self, client: TestClient) -> None:
        body = client.get("/api/agent/conversation").json()

        assert body["turns"] == []

    def test_get_conversation_without_memory_is_503(self, agent: FakeVoiceAgent) -> None:
        app = _app()
        app.state.voice_agent = agent

        assert TestClient(app).get("/api/agent/conversation").status_code == 503

    def test_delete_conversation(self, client: TestClient, agent: FakeVoiceAgent) -> None:
        response = client.delete("/api/agent/conversation")

        assert response.status_code == 204
        assert response.content == b""
        assert agent.new_conversations == 1
