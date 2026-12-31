"""Unit tests for DefaultVoiceAgentService (MockVoiceEngine + fake chat LLM + real memory)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

import pytest
from loguru import logger

from groundcontrol.config.settings import Settings
from groundcontrol.context import CapturedContext
from groundcontrol.llm import (
    ChatMessage,
    ImageAttachment,
    LLMCancelledError,
    LLMError,
    LLMProviderMetadata,
    LLMVisionUnsupportedError,
)
from groundcontrol.voice import SentenceChunker, VoiceEngineError, VoiceEvent
from groundcontrol.voice._mock import MockVoiceEngine
from groundcontrol.voice_agent import (
    AgentQuestion,
    ConversationMemory,
    DefaultVoiceAgentService,
    VoiceAgentError,
)
from groundcontrol.voice_agent import _service as service_module
from groundcontrol.voice_agent._prompt import LENGTH_REMINDERS, NO_VISION_NOTE
from groundcontrol.voice_agent._service import (
    MAX_PREVIEW_CHARS,
    MSG_LLM_DISABLED,
    MSG_LLM_FAILED,
    MSG_VOICE_UNAVAILABLE,
    PREVIEW_PREFIX,
    PREVIEW_TEXT,
)
from tests.unit.test_conversation_memory import FakeAgentTurnRepository

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

    from loguru import Message

    from groundcontrol.database import AgentTurn, AgentTurnCreate
    from groundcontrol.llm import LLMProvider
    from groundcontrol.voice import VoiceEngineState

pytestmark = pytest.mark.unit

WAIT_S = 5.0
IMAGE = ImageAttachment(mime="image/png", data=b"png", width=4, height=4, source="screenshot")
CONTEXT_MARKER = "Context the user shared"
REMINDER = LENGTH_REMINDERS["balanced"]


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


class Recorder:
    """Thread-safe recorder for published WebSocket events."""

    def __init__(self) -> None:
        """Start empty."""
        self.events: list[tuple[str, dict[str, Any]]] = []
        self._cond = threading.Condition()

    def __call__(self, event: str, payload: dict[str, Any]) -> None:
        """Record one published event."""
        with self._cond:
            self.events.append((event, payload))
            self._cond.notify_all()

    def names(self) -> list[str]:
        """Return event names in publish order."""
        with self._cond:
            return [name for name, _ in self.events]

    def of(self, name: str) -> list[dict[str, Any]]:
        """Return payloads of every *name* event."""
        with self._cond:
            return [payload for event, payload in self.events if event == name]

    def wait_for(self, name: str, count: int = 1, timeout: float = WAIT_S) -> dict[str, Any]:
        """Block until *count* *name* events were published; return the last of them."""
        with self._cond:
            ok = self._cond.wait_for(lambda: len(self.of(name)) >= count, timeout)
        assert ok, f"timed out waiting for {count}x {name}; got {self.names()}"
        return self.of(name)[count - 1]


@dataclass(frozen=True)
class Script:
    """Behaviour of one ``stream_chat`` call."""

    deltas: tuple[str, ...] = ()
    error: Exception | None = None
    block: bool = False
    after_block: Exception | Literal["cancelled", "finish"] = "cancelled"
    reject_images: bool = False


class FakeChatProvider:
    """LLM provider with streaming chat driven by :class:`Script` objects."""

    def __init__(
        self,
        *scripts: Script,
        vision: bool = True,
        model_name: str | None = "fake-model",
        metadata_error: bool = False,
        warm_up_error: bool = False,
    ) -> None:
        """Use *scripts* for successive calls (the last one repeats)."""
        self.warm_up_error = warm_up_error
        self.warm_up_calls = 0
        self.warmed = threading.Event()
        self.scripts = list(scripts) or [Script(deltas=("Hello.",))]
        self.vision = vision
        self.model_name = model_name
        self.metadata_error = metadata_error
        self.calls: list[list[ChatMessage]] = []
        self.kwargs: list[dict[str, float | int | str | None]] = []
        self.blocking = threading.Event()
        self.release = threading.Event()
        self.release.set()

    def initialize(self) -> None:
        """Nothing to load."""

    def generate(self, prompt: str, *, temperature: float = 0.3, max_tokens: int = 1024) -> str:
        """Unused by the agent."""
        return prompt

    def shutdown(self) -> None:
        """Nothing to release."""

    def validate(self) -> bool:
        """Always usable."""
        return True

    def metadata(self) -> LLMProviderMetadata:
        """Return fixed metadata (or fail when configured)."""
        if self.metadata_error:
            raise RuntimeError("metadata failed")
        return LLMProviderMetadata(
            provider_id="fake",
            display_name="Fake",
            is_local=True,
            model_id="fake-id",
            model_name=self.model_name,
            is_available=True,
        )

    def warm_up(self) -> None:
        """Record the warm-up (and fail when configured)."""
        self.warm_up_calls += 1
        self.warmed.set()
        if self.warm_up_error:
            raise RuntimeError("warm-up failed")

    def supports_vision(self) -> bool:
        """Return the configured vision support."""
        return self.vision

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        cancel: threading.Event | None = None,
        reasoning_effort: str | None = None,
    ) -> Iterator[str]:
        """Record the call and stream the next script."""
        self.calls.append(list(messages))
        self.kwargs.append(
            {
                "temperature": temperature,
                "max_tokens": max_tokens,
                "reasoning_effort": reasoning_effort,
            }
        )
        script = self.scripts[min(len(self.calls), len(self.scripts)) - 1]
        return self._run(script, messages, cancel)

    def _run(
        self,
        script: Script,
        messages: Sequence[ChatMessage],
        cancel: threading.Event | None,
    ) -> Iterator[str]:
        if script.reject_images and any(m.images for m in messages):
            raise LLMVisionUnsupportedError("no images")
        for delta in script.deltas:
            if cancel is not None and cancel.is_set():
                raise LLMCancelledError("cancelled")
            yield delta
        if script.error is not None:
            raise script.error
        if script.block:
            assert cancel is not None
            self.blocking.set()
            cancel.wait(WAIT_S)
            self.release.wait(WAIT_S)
            if script.after_block == "cancelled":
                raise LLMCancelledError("cancelled")
            if isinstance(script.after_block, Exception):
                raise script.after_block


class ColdProvider:
    """Minimal LLM provider without a ``warm_up`` capability."""

    def initialize(self) -> None:
        """Nothing to load."""

    def generate(self, prompt: str, *, temperature: float = 0.3, max_tokens: int = 1024) -> str:
        """Echo the prompt."""
        return prompt

    def shutdown(self) -> None:
        """Nothing to release."""

    def validate(self) -> bool:
        """Always usable."""
        return True

    def metadata(self) -> LLMProviderMetadata:
        """Return fixed metadata."""
        return LLMProviderMetadata(provider_id="cold", display_name="Cold", is_local=True)


class FlakyVoiceEngine(MockVoiceEngine):
    """Mock engine that can fail chunk or final-marker speech."""

    def __init__(
        self,
        state: VoiceEngineState = "ready",
        *,
        auto_finish: bool = True,
        fail_chunks: bool = False,
        fail_final: bool = False,
    ) -> None:
        """Configure which speak calls raise."""
        super().__init__(state, auto_finish=auto_finish)
        self.fail_chunks = fail_chunks
        self.fail_final = fail_final

    def speak(
        self,
        utterance_id: str,
        seq: int,
        text: str,
        *,
        voice: str,
        speed: float,
        final: bool,
    ) -> None:
        """Raise when configured, otherwise record."""
        if (final and self.fail_final) or (not final and self.fail_chunks):
            raise VoiceEngineError("speak failed")
        super().speak(utterance_id, seq, text, voice=voice, speed=speed, final=final)


class LoadingVoiceEngine(MockVoiceEngine):
    """Mock engine that is loading until the agent waits for it, then becomes ready."""

    def __init__(self) -> None:
        """Start in ``loading``."""
        super().__init__("loading")
        self.wait_calls = 0
        self.spoken_before_ready = 0

    def wait_until_ready(self, timeout: float) -> bool:
        """Flip to ready from another thread and report readiness."""
        self.wait_calls += 1
        self.spoken_before_ready = len(self.spoken)
        flipper = threading.Thread(target=self.set_state, args=("ready",))
        flipper.start()
        flipper.join(timeout)
        return self.state == "ready"


class SettingsHolder:
    """Swappable Settings provider."""

    def __init__(self, value: Settings) -> None:
        """Hold *value*."""
        self.value = value

    def __call__(self) -> Settings:
        """Return the current settings."""
        return self.value


def make_settings(*, llm_enabled: bool = True, **agent: object) -> Settings:
    """Return Settings with the LLM toggled and Voice Agent overrides applied."""
    base = Settings()
    return base.model_copy(
        update={
            "llm": base.llm.model_copy(update={"enabled": llm_enabled, "temperature": 0.7}),
            "voice_agent": base.voice_agent.model_copy(update=agent),
        }
    )


@dataclass
class Harness:
    """Everything a service test needs."""

    service: DefaultVoiceAgentService
    voice: MockVoiceEngine
    llm: FakeChatProvider | None
    memory: ConversationMemory
    repo: FakeAgentTurnRepository
    events: Recorder
    settings: SettingsHolder
    persisted: list[tuple[AgentQuestion, AgentTurn | AgentTurnCreate]]
    provider_slot: list[LLMProvider | None]

    def ask(self, text: str = "What is up?", **kwargs: Any) -> str:
        """Ask a question."""
        return self.service.ask(AgentQuestion(text=text, **kwargs))

    def completed(self, count: int = 1) -> dict[str, Any]:
        """Wait for the *count*-th completed turn."""
        return self.events.wait_for("agent_turn_completed", count)

    def spoken_texts(self) -> list[str]:
        """Text of every non-final spoken chunk."""
        return [c.text for c in self.voice.spoken if not c.final]


@pytest.fixture
def make_harness() -> Iterator[Callable[..., Harness]]:
    """Return a factory for wired services; every service is shut down afterwards."""
    services: list[DefaultVoiceAgentService] = []

    def factory(
        *,
        voice: MockVoiceEngine | None = None,
        llm: FakeChatProvider | None = None,
        no_provider: bool = False,
        settings: Settings | None = None,
        persist_error: bool = False,
    ) -> Harness:
        engine = voice if voice is not None else MockVoiceEngine()
        provider = None if no_provider else (llm if llm is not None else FakeChatProvider())
        provider_slot: list[LLMProvider | None] = [provider]
        holder = SettingsHolder(settings if settings is not None else make_settings())
        repo = FakeAgentTurnRepository()
        memory = ConversationMemory(repo, lambda: holder().voice_agent)
        events = Recorder()
        persisted: list[tuple[AgentQuestion, AgentTurn | AgentTurnCreate]] = []

        def persist(question: AgentQuestion, turn: AgentTurn | AgentTurnCreate) -> None:
            if persist_error:
                raise OSError("disk full")
            persisted.append((question, turn))

        service = DefaultVoiceAgentService(
            llm_provider=lambda: provider_slot[0],
            voice_engine=engine,
            memory=memory,
            publish=events,
            persist_history=persist,
            settings=holder,
        )
        services.append(service)
        return Harness(
            service, engine, provider, memory, repo, events, holder, persisted, provider_slot
        )

    yield factory
    for service in services:
        service.shutdown()


@pytest.fixture
def log_lines() -> Iterator[list[str]]:
    """Capture the message and extras of every loguru record."""
    lines: list[str] = []

    def sink(message: Message) -> None:
        record = message.record
        lines.append(f"{record['message']} {record['extra']!r}")

    sink_id = logger.add(sink, level="DEBUG")
    yield lines
    logger.remove(sink_id)


def expected_chunks(deltas: Sequence[str]) -> list[str]:
    """Return what :class:`SentenceChunker` produces for *deltas*."""
    chunker = SentenceChunker()
    chunks: list[str] = []
    for delta in deltas:
        chunks.extend(chunker.feed(delta))
    chunks.extend(chunker.flush())
    return chunks


def wait_until(predicate: Callable[[], bool], timeout: float = WAIT_S) -> None:
    """Poll *predicate* until it holds."""
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "condition not met in time"
        time.sleep(0.005)


DELTAS = (
    "Hello there, this is the first sentence of the answer. ",
    "And here comes a second sentence that is a little bit longer than the first. ",
    "Finally a third one to wrap it up.",
)


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


class TestHappyPath:
    def test_event_order_chunks_metrics_and_persistence(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        h = make_harness(llm=FakeChatProvider(Script(deltas=DELTAS)))

        turn_id = h.ask("What is up?", stt_ms=12.0)
        done = h.completed()

        names = h.events.names()
        assert names[0] == "agent_turn_started"
        assert names[-1] == "agent_turn_completed"
        first_delta = names.index("agent_response_delta")
        assert first_delta < names.index("agent_speech_started")
        last_delta = len(names) - 1 - names[::-1].index("agent_response_delta")
        assert last_delta < names.index("agent_speech_finished") < len(names) - 1
        assert h.events.of("agent_response_delta")[-1]["text"] == "".join(DELTAS)

        expected = expected_chunks(DELTAS)
        assert h.spoken_texts() == expected
        final = h.voice.spoken[-1]
        assert final.final
        assert final.text == ""
        assert final.seq == len(expected)
        assert {c.utterance_id for c in h.voice.spoken} == {turn_id}
        assert [c.seq for c in h.voice.spoken] == list(range(len(expected) + 1))
        assert {(c.voice, c.speed) for c in h.voice.spoken} == {("af_heart", 1.0)}

        assert done["turn_id"] == turn_id
        assert done["answer"] == "".join(DELTAS).strip()
        assert done["interrupted"] is False
        assert done["error"] is None
        assert done["text_only"] is False
        assert done["memory"] == {"turns": 1, "max": 5}
        metrics = done["metrics"]
        assert metrics["stt_ms"] == 12.0
        assert metrics["chunks"] == len(expected)
        assert metrics["llm_ttft_ms"] is not None
        assert metrics["first_audio_ms"] is not None
        assert metrics["total_ms"] >= 0

        started = h.events.of("agent_turn_started")[0]
        assert started == {
            "turn_id": turn_id,
            "question": "What is up?",
            "context_summary": None,
            "memory": {"turns": 0, "max": 5},
        }
        assert h.events.of("agent_speech_finished") == [{"turn_id": turn_id, "interrupted": False}]

        assert len(h.repo.turns) == 1
        stored = h.repo.turns[0]
        assert stored.question == "What is up?"
        assert stored.answer == done["answer"]
        assert stored.llm_model == "fake-model"
        assert stored.voice == "af_heart"
        assert stored.stt_ms == 12.0
        assert stored.conversation_id == h.memory.conversation_id
        assert len(h.persisted) == 1
        assert h.persisted[0][0].text == "What is up?"
        assert h.persisted[0][1] == stored

    def test_llm_called_with_settings_temperature_and_length_budget(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        llm = FakeChatProvider()
        h = make_harness(llm=llm, settings=make_settings(answer_length="short"))

        h.ask()
        h.completed()

        assert llm.kwargs == [{"temperature": 0.7, "max_tokens": 160, "reasoning_effort": "none"}]
        assert h.voice.start_calls == 1

    def test_history_sent_on_second_turn(self, make_harness: Callable[..., Harness]) -> None:
        llm = FakeChatProvider(Script(deltas=("First answer.",)), Script(deltas=("Second.",)))
        h = make_harness(llm=llm)

        h.ask("first question")
        h.completed()
        h.ask("second question")
        h.completed(2)

        roles = [(m.role, m.content) for m in llm.calls[1][1:]]
        assert roles == [
            ("user", "first question"),
            ("assistant", "First answer."),
            ("user", f"second question\n\n{REMINDER}"),
        ]

    def test_metadata_failure_stores_no_model(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness(llm=FakeChatProvider(metadata_error=True))

        h.ask()
        h.completed()

        assert h.repo.turns[0].llm_model is None

    def test_model_id_used_without_model_name(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness(llm=FakeChatProvider(model_name=None))

        h.ask()
        h.completed()

        assert h.repo.turns[0].llm_model == "fake-id"


# ---------------------------------------------------------------------------
# Failures
# ---------------------------------------------------------------------------


class TestFailures:
    def test_llm_disabled_in_settings(self, make_harness: Callable[..., Harness]) -> None:
        llm = FakeChatProvider()
        h = make_harness(llm=llm, settings=make_settings(llm_enabled=False))

        turn_id = h.ask()
        done = h.completed()

        assert h.events.of("agent_error") == [
            {"turn_id": turn_id, "code": "llm_disabled", "message": MSG_LLM_DISABLED}
        ]
        assert h.spoken_texts() == [MSG_LLM_DISABLED]
        assert h.voice.spoken[-1].final
        assert done["error"] == "llm_disabled"
        assert done["answer"] == ""
        assert llm.calls == []
        assert h.repo.turns == []
        assert h.persisted == []

    def test_no_provider(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness(no_provider=True)

        h.ask()
        done = h.completed()

        assert h.events.of("agent_error")[0]["code"] == "llm_disabled"
        assert done["error"] == "llm_disabled"
        assert h.repo.turns == []

    def test_llm_error(self, make_harness: Callable[..., Harness]) -> None:
        llm = FakeChatProvider(Script(deltas=("Partial ",), error=LLMError("boom")))
        h = make_harness(llm=llm)

        turn_id = h.ask()
        done = h.completed()

        assert h.events.of("agent_error") == [
            {"turn_id": turn_id, "code": "llm_failed", "message": MSG_LLM_FAILED}
        ]
        assert MSG_LLM_FAILED in h.spoken_texts()
        assert done["error"] == "llm_failed"
        assert h.repo.turns == []
        assert h.persisted == []

    def test_unexpected_error_is_internal(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness(llm=FakeChatProvider(Script(error=RuntimeError("bug"))))

        h.ask()
        done = h.completed()

        assert h.events.of("agent_error")[0]["code"] == "internal"
        assert h.events.of("agent_error")[0]["message"] == MSG_LLM_FAILED
        assert done["error"] == "internal"

    def test_vision_rejection_retries_without_images(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        llm = FakeChatProvider(Script(deltas=("Fine.",), reject_images=True))
        h = make_harness(llm=llm)

        h.ask("What is this?", context=CapturedContext(images=(IMAGE,), sequence=1))
        done = h.completed()

        assert len(llm.calls) == 2
        assert llm.calls[0][-1].images == (IMAGE,)
        assert llm.calls[1][-1].images == ()
        assert NO_VISION_NOTE in llm.calls[1][-1].content
        assert done["answer"] == "Fine."
        assert done["error"] is None

    def test_vision_rejection_after_answer_started_fails(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        llm = FakeChatProvider(Script(deltas=("Some ",), error=LLMVisionUnsupportedError("no")))
        h = make_harness(llm=llm)

        h.ask(context=CapturedContext(images=(IMAGE,), sequence=1))
        done = h.completed()

        assert len(llm.calls) == 1
        assert done["error"] == "llm_failed"

    def test_persist_history_error_is_logged_and_turn_completes(
        self, make_harness: Callable[..., Harness], log_lines: list[str]
    ) -> None:
        h = make_harness(persist_error=True)

        h.ask()
        done = h.completed()

        assert done["error"] is None
        assert len(h.repo.turns) == 1
        assert any("Failed to save the agent turn to history" in line for line in log_lines)


# ---------------------------------------------------------------------------
# Voice engine states
# ---------------------------------------------------------------------------


class TestVoiceEngineStates:
    @pytest.mark.parametrize("state", ["error", "unavailable"])
    def test_engine_not_ready_answers_text_only(
        self, make_harness: Callable[..., Harness], state: VoiceEngineState
    ) -> None:
        h = make_harness(voice=MockVoiceEngine(state), llm=FakeChatProvider(Script(deltas=DELTAS)))

        turn_id = h.ask()
        done = h.completed()

        assert h.events.of("agent_notice") == [
            {"turn_id": turn_id, "code": "voice_unavailable", "message": MSG_VOICE_UNAVAILABLE}
        ]
        assert h.voice.spoken == []
        assert done["text_only"] is True
        assert done["answer"] == "".join(DELTAS).strip()
        assert done["metrics"]["chunks"] == 0
        assert len(h.repo.turns) == 1
        assert len(h.persisted) == 1

    def test_loading_engine_holds_chunks_until_ready(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        voice = LoadingVoiceEngine()
        h = make_harness(voice=voice, llm=FakeChatProvider(Script(deltas=DELTAS)))

        h.ask()
        done = h.completed()

        assert voice.wait_calls == 1
        assert voice.spoken_before_ready == 0
        assert h.spoken_texts() == expected_chunks(DELTAS)
        assert h.voice.spoken[-1].final
        assert h.events.of("agent_notice") == []
        assert {"state": "ready", "error": None} in h.events.of("voice_engine_status")
        assert done["text_only"] is False

    def test_chunk_speak_failure_goes_text_only(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness(voice=FlakyVoiceEngine(fail_chunks=True))

        h.ask()
        done = h.completed()

        assert done["text_only"] is True
        assert h.events.of("agent_notice")[0]["code"] == "voice_unavailable"

    def test_final_marker_failure_goes_text_only(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        h = make_harness(voice=FlakyVoiceEngine(fail_final=True))

        h.ask()
        done = h.completed()

        assert done["text_only"] is True
        assert len(h.events.of("agent_notice")) == 1

    def test_speech_wait_times_out(
        self, make_harness: Callable[..., Harness], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(service_module, "SPEECH_GRACE_S", 0.0)
        voice = MockVoiceEngine(auto_finish=False)
        h = make_harness(voice=voice, llm=FakeChatProvider(Script(deltas=("Hi.",))))

        h.ask()
        done = h.completed()

        assert done["interrupted"] is False
        assert h.events.of("agent_speech_finished") == []

    def test_interrupted_playback_marks_turn_interrupted(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        voice = MockVoiceEngine(auto_finish=False)
        h = make_harness(voice=voice)

        turn_id = h.ask()
        wait_until(lambda: any(c.final for c in voice.spoken))
        voice.emit(VoiceEvent(kind="utterance_finished", utterance_id=turn_id, interrupted=True))
        done = h.completed()

        assert done["interrupted"] is True
        assert h.repo.turns[0].interrupted is True
        assert h.service.replay_last() is False


# ---------------------------------------------------------------------------
# Barge-in
# ---------------------------------------------------------------------------


class TestInterrupt:
    def test_interrupt_mid_stream(self, make_harness: Callable[..., Harness]) -> None:
        llm = FakeChatProvider(Script(deltas=("Hello there. ",), block=True))
        h = make_harness(llm=llm)

        h.ask()
        assert llm.blocking.wait(WAIT_S)
        status = h.service.status()
        assert status.thinking or status.speaking

        assert h.service.interrupt("test") is True
        done = h.completed()

        assert done["interrupted"] is True
        assert done["error"] is None
        assert done["answer"] == "Hello there."
        assert None in h.voice.stopped
        assert h.repo.turns[0].interrupted is True
        assert h.repo.turns[0].answer == "Hello there."
        assert len(h.persisted) == 1
        assert h.service.interrupt("again") is False

    def test_interrupt_when_idle_returns_false(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness()

        assert h.service.interrupt("idle") is False
        assert h.voice.stopped == [None]

    def test_ask_while_active_interrupts_previous_turn(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        llm = FakeChatProvider(
            Script(deltas=("Part one. ",), block=True), Script(deltas=("Second answer.",))
        )
        h = make_harness(llm=llm)

        first = h.ask("one")
        assert llm.blocking.wait(WAIT_S)
        second = h.ask("two")
        h.completed(2)

        completed = h.events.of("agent_turn_completed")
        assert [c["turn_id"] for c in completed] == [first, second]
        assert completed[0]["interrupted"] is True
        assert completed[1]["interrupted"] is False
        assert completed[1]["answer"] == "Second answer."
        assert None in h.voice.stopped

    def test_new_conversation_mid_turn_does_not_record_old_turn(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        llm = FakeChatProvider(Script(deltas=("Old answer. ",), block=True))
        llm.release.clear()
        h = make_harness(llm=llm)

        h.ask("old question")
        assert llm.blocking.wait(WAIT_S)
        old_id = h.memory.conversation_id
        h.service.new_conversation()
        new_id = h.memory.conversation_id
        llm.release.set()
        done = h.completed()

        assert new_id != old_id
        assert done["interrupted"] is True
        assert done["memory"] == {"turns": 0, "max": 5}
        assert h.repo.turns == []
        assert h.persisted == []
        assert h.memory.history() == []
        assert h.memory.remembered_turns() == 0
        assert h.service.status().last_answer is None

    def test_turn_finished_before_reset_stays_in_old_conversation(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        llm = FakeChatProvider(Script(deltas=("Old answer. ",), block=True))
        h = make_harness(llm=llm)

        h.ask("old question")
        assert llm.blocking.wait(WAIT_S)
        old_id = h.memory.conversation_id
        h.service.interrupt("test")
        h.completed()
        h.service.new_conversation()

        assert [t.conversation_id for t in h.repo.turns] == [old_id]
        assert h.memory.conversation_id != old_id
        assert h.memory.history() == []
        assert h.memory.remembered_turns() == 0

    def test_turn_recorded_in_conversation_it_started_in(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        h = make_harness()

        h.ask()
        h.completed()

        assert h.repo.turns[0].conversation_id == h.memory.conversation_id

    def test_llm_error_after_interrupt_is_not_spoken(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        llm = FakeChatProvider(Script(block=True, after_block=LLMError("closed")))
        h = make_harness(llm=llm)

        turn_id = h.ask()
        assert llm.blocking.wait(WAIT_S)
        h.service.interrupt("test")
        done = h.completed()

        assert h.events.of("agent_error") == [
            {"turn_id": turn_id, "code": "llm_failed", "message": MSG_LLM_FAILED}
        ]
        assert h.voice.spoken == []
        assert done["error"] == "llm_failed"
        assert done["interrupted"] is True

    def test_stream_ending_after_interrupt_sends_no_final_marker(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        llm = FakeChatProvider(Script(deltas=("Short. ",), block=True, after_block="finish"))
        h = make_harness(llm=llm)

        h.ask()
        assert llm.blocking.wait(WAIT_S)
        h.service.interrupt("test")
        done = h.completed()

        assert done["interrupted"] is True
        assert done["answer"] == "Short."
        assert not any(c.final for c in h.voice.spoken)
        assert h.repo.turns[0].interrupted is True

    def test_provider_gone_at_finish_stores_no_model(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        llm = FakeChatProvider(Script(deltas=("Partial. ",), block=True))
        h = make_harness(llm=llm)

        h.ask()
        assert llm.blocking.wait(WAIT_S)
        h.provider_slot[0] = None
        h.service.interrupt("test")
        h.completed()

        assert h.repo.turns[0].llm_model is None


# ---------------------------------------------------------------------------
# Context freshness and image memory
# ---------------------------------------------------------------------------


class TestContext:
    def test_same_context_sent_once_and_image_remembered(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        llm = FakeChatProvider()
        h = make_harness(llm=llm, settings=make_settings(remember_last_image=True))
        context = CapturedContext(text="copied words", images=(IMAGE,), sequence=9)

        h.ask("first", context=context)
        h.completed()
        h.ask("follow up", context=context)
        h.completed(2)

        first, second = llm.calls[0][-1], llm.calls[1][-1]
        assert CONTEXT_MARKER in first.content
        assert "copied words" in first.content
        assert first.images == (IMAGE,)
        assert CONTEXT_MARKER not in second.content
        assert second.content == f"follow up\n\n{REMINDER}"
        assert second.images == (IMAGE,)
        assert h.events.of("agent_turn_started")[0]["context_summary"] == context.summary()
        assert h.repo.turns[0].context_summary == context.summary()

    def test_new_clipboard_sequence_is_fresh_again(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        llm = FakeChatProvider()
        h = make_harness(llm=llm)

        h.ask("a", context=CapturedContext(text="one", sequence=1))
        h.completed()
        h.ask("b", context=CapturedContext(text="two", sequence=2))
        h.completed(2)

        assert "two" in llm.calls[1][-1].content

    def test_image_not_reattached_with_default_settings(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        assert Settings().voice_agent.remember_last_image is False
        llm = FakeChatProvider()
        h = make_harness(llm=llm)
        context = CapturedContext(images=(IMAGE,), sequence=3)

        h.ask("first", context=context)
        h.completed()
        h.ask("follow up", context=context)
        h.completed(2)

        assert llm.calls[0][-1].images == (IMAGE,)
        assert llm.calls[1][-1].images == ()

    def test_image_not_remembered_when_disabled(self, make_harness: Callable[..., Harness]) -> None:
        llm = FakeChatProvider()
        h = make_harness(llm=llm, settings=make_settings(remember_last_image=False))
        context = CapturedContext(images=(IMAGE,), sequence=3)

        h.ask("first", context=context)
        h.completed()
        h.ask("follow up", context=context)
        h.completed(2)

        assert llm.calls[0][-1].images == (IMAGE,)
        assert llm.calls[1][-1].images == ()

    def test_clipboard_context_disabled(self, make_harness: Callable[..., Harness]) -> None:
        llm = FakeChatProvider()
        h = make_harness(llm=llm, settings=make_settings(include_clipboard_context=False))

        h.ask("plain", context=CapturedContext(text="secret", images=(IMAGE,), sequence=5))
        h.completed()

        assert llm.calls[0][-1].content == f"plain\n\n{REMINDER}"
        assert llm.calls[0][-1].images == ()
        assert h.memory.is_fresh(5)


# ---------------------------------------------------------------------------
# Replay, preview, conversation, status, events
# ---------------------------------------------------------------------------


class TestReplayAndPreview:
    def test_replay_last(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness()
        assert h.service.replay_last() is False

        turn_id = h.ask()
        h.completed()

        assert h.service.replay_last() is True
        assert h.voice.replayed == [turn_id]

    def test_replay_fails_when_engine_not_ready(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness()
        h.ask()
        h.completed()
        h.voice.set_state("error")

        assert h.service.replay_last() is False

    def test_preview_speaks_with_preview_id(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness()

        h.service.preview_voice("bf_emma", 1.3, "Hello world. How are you today?")

        spoken = h.voice.spoken
        assert spoken
        assert all(c.utterance_id.startswith(PREVIEW_PREFIX) for c in spoken)
        assert len({c.utterance_id for c in spoken}) == 1
        assert [c.text for c in spoken[:-1]] == expected_chunks(["Hello world. How are you today?"])
        assert spoken[-1].final
        assert spoken[-1].text == ""
        assert {(c.voice, c.speed) for c in spoken} == {("bf_emma", 1.3)}
        assert h.voice.start_calls == 1
        assert h.service.replay_last() is False

    def test_preview_default_and_truncated_text(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness()

        h.service.preview_voice("af_heart", 1.0)
        default_text = " ".join(c.text for c in h.voice.spoken if not c.final)
        h.voice.spoken.clear()
        h.service.preview_voice("af_heart", 1.0, "x" * 500)
        long_text = "".join(c.text for c in h.voice.spoken if not c.final)
        h.voice.spoken.clear()
        h.service.preview_voice("af_heart", 1.0, "   ")
        blank_text = " ".join(c.text for c in h.voice.spoken if not c.final)

        assert default_text == " ".join(expected_chunks([PREVIEW_TEXT]))
        assert len(long_text) <= MAX_PREVIEW_CHARS
        assert blank_text == default_text

    def test_preview_not_ready_raises(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness(voice=MockVoiceEngine("loading"))

        with pytest.raises(VoiceAgentError) as exc_info:
            h.service.preview_voice("af_heart", 1.0)

        assert exc_info.value.code == "voice_not_ready"
        assert h.voice.start_calls == 1
        assert h.voice.spoken == []

    def test_preview_missing_kokoro_is_not_reported_as_loading(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        h = make_harness(voice=MockVoiceEngine("unavailable"))

        with pytest.raises(VoiceAgentError) as exc_info:
            h.service.preview_voice("af_heart", 1.0)

        assert exc_info.value.code == "voice_unavailable"
        assert "not installed" in exc_info.value.message
        assert h.voice.spoken == []

    def test_preview_speak_failure_raises(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness(voice=FlakyVoiceEngine(fail_chunks=True))

        with pytest.raises(VoiceAgentError):
            h.service.preview_voice("af_heart", 1.0)


class TestConversationAndStatus:
    def test_new_conversation(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness()
        h.ask()
        h.completed()
        old_id = h.memory.conversation_id

        h.service.new_conversation()

        assert h.memory.conversation_id != old_id
        assert h.events.of("agent_notice")[-1] == {
            "code": "conversation_reset",
            "memory": {"turns": 0, "max": 5},
        }

    def test_status_idle_and_after_turn(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness(llm=FakeChatProvider(Script(deltas=("The answer.",))))
        h.voice.last_error = "worker crashed"

        idle = h.service.status()
        assert idle.engine_state == "ready"
        assert idle.engine_error == "worker crashed"
        assert idle.thinking is False
        assert idle.speaking is False
        assert idle.conversation_id == h.memory.conversation_id
        assert idle.turns == 0
        assert idle.max_turns == 5
        assert idle.last_question is None
        assert idle.last_answer is None

        h.ask("The question?")
        h.completed()
        after = h.service.status()

        assert after.turns == 1
        assert after.last_question == "The question?"
        assert after.last_answer == "The answer."
        assert after.thinking is False
        assert after.speaking is False

    def test_warm_up_starts_engine(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness(voice=MockVoiceEngine("stopped"))

        h.service.warm_up()

        assert h.voice.start_calls == 1
        assert h.events.of("voice_engine_status") == [{"state": "ready", "error": None}]

    def test_warm_up_warms_llm_provider_in_background(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        llm = FakeChatProvider()
        h = make_harness(voice=MockVoiceEngine("stopped"), llm=llm)

        h.service.warm_up()

        assert llm.warmed.wait(WAIT_S)
        assert llm.warm_up_calls == 1
        assert h.voice.start_calls == 1

    def test_warm_up_ignores_provider_without_warm_up(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        h = make_harness(voice=MockVoiceEngine("stopped"))
        h.provider_slot[0] = ColdProvider()

        h.service.warm_up()

        assert h.voice.start_calls == 1

    def test_warm_up_without_provider_still_starts_engine(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        h = make_harness(voice=MockVoiceEngine("stopped"), no_provider=True)

        h.service.warm_up()

        assert h.voice.start_calls == 1

    def test_warm_up_swallows_failing_provider_warm_up(
        self, make_harness: Callable[..., Harness], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        escaped: list[BaseException | None] = []
        monkeypatch.setattr(threading, "excepthook", lambda args: escaped.append(args.exc_value))
        llm = FakeChatProvider(warm_up_error=True)
        h = make_harness(voice=MockVoiceEngine("stopped"), llm=llm)

        h.service.warm_up()
        assert llm.warmed.wait(WAIT_S)
        wait_until(lambda: not any(t.name == "voice-agent-warm" for t in threading.enumerate()))

        assert escaped == []

    def test_agent_keeps_working_after_failing_provider_warm_up(
        self, make_harness: Callable[..., Harness], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(threading, "excepthook", lambda args: None)
        llm = FakeChatProvider(warm_up_error=True)
        h = make_harness(voice=MockVoiceEngine("stopped"), llm=llm)

        h.service.warm_up()
        assert llm.warmed.wait(WAIT_S)
        h.ask()

        assert h.completed()["interrupted"] is False


class TestVoiceEvents:
    def test_state_events_forwarded(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness()

        h.voice.emit(VoiceEvent(kind="state", state="error", message="crashed"))

        assert h.events.of("voice_engine_status") == [{"state": "error", "error": "crashed"}]

    def test_level_events_forwarded(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness()

        h.voice.emit(VoiceEvent(kind="level", utterance_id="u1", level=0.42))

        assert h.events.of("agent_speech_level") == [{"turn_id": "u1", "level": 0.42}]

    def test_events_without_utterance_are_ignored(
        self, make_harness: Callable[..., Harness]
    ) -> None:
        h = make_harness()

        h.voice.emit(VoiceEvent(kind="error", code="x"))
        h.voice.emit(VoiceEvent(kind="chunk_started", utterance_id="u1", seq=0))

        assert h.events.events == []

    def test_foreign_utterance_events_forwarded(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness()

        h.voice.emit(VoiceEvent(kind="utterance_started", utterance_id="other"))
        h.voice.emit(VoiceEvent(kind="utterance_finished", utterance_id="other"))

        assert h.events.names() == ["agent_speech_started", "agent_speech_finished"]
        assert h.service.replay_last() is True

    def test_shutdown_unsubscribes(self, make_harness: Callable[..., Harness]) -> None:
        h = make_harness()

        h.service.shutdown()
        h.voice.set_state("loading")

        assert h.events.of("voice_engine_status") == []
        assert None in h.voice.stopped


class TestPrivacy:
    def test_question_and_answer_never_logged(
        self, make_harness: Callable[..., Harness], log_lines: list[str]
    ) -> None:
        question = "ZEBRAQUESTION secret?"
        answer = "QUOKKAANSWER private."
        llm = FakeChatProvider(
            Script(deltas=(answer,), reject_images=True),
            Script(deltas=(answer,)),
            Script(error=LLMError("QUOKKAANSWER in error")),
        )
        h = make_harness(llm=llm)

        h.ask(question, context=CapturedContext(images=(IMAGE,), sequence=1))
        h.completed()
        h.ask(question)
        h.completed(2)

        assert log_lines
        assert any("Agent turn complete" in line for line in log_lines)
        for line in log_lines:
            assert "ZEBRAQUESTION" not in line
            assert "QUOKKAANSWER" not in line
