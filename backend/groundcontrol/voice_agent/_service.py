"""Default Voice Agent: streams the LLM answer into the voice engine, sentence by sentence."""

from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Final

from loguru import logger

from groundcontrol.database import AgentTurnCreate
from groundcontrol.llm import (
    LLMCancelledError,
    LLMError,
    LLMVisionUnsupportedError,
    WarmableLLMProvider,
    as_chat_provider,
)
from groundcontrol.voice import SentenceChunker, VoiceEngineError
from groundcontrol.voice_agent._prompt import build_agent_messages, max_tokens_for
from groundcontrol.voice_agent._types import (
    AgentQuestion,
    AgentStatus,
    AgentTurnMetrics,
    VoiceAgentError,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from groundcontrol.config.settings import Settings
    from groundcontrol.database import AgentTurn
    from groundcontrol.llm import ChatMessage, ImageAttachment, LLMProvider
    from groundcontrol.voice import VoiceEngine, VoiceEvent
    from groundcontrol.voice_agent._memory import ConversationMemory

DELTA_PUBLISH_INTERVAL_S: Final = 0.06
VOICE_READY_TIMEOUT_S: Final = 25.0
SPEECH_CHARS_PER_SECOND: Final = 12.0
SPEECH_GRACE_S: Final = 15.0
PREVIEW_TEXT: Final = "Hi, I'm your Ground Control voice agent. This is how I sound."
MAX_PREVIEW_CHARS: Final = 200
PREVIEW_PREFIX: Final = "preview-"

MSG_LLM_DISABLED: Final = (
    "The language model is turned off. Enable it on the LLMs page to use the voice agent."
)
MSG_LLM_FAILED: Final = (
    "Sorry, I couldn't reach the language model. Please check the LLM settings and try again."
)
MSG_VOICE_UNAVAILABLE: Final = (
    "The voice is not available right now, so the answer is shown as text."
)


@dataclass
class _Turn:
    id: str
    question: AgentQuestion
    received_at: float
    conversation_id: str
    cancel: threading.Event = field(default_factory=threading.Event)
    speech_done: threading.Event = field(default_factory=threading.Event)
    answer: str = ""
    seq: int = 0
    llm_first_token_at: float | None = None
    first_audio_at: float | None = None
    speaking: bool = False
    text_only: bool = False
    interrupted: bool = False
    pending: list[str] = field(default_factory=list)


class DefaultVoiceAgentService:
    """:class:`~groundcontrol.voice_agent.VoiceAgentService` implementation.

    Turns run one at a time on a dedicated thread; a new question interrupts the current one.
    The voice engine reports playback through events, which are forwarded to the UI.
    """

    def __init__(
        self,
        *,
        llm_provider: Callable[[], LLMProvider | None],
        voice_engine: VoiceEngine,
        memory: ConversationMemory,
        publish: Callable[[str, dict[str, Any]], None],
        persist_history: Callable[[AgentQuestion, AgentTurn | AgentTurnCreate], None],
        settings: Callable[[], Settings],
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        """Wire the agent and subscribe to voice engine events."""
        self._llm_provider = llm_provider
        self._voice = voice_engine
        self._memory = memory
        self._publish = publish
        self._persist_history = persist_history
        self._settings = settings
        self._clock = clock
        self._lock = threading.Lock()
        self._current: _Turn | None = None
        self._last: tuple[str, str] | None = None
        self._last_spoken_id: str | None = None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="voice-agent")
        self._unsubscribe = voice_engine.subscribe(self._on_voice_event)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def ask(self, question: AgentQuestion) -> str:
        """Interrupt any current answer and start answering *question* in the background."""
        self.interrupt("new_question")
        turn = _Turn(
            id=uuid.uuid4().hex,
            question=question,
            received_at=self._clock(),
            conversation_id=self._memory.conversation_id,
        )
        with self._lock:
            self._current = turn
        self._executor.submit(self._run_turn, turn)
        return turn.id

    def interrupt(self, reason: str) -> bool:
        """Cancel the LLM stream and stop speech of the current turn and any preview."""
        with self._lock:
            turn = self._current
        active = turn is not None and not turn.speech_done.is_set()
        if turn is not None:
            turn.cancel.set()
            turn.interrupted = turn.interrupted or active
        self._voice.stop(None)
        if active:
            logger.info("Voice agent interrupted", reason=reason)
        return active

    def replay_last(self) -> bool:
        """Replay the cached audio of the last spoken answer."""
        with self._lock:
            utterance_id = self._last_spoken_id
        if utterance_id is None:
            return False
        self.interrupt("replay")
        try:
            self._voice.replay(utterance_id)
        except VoiceEngineError:
            return False
        return True

    def preview_voice(self, voice: str, speed: float, text: str | None = None) -> None:
        """Speak a sample sentence; raises :class:`VoiceAgentError` when the voice is not ready."""
        self.interrupt("preview")
        self._voice.ensure_started()
        if self._voice.state == "unavailable":
            raise VoiceAgentError(
                "voice_unavailable",
                "The Kokoro-82M voice model is not installed. Download it in Models first.",
            )
        if self._voice.state == "error":
            raise VoiceAgentError(
                "voice_engine_error",
                "The voice engine could not load. Open Models and verify the Kokoro-82M model.",
            )
        if self._voice.state != "ready":
            raise VoiceAgentError(
                "voice_not_ready", "The voice is still loading. Try again shortly."
            )
        sample = (text or PREVIEW_TEXT).strip()[:MAX_PREVIEW_CHARS] or PREVIEW_TEXT
        utterance_id = f"{PREVIEW_PREFIX}{uuid.uuid4().hex}"
        chunker = SentenceChunker()
        chunks = [*chunker.feed(sample), *chunker.flush()]
        try:
            for seq, chunk in enumerate(chunks):
                self._voice.speak(utterance_id, seq, chunk, voice=voice, speed=speed, final=False)
            self._voice.speak(utterance_id, len(chunks), "", voice=voice, speed=speed, final=True)
        except VoiceEngineError as exc:
            raise VoiceAgentError("voice_not_ready", "The voice is not available.") from exc

    def new_conversation(self) -> None:
        """Interrupt and start a new conversation."""
        self.interrupt("new_conversation")
        self._memory.reset()
        self._publish(
            "agent_notice",
            {"code": "conversation_reset", "memory": self._memory_payload()},
        )

    def warm_up(self) -> None:
        """Load the voice engine and open the LLM connection in the background."""
        self._voice.ensure_started()
        threading.Thread(target=self._warm_llm, name="voice-agent-warm", daemon=True).start()

    def _warm_llm(self) -> None:
        try:
            provider = self._llm_provider()
            if isinstance(provider, WarmableLLMProvider):
                provider.warm_up()
        except Exception:
            logger.exception("LLM connection warm-up failed")

    def status(self) -> AgentStatus:
        """Return a snapshot for the UI."""
        with self._lock:
            turn = self._current
            last = self._last
        active = turn is not None and not turn.speech_done.is_set()
        return AgentStatus(
            engine_state=self._voice.state,
            engine_error=self._voice.last_error,
            thinking=active and turn is not None and not turn.speaking,
            speaking=active and turn is not None and turn.speaking,
            conversation_id=self._memory.conversation_id,
            turns=self._memory.remembered_turns(),
            max_turns=self._settings().voice_agent.memory_turns,
            last_question=last[0] if last else None,
            last_answer=last[1] if last else None,
        )

    def shutdown(self) -> None:
        """Interrupt, stop the turn thread and unsubscribe from the engine."""
        self.interrupt("shutdown")
        self._executor.shutdown(wait=False, cancel_futures=True)
        self._unsubscribe()

    # ------------------------------------------------------------------
    # Turn execution
    # ------------------------------------------------------------------

    def _run_turn(self, turn: _Turn) -> None:
        cfg = self._settings()
        agent_cfg = cfg.voice_agent
        context = turn.question.context
        self._publish(
            "agent_turn_started",
            {
                "turn_id": turn.id,
                "question": turn.question.text,
                "context_summary": context.summary() if context is not None else None,
                "memory": self._memory_payload(),
            },
        )
        self._voice.ensure_started()
        error_code: str | None = None
        try:
            provider = self._llm_provider()
            if provider is None or not cfg.llm.enabled:
                error_code = "llm_disabled"
                self._fail(turn, "llm_disabled", MSG_LLM_DISABLED)
            else:
                self._answer(turn, provider)
        except LLMCancelledError:
            turn.interrupted = True
        except LLMError as exc:
            error_code = "llm_failed"
            logger.warning("Voice agent LLM request failed", error_type=type(exc).__name__)
            self._fail(turn, "llm_failed", MSG_LLM_FAILED)
        except Exception:
            error_code = "internal"
            logger.exception("Voice agent turn failed")
            self._fail(turn, "internal", MSG_LLM_FAILED)
        finally:
            self._finish(turn, agent_cfg.voice, error_code)

    def _answer(self, turn: _Turn, provider: LLMProvider) -> None:
        cfg = self._settings()
        agent_cfg = cfg.voice_agent
        chat = as_chat_provider(provider)
        context = turn.question.context
        fresh_context = None
        images: tuple[ImageAttachment, ...] = ()
        if (
            context is not None
            and agent_cfg.include_clipboard_context
            and self._memory.is_fresh(context.sequence)
        ):
            fresh_context = context
            images = context.images
            self._memory.mark_consumed(context.sequence)
            self._memory.remember_images(context.images)
        if not images:
            images = self._memory.remembered_images()

        history = self._memory.history()
        vision = chat.supports_vision()
        chunker = SentenceChunker()
        publisher = _DeltaPublisher(self._publish, turn.id, self._clock)

        def stream(messages: list[ChatMessage]) -> None:
            for delta in chat.stream_chat(
                messages,
                temperature=cfg.llm.temperature,
                max_tokens=max_tokens_for(agent_cfg.answer_length),
                cancel=turn.cancel,
                reasoning_effort="none",
            ):
                if turn.llm_first_token_at is None:
                    turn.llm_first_token_at = self._clock()
                turn.answer += delta
                publisher.push(turn.answer)
                for chunk in chunker.feed(delta):
                    self._speak(turn, chunk)

        messages = build_agent_messages(
            agent_cfg, history, turn.question.text, fresh_context, images=images, vision=vision
        )
        try:
            stream(messages)
        except LLMVisionUnsupportedError:
            if turn.answer:
                raise
            logger.warning("LLM rejected the image; answering without it")
            stream(
                build_agent_messages(
                    agent_cfg,
                    history,
                    turn.question.text,
                    fresh_context,
                    images=images,
                    vision=False,
                )
            )
        publisher.flush(turn.answer)
        for chunk in chunker.flush():
            self._speak(turn, chunk)
        self._end_speech(turn)

    def _fail(self, turn: _Turn, code: str, message: str) -> None:
        """Tell the user (on screen and, when possible, out loud) that the turn failed."""
        self._publish("agent_error", {"turn_id": turn.id, "code": code, "message": message})
        if turn.cancel.is_set():
            return
        turn.answer = ""
        self._speak(turn, message)
        self._end_speech(turn)

    # ------------------------------------------------------------------
    # Speech
    # ------------------------------------------------------------------

    def _speak(self, turn: _Turn, chunk: str) -> None:
        """Send *chunk* to the voice engine, holding chunks while the engine is still loading."""
        if turn.cancel.is_set() or turn.text_only:
            return
        turn.pending.append(chunk)
        if self._voice.state == "loading":
            return
        self._flush_pending(turn)

    def _flush_pending(self, turn: _Turn) -> None:
        if self._voice.state != "ready":
            self._go_text_only(turn)
            return
        voice_cfg = self._settings().voice_agent
        try:
            for chunk in turn.pending:
                self._voice.speak(
                    turn.id,
                    turn.seq,
                    chunk,
                    voice=voice_cfg.voice,
                    speed=voice_cfg.speed,
                    final=False,
                )
                turn.seq += 1
        except VoiceEngineError:
            self._go_text_only(turn)
            return
        turn.pending.clear()

    def _go_text_only(self, turn: _Turn) -> None:
        if turn.text_only:
            return
        turn.text_only = True
        turn.pending.clear()
        logger.warning("Voice unavailable - answering as text only", state=self._voice.state)
        self._publish(
            "agent_notice",
            {"turn_id": turn.id, "code": "voice_unavailable", "message": MSG_VOICE_UNAVAILABLE},
        )

    def _end_speech(self, turn: _Turn) -> None:
        """Send the final marker and wait until playback finishes (or is interrupted)."""
        if turn.cancel.is_set():
            return
        if turn.pending and self._voice.state == "loading":
            self._voice.wait_until_ready(VOICE_READY_TIMEOUT_S)
        if turn.pending:
            self._flush_pending(turn)
        if turn.text_only or turn.seq == 0:
            turn.speech_done.set()
            return
        voice_cfg = self._settings().voice_agent
        try:
            self._voice.speak(
                turn.id, turn.seq, "", voice=voice_cfg.voice, speed=voice_cfg.speed, final=True
            )
        except VoiceEngineError:
            self._go_text_only(turn)
            turn.speech_done.set()
            return
        budget = len(turn.answer) / SPEECH_CHARS_PER_SECOND / voice_cfg.speed + SPEECH_GRACE_S
        deadline = time.monotonic() + budget
        while not turn.speech_done.wait(0.1):
            if turn.cancel.is_set() or time.monotonic() > deadline:
                if not turn.cancel.is_set():
                    logger.warning("Voice agent speech did not finish in time")
                break

    def _on_voice_event(self, event: VoiceEvent) -> None:
        if event.kind == "state":
            self._publish("voice_engine_status", {"state": event.state, "error": event.message})
            return
        utterance_id = event.utterance_id
        if utterance_id is None:
            return
        with self._lock:
            turn = self._current if self._current and self._current.id == utterance_id else None
        if event.kind == "utterance_started":
            if turn is not None:
                turn.speaking = True
                if turn.first_audio_at is None:
                    turn.first_audio_at = self._clock()
            self._publish("agent_speech_started", {"turn_id": utterance_id})
        elif event.kind == "level":
            self._publish("agent_speech_level", {"turn_id": utterance_id, "level": event.level})
        elif event.kind == "utterance_finished":
            if turn is not None:
                turn.speaking = False
                turn.interrupted = turn.interrupted or event.interrupted
                turn.speech_done.set()
            if not event.interrupted and not utterance_id.startswith(PREVIEW_PREFIX):
                with self._lock:
                    self._last_spoken_id = utterance_id
            self._publish(
                "agent_speech_finished",
                {"turn_id": utterance_id, "interrupted": event.interrupted},
            )

    # ------------------------------------------------------------------
    # Completion
    # ------------------------------------------------------------------

    def _finish(self, turn: _Turn, voice: str, error_code: str | None) -> None:
        turn.speech_done.set()
        now = self._clock()
        metrics = AgentTurnMetrics(
            stt_ms=turn.question.stt_ms,
            llm_ttft_ms=_ms_between(turn.received_at, turn.llm_first_token_at),
            first_audio_ms=_ms_between(turn.received_at, turn.first_audio_at),
            total_ms=round((now - turn.received_at) * 1000, 1),
            chunks=turn.seq,
        )
        answer = turn.answer.strip()
        # A turn cut short by "New conversation" belongs to the old conversation; don't carry
        # it into the new one.
        reset_mid_turn = turn.conversation_id != self._memory.conversation_id
        if answer and not reset_mid_turn:
            record = AgentTurnCreate(
                conversation_id=turn.conversation_id,
                created_at=datetime.now(UTC).isoformat(),
                question=turn.question.text,
                answer=answer,
                interrupted=turn.interrupted,
                context_summary=(
                    turn.question.context.summary() if turn.question.context is not None else None
                ),
                llm_model=self._llm_model_name(),
                voice=voice,
                stt_ms=metrics.stt_ms,
                llm_ttft_ms=metrics.llm_ttft_ms,
                first_audio_ms=metrics.first_audio_ms,
                total_ms=metrics.total_ms,
            )
            stored = self._memory.record(record)
            try:
                self._persist_history(turn.question, stored or record)
            except Exception:
                logger.exception("Failed to save the agent turn to history")
            with self._lock:
                self._last = (turn.question.text, answer)
        logger.info(
            f"Agent turn complete | stt={_fmt(metrics.stt_ms)} ttft={_fmt(metrics.llm_ttft_ms)} "
            f"first_audio={_fmt(metrics.first_audio_ms)} total={_fmt(metrics.total_ms)} "
            f"chunks={metrics.chunks} interrupted={turn.interrupted}",
            answer_chars=len(answer),
            error=error_code,
        )
        self._publish(
            "agent_turn_completed",
            {
                "turn_id": turn.id,
                "answer": answer,
                "interrupted": turn.interrupted,
                "error": error_code,
                "text_only": turn.text_only,
                "metrics": metrics.__dict__,
                "memory": self._memory_payload(),
            },
        )

    def _llm_model_name(self) -> str | None:
        provider = self._llm_provider()
        if provider is None:
            return None
        try:
            meta = provider.metadata()
        except Exception:
            logger.exception("LLM metadata unavailable")
            return None
        return meta.model_name or meta.model_id

    def _memory_payload(self) -> dict[str, int]:
        return {
            "turns": self._memory.remembered_turns(),
            "max": self._settings().voice_agent.memory_turns,
        }


class _DeltaPublisher:
    """Publishes the growing answer at most every :data:`DELTA_PUBLISH_INTERVAL_S`."""

    def __init__(
        self,
        publish: Callable[[str, dict[str, Any]], None],
        turn_id: str,
        clock: Callable[[], float],
    ) -> None:
        self._publish = publish
        self._turn_id = turn_id
        self._clock = clock
        self._last_at = 0.0
        self._sent_len = 0

    def push(self, text: str) -> None:
        now = self._clock()
        if now - self._last_at >= DELTA_PUBLISH_INTERVAL_S:
            self.flush(text)
            self._last_at = now

    def flush(self, text: str) -> None:
        if len(text) == self._sent_len:
            return
        self._sent_len = len(text)
        self._publish("agent_response_delta", {"turn_id": self._turn_id, "text": text})


def _ms_between(start: float, end: float | None) -> float | None:
    return None if end is None else round((end - start) * 1000, 1)


def _fmt(value: float | None) -> str:
    return "-" if value is None else f"{round(value)}ms"
