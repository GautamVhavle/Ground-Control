"""Serialise transcription requests and publish their lifecycle events."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from typing import TYPE_CHECKING, Any, Final

from loguru import logger

if TYPE_CHECKING:
    from collections.abc import Callable

    from groundcontrol.audio._types import AudioBuffer
    from groundcontrol.context import CapturedContext
    from groundcontrol.pipeline._types import PipelineResult, TranscriptionPipeline

type AgentDispatch = Callable[[PipelineResult, CapturedContext | None], None]

_RESULT_DELIVERY_TIMEOUT_S: Final[float] = 1.0
_VOICE_AGENT: Final = "voice_agent"


class PipelineSession:
    """Run at most one pipeline at a time with injected collaborators.

    Results handled by the Voice Agent are not persisted here; they go to *agent_dispatch*,
    which answers the question and persists the question together with the answer.
    """

    def __init__(
        self,
        pipeline_factory: Callable[[], TranscriptionPipeline],
        publish: Callable[[str, dict[str, Any]], Future[None] | None],
        persist: Callable[[PipelineResult], None],
        speech_ready: Callable[[], str | None],
        result_delivery_timeout_s: float = _RESULT_DELIVERY_TIMEOUT_S,
        agent_dispatch: AgentDispatch | None = None,
    ) -> None:
        """Create a single-worker pipeline queue without starting a run."""
        self._pipeline_factory = pipeline_factory
        self._publish = publish
        self._persist = persist
        self._speech_ready = speech_ready
        self._result_delivery_timeout_s = result_delivery_timeout_s
        self._agent_dispatch = agent_dispatch
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pipeline-session")

    def submit(
        self,
        audio_buf: AudioBuffer,
        *,
        language: str | None,
        auto_paste: bool,
        context: CapturedContext | None = None,
        segment_callback: Callable[[str], None] | None = None,
    ) -> Future[None]:
        """Queue a recording; return a future that completes after publication and persistence."""
        return self._executor.submit(
            self._run, audio_buf, language, auto_paste, context, segment_callback
        )

    def streaming_callback(self, *, auto_paste: bool, paste_delay_ms: int) -> Callable[[str], None]:
        """Publish streaming progress and optionally paste each non-empty segment."""
        accumulated: list[str] = []

        def on_segment(segment_text: str) -> None:
            if not segment_text:
                return
            accumulated.append(segment_text)
            self._publish(
                "transcription_progress",
                {"segment": segment_text, "accumulated": " ".join(accumulated)},
            )
            if auto_paste:
                try:
                    from groundcontrol.system.clipboard import (
                        copy_text,
                        paste_text,
                        with_trailing_paste_space,
                    )

                    copy_text(with_trailing_paste_space(segment_text))
                    paste_text(delay_seconds=paste_delay_ms / 1000)
                except Exception as exc:
                    logger.warning("Streaming paste failed", segment=segment_text, error=str(exc))

        return on_segment

    def _run(
        self,
        audio_buf: AudioBuffer,
        language: str | None,
        auto_paste: bool,
        context: CapturedContext | None,
        segment_callback: Callable[[str], None] | None,
    ) -> None:
        try:
            self._publish(
                "pipeline_started",
                {"context_summary": context.summary() if context is not None else None},
            )
            reason = self._speech_ready()
            if reason is not None:
                logger.warning("Speech model unavailable - skipping recording", reason=reason)
                self._publish("pipeline_skipped", {"reason": reason})
                return

            def publish_stage(stage: str) -> None:
                self._publish("pipeline_stage", {"stage": stage})

            result = self._pipeline_factory().run(
                audio_buf,
                language=language,
                auto_paste=auto_paste,
                suppress_paste=segment_callback is not None and auto_paste,
                context=context,
                segment_callback=segment_callback,
                stage_callback=publish_stage,
            )
            if result is None:
                self._publish("pipeline_skipped", {"reason": "no_speech"})
                return
            is_agent_turn = result.handled_by == _VOICE_AGENT
            if is_agent_turn and self._agent_dispatch is None:
                logger.warning("Voice Agent unavailable - discarding question")
                self._publish("pipeline_skipped", {"reason": "agent_unavailable"})
                return
            try:
                delivery = self._publish(
                    "transcription_result",
                    {
                        "text": result.text,
                        "raw_text": result.raw_text,
                        "corrected_text": result.corrected_text,
                        "language": result.language,
                        "audio_duration_seconds": result.audio_duration_seconds,
                        "speech_ratio": result.speech_ratio,
                        "model_id": result.model_id or None,
                        "model_name": result.model_name or result.model_id or None,
                        "engine": result.engine or None,
                        "stt_latency_seconds": result.latency.transcription_seconds,
                        "total_latency_seconds": result.latency.total_seconds,
                        "copied_to_clipboard": result.copied_to_clipboard,
                        "pasted": result.pasted,
                        "paste_deferred": result.paste_deferred,
                        "context_summary": result.context_summary,
                        "mode_id": _VOICE_AGENT if is_agent_turn else None,
                    },
                )
                if delivery is not None:
                    delivery.result(timeout=self._result_delivery_timeout_s)
            except Exception:
                logger.exception("Failed to deliver transcription result before persistence")
            if is_agent_turn and self._agent_dispatch is not None:
                self._agent_dispatch(result, context)
                return
            try:
                self._persist(result)
            except Exception:
                logger.exception("Failed to persist transcript to database")
        except Exception as exc:
            logger.exception("Pipeline run failed", error=str(exc))
            self._publish("error", {"error": str(exc)})

    def shutdown(self) -> None:
        """Reject new requests and discard work not yet started on shutdown."""
        self._executor.shutdown(wait=False, cancel_futures=True)
