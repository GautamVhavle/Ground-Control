"""Transcription pipeline - orchestrates audio - VAD - STT - clipboard.

Exported symbols
----------------
TranscriptionPipeline
    Protocol that all pipeline implementations must satisfy.
PipelineResult
    Data class returned by :meth:`TranscriptionPipeline.run`.
PipelineStageLatency
    Per-stage latency breakdown within a pipeline run.
PipelineSession
    Serialises recording submissions and publishes pipeline events.
PipelineError
    Exception raised by pipeline operations.
get_pipeline
    Return (and lazily create) the process-wide pipeline singleton.
set_pipeline
    Replace the singleton - primarily used in tests.
"""

from __future__ import annotations

from groundcontrol.pipeline._session import PipelineSession
from groundcontrol.pipeline._types import (
    PipelineError,
    PipelineResult,
    PipelineStageLatency,
    TranscriptionPipeline,
)

__all__ = [
    "PipelineError",
    "PipelineResult",
    "PipelineSession",
    "PipelineStageLatency",
    "TranscriptionPipeline",
    "get_pipeline",
    "set_pipeline",
]

_pipeline: TranscriptionPipeline | None = None


def get_pipeline() -> TranscriptionPipeline:
    """Return the global pipeline instance, creating it if necessary.

    On first call, constructs a :class:`~groundcontrol.pipeline._runner.DefaultTranscriptionPipeline`
    wired to the current VAD, speech engine, the on-device correction runtime and
    (optionally) the LLM provider singleton. The general LLM is only wired when
    ``settings.llm.enabled`` or translation is enabled.
    """
    global _pipeline
    if _pipeline is None:
        from groundcontrol.config.settings import get_settings
        from groundcontrol.corrections import get_correction_runtime
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline
        from groundcontrol.speech import get_speech_engine
        from groundcontrol.vad import effective_vad_threshold, get_vad

        cfg = get_settings()

        # Wire the LLM provider when transformations OR translation is enabled -
        # both features share the same provider instance.
        llm_provider = None
        if cfg.llm.enabled or cfg.llm.translation_enabled:
            from groundcontrol.llm import get_llm_provider

            llm_provider = get_llm_provider()

        # Resolve the active mode's prompt template, falling back to the
        # top-level legacy field if the mode is not found.
        active_mode = next(
            (m for m in cfg.llm.modes if m.id == cfg.llm.active_mode_id),
            None,
        )
        prompt_template = (
            active_mode.prompt_template if active_mode is not None else cfg.llm.prompt_template
        )

        _pipeline = DefaultTranscriptionPipeline(
            vad=get_vad(),
            speech_engine=get_speech_engine(),
            vad_enabled=cfg.speech.vad_enabled,
            vad_threshold=effective_vad_threshold(cfg),
            llm_provider=llm_provider,
            llm_enabled=cfg.llm.enabled,
            correction_provider=get_correction_runtime(),
            prompt_template=prompt_template,
            active_mode_id=cfg.llm.active_mode_id,
            llm_temperature=cfg.llm.temperature,
            llm_max_tokens=cfg.llm.max_tokens,
            translation_enabled=cfg.llm.translation_enabled,
            translation_language=cfg.llm.translation_language,
            paste_delay_ms=cfg.clipboard.paste_delay_ms,
            restore_clipboard=cfg.clipboard.restore_clipboard,
        )
    return _pipeline


def set_pipeline(pipeline: TranscriptionPipeline | None) -> None:
    """Replace the global pipeline instance.

    Pass ``None`` to reset to the default lazy-initialised pipeline on the next
    :func:`get_pipeline` call.  Primarily used in tests.
    """
    global _pipeline
    _pipeline = pipeline
