"""Shared types for the transcription pipeline.

Defines the :class:`TranscriptionPipeline` Protocol, :class:`PipelineResult`,
:class:`PipelineStageLatency`, and :class:`PipelineError` without importing
concrete implementations, preventing circular imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Callable

    from groundcontrol.audio._types import AudioBuffer
    from groundcontrol.context import CapturedContext

from groundcontrol.exceptions import GroundControlError

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class PipelineError(GroundControlError):
    """Raised when the transcription pipeline encounters an unrecoverable error."""


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class PipelineStageLatency:
    """Wall-clock latency measurements for each pipeline stage in seconds.

    Attributes:
        vad_seconds: Time spent in VAD filtering.
        transcription_seconds: Time spent in speech-to-text inference.
        llm_seconds: Time spent in LLM post-processing (0.0 when LLM is disabled or skipped).
        clipboard_seconds: Time spent writing to the clipboard (and optionally pasting).
        total_seconds: End-to-end elapsed time from audio drain to pipeline exit.
    """

    vad_seconds: float = 0.0
    transcription_seconds: float = 0.0
    llm_seconds: float = 0.0
    clipboard_seconds: float = 0.0
    total_seconds: float = 0.0


@dataclass
class PipelineResult:
    """Result of a complete transcription pipeline run.

    Attributes:
        text: Final output text (corrected if LLM ran successfully, otherwise raw STT output).
        raw_text: Unmodified STT output.
        corrected_text: LLM-corrected text, or ``None`` if LLM was not run or failed.
        language: ISO 639-1 language code detected by the STT engine, or ``None``.
        audio_duration_seconds: Duration of the source audio buffer in seconds.
        speech_ratio: Fraction of the audio buffer classified as speech (0.0-1.0).
        model_id: Registry id of the speech model that produced the text, as reported by the
            engine (``""`` when the engine did not report one).
        engine: Engine identifier that produced the text (``"whisper"``, ``"phonon"``).
        model_name: Human-readable model name from the engine metadata, or ``""`` if unknown.
        latency: Per-stage latency breakdown; ``latency.transcription_seconds`` is the STT time.
        copied_to_clipboard: ``True`` if the text was successfully placed on the clipboard.
        pasted: ``True`` if a Ctrl+V keystroke was sent after copying.
        paste_deferred: ``True`` when the desktop shell will send the paste keystroke.
        context_summary: Short label of the captured context (``"screenshot"``), or ``None``.
        handled_by: ``"clipboard"`` for normal runs; ``"voice_agent"`` when the transcript is a
            question for the Voice Agent (no LLM stage, nothing copied or pasted).
    """

    text: str
    raw_text: str
    language: str | None
    audio_duration_seconds: float
    speech_ratio: float
    model_id: str
    engine: str
    model_name: str = ""
    corrected_text: str | None = None
    latency: PipelineStageLatency = field(default_factory=PipelineStageLatency)
    copied_to_clipboard: bool = False
    pasted: bool = False
    paste_deferred: bool = False
    context_summary: str | None = None
    handled_by: str = "clipboard"


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class TranscriptionPipeline(Protocol):
    """Orchestrates the full audio → VAD → STT → clipboard pipeline."""

    def run(
        self,
        audio_buffer: AudioBuffer,
        *,
        language: str | None = None,
        auto_paste: bool = False,
        suppress_paste: bool = False,
        context: CapturedContext | None = None,
        segment_callback: Callable[[str], None] | None = None,
        stage_callback: Callable[[str], None] | None = None,
    ) -> PipelineResult | None:
        """Run the pipeline on *audio_buffer*.

        Args:
            audio_buffer: Captured audio from the microphone.
            language: ISO 639-1 code for forced-language decoding, or ``None``
                for automatic detection.
            auto_paste: When ``True``, simulate Ctrl+V after copying to clipboard.
            suppress_paste: When ``True``, skip the Ctrl+V step in Stage 3 even
                if *auto_paste* is ``True``.  Used when streaming mode has already
                pasted each segment individually.
            context: Clipboard text, screenshots, images and documents captured at
                recording start (Ask AI and Voice Agent modes).
            segment_callback: Optional callable invoked with each transcript
                segment text as it is produced.  ``None`` disables streaming.
            stage_callback: Optional callback receiving ``transcribing``,
                ``polishing``, or ``delivering`` as the pipeline advances.

        Returns:
            A :class:`PipelineResult` when speech was detected and transcribed,
            or ``None`` when no speech was found in the audio.
        """
        ...
