"""Default transcription pipeline implementation.

Runs captured audio through ordered stages:
1. VAD filtering - silence is discarded, only speech frames continue.
2. STT transcription - speech frames are converted to text.
2.5. LLM post-processing - optional grammar/clarity correction (graceful fallback on failure).
3. Clipboard - text is copied to the Windows clipboard; Ctrl+V optionally sent.

In Voice Agent mode only stages 1-2 run: the transcript is the agent's question, which the
pipeline session hands to the agent. Nothing is copied or pasted.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from typing import TYPE_CHECKING, Final

import numpy as np
from loguru import logger

from groundcontrol.audio import resample
from groundcontrol.config.settings import ASK_AI_MODE_ID, VOICE_AGENT_MODE_ID
from groundcontrol.corrections._prompts import build_translation_prompt
from groundcontrol.llm import LLMVisionUnsupportedError, as_chat_provider
from groundcontrol.pipeline._prompting import build_ask_ai_messages, build_ask_ai_prompt
from groundcontrol.pipeline._types import PipelineError, PipelineResult, PipelineStageLatency
from groundcontrol.speech import SpeechError

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from groundcontrol.audio._types import AudioBuffer
    from groundcontrol.context import CapturedContext
    from groundcontrol.corrections._types import CorrectionProvider
    from groundcontrol.llm import ChatLLMProvider, ChatMessage
    from groundcontrol.llm._types import LLMProvider
    from groundcontrol.speech import SpeechEngine
    from groundcontrol.vad._types import VoiceActivityDetector

_MIN_AUDIO_RMS: Final[float] = 1e-4
_SHORT_CLIP_MAX_SECONDS: Final[float] = 1.4
_SHORT_CLIP_MIN_RMS: Final[float] = 0.0025
_UNKNOWN_LABEL: Final[str] = "unknown"


def _ms(seconds: float) -> str:
    """Format *seconds* as whole milliseconds, e.g. ``118ms``."""
    return f"{round(seconds * 1000)}ms"


def _emit_stage(callback: Callable[[str], None] | None, stage: str) -> None:
    if callback is None:
        return
    try:
        callback(stage)
    except Exception as exc:
        logger.debug("Pipeline stage notification failed", stage=stage, error=str(exc))


def _nonempty_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _restore_clipboard_snapshot(snapshot: object, expected_text: str) -> None:
    """Restore the clipboard after the target app has consumed the pasted transcript."""
    try:
        from groundcontrol.system.clipboard import restore_clipboard

        restore_clipboard(snapshot, expected_text=expected_text)
    except Exception as exc:
        logger.debug("Clipboard restore failed", error=str(exc))


class DefaultTranscriptionPipeline:
    """Orchestrates audio → VAD → STT → (optional LLM) → clipboard.

    Args:
        vad: Voice activity detector used to filter silence from the audio.
        speech_engine: Speech-to-text engine used for transcription.
        vad_threshold: Speech probability threshold for VAD filtering (0.0-1.0).
        vad_enabled: When ``False``, send non-silent audio to STT without filtering.
        llm_provider: Optional LLM provider for post-processing corrections.
        correction_provider: Optional on-device correction runtime (local small model).
        llm_enabled: When ``True`` and *llm_provider* is set, run LLM after STT.
        prompt_template: Template with ``{text}`` placeholder for the LLM prompt.
        llm_temperature: Sampling temperature passed to the LLM.
        llm_max_tokens: Maximum tokens the LLM may generate.
        paste_delay_ms: Delay after hotkey modifiers are released before pasting.
    """

    def __init__(
        self,
        vad: VoiceActivityDetector,
        speech_engine: SpeechEngine,
        vad_threshold: float = 0.5,
        llm_provider: LLMProvider | None = None,
        llm_enabled: bool = False,
        correction_provider: CorrectionProvider | None = None,
        prompt_template: str = (
            "Correct the following transcription for grammar and clarity."
            " Return only the corrected text.\n\n{text}"
        ),
        active_mode_id: str = "default",
        llm_temperature: float = 0.3,
        llm_max_tokens: int = 1024,
        translation_enabled: bool = False,
        translation_language: str = "de",
        vad_enabled: bool = True,
        paste_delay_ms: int = 50,
        restore_clipboard: bool = False,
    ) -> None:
        """Initialise the pipeline without starting any background activity."""
        self._vad = vad
        self._speech_engine = speech_engine
        self._vad_threshold = vad_threshold
        self._vad_enabled = vad_enabled
        self._llm_provider = llm_provider
        self._llm_enabled = llm_enabled
        self._correction_provider = correction_provider
        self._prompt_template = prompt_template
        self._active_mode_id = active_mode_id
        self._llm_temperature = llm_temperature
        self._llm_max_tokens = llm_max_tokens
        self._translation_enabled = translation_enabled
        self._translation_language = translation_language
        self._paste_delay_ms = paste_delay_ms
        self._restore_clipboard = restore_clipboard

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
        """Run the full pipeline on *audio_buffer*.

        Stages execute sequentially. If VAD detects no speech (or unfiltered
        audio is silent), skip STT and clipboard stages.

        Args:
            audio_buffer: Captured audio from the microphone.
            language: ISO 639-1 code for forced-language decoding, or ``None``
                for automatic detection.
            auto_paste: When ``True``, simulate Ctrl+V after copying to clipboard.
            context: Clipboard text, screenshots, images and documents captured at
                recording start. Used by Ask AI as context for the question.

        Returns:
            :class:`PipelineResult` if speech was detected and transcribed,
            ``None`` if the audio contained no speech.

        Raises:
            PipelineError: If VAD or STT encounters an unrecoverable error.
        """
        pipeline_start = time.perf_counter()
        latency = PipelineStageLatency()
        _emit_stage(stage_callback, "transcribing")

        # ------------------------------------------------------------------
        # Stage 0: Resample to 16 kHz if the capture rate differs
        # ------------------------------------------------------------------
        # The VAD and Whisper expect 16 kHz. When a
        # Bluetooth device (e.g. AirPods) captures at its native 48000 Hz we
        # resample once here so every downstream stage gets 16 kHz.
        pipeline_rate = 16_000
        audio_data = audio_buffer.data
        sample_rate = audio_buffer.sample_rate

        if sample_rate != pipeline_rate:
            audio_data = resample(audio_data, sample_rate, pipeline_rate)
            logger.debug(
                "Resampled audio for pipeline",
                original_rate=sample_rate,
                target_rate=pipeline_rate,
                original_samples=len(audio_buffer.data),
                resampled_samples=len(audio_data),
            )
            sample_rate = pipeline_rate

        # ------------------------------------------------------------------
        # Stage 1: VAD filtering
        # ------------------------------------------------------------------
        vad_start = time.perf_counter()
        audio_rms = (
            float(np.sqrt(np.mean(np.square(audio_data, dtype=np.float64))))
            if len(audio_data) > 0
            else 0.0
        )
        logger.info(
            "Audio capture input",
            captured_seconds=round(audio_buffer.duration_seconds, 3),
            capture_rate=audio_buffer.sample_rate,
            pipeline_rate=sample_rate,
            rms=round(audio_rms, 5),
        )
        if len(audio_data) == 0 or audio_rms < _MIN_AUDIO_RMS:
            # A silent hold-to-talk clip has no speech to locate. Avoid loading or
            # invoking Silero for an answer RMS already knows.
            latency.vad_seconds = time.perf_counter() - vad_start
            logger.info("Silent audio - skipping transcription")
            return None
        try:
            if self._vad_enabled:
                if not self._vad.is_loaded():
                    self._vad.load()

                filtered_audio = self._vad.filter_speech(
                    audio_data,
                    sample_rate,
                    self._vad_threshold,
                )
            else:
                filtered_audio = audio_data
        except Exception as exc:
            raise PipelineError(f"VAD filtering failed: {exc}") from exc
        finally:
            latency.vad_seconds = time.perf_counter() - vad_start

        if len(filtered_audio) == 0:
            duration_seconds = len(audio_data) / sample_rate
            if duration_seconds <= _SHORT_CLIP_MAX_SECONDS and audio_rms >= _SHORT_CLIP_MIN_RMS:
                # Silero needs enough context and can reject a very short but clearly
                # audible word such as "yes" or "no". Keep the complete clip for STT.
                filtered_audio = audio_data
                logger.info(
                    "Short non-silent clip bypassed VAD rejection",
                    duration_seconds=round(duration_seconds, 3),
                    rms=round(audio_rms, 4),
                )

        total_samples = len(audio_data)
        speech_samples = len(filtered_audio)
        speech_ratio = speech_samples / total_samples if total_samples > 0 else 0.0

        if speech_samples == 0:
            logger.info("No speech detected - skipping transcription")
            return None

        logger.debug(
            "VAD stage complete",
            speech_ratio=f"{speech_ratio:.1%}",
            original_samples=total_samples,
            speech_samples=speech_samples,
        )

        # ------------------------------------------------------------------
        # Stage 2: Transcription
        # ------------------------------------------------------------------
        stt_start = time.perf_counter()
        try:
            if not self._speech_engine.is_loaded():
                raise PipelineError(
                    "Speech engine is not loaded. Load a model before running the pipeline."
                )

            if segment_callback is not None:
                result = self._speech_engine.transcribe_streaming(
                    filtered_audio,
                    sample_rate,
                    language=language,
                    on_segment=segment_callback,
                )
            else:
                result = self._speech_engine.transcribe(
                    filtered_audio,
                    sample_rate,
                    language=language,
                )
        except PipelineError:
            raise
        except Exception as exc:
            raise PipelineError(f"Transcription failed: {exc}") from exc
        finally:
            latency.transcription_seconds = time.perf_counter() - stt_start

        if not result.text:
            logger.info("Transcription produced empty text - discarding result")
            return None

        model_id = result.model_id
        engine = result.engine
        device, model_name = self._engine_details(model_id)
        model_label = model_id or _UNKNOWN_LABEL
        stt_seconds = latency.transcription_seconds
        speech_seconds = speech_samples / sample_rate
        rtf = stt_seconds / speech_seconds if speech_seconds > 0 else 0.0
        word_count = len(result.text.split())
        logger.info(
            f"Transcription complete | model={model_label} engine={engine or _UNKNOWN_LABEL} "
            f"device={device} audio={speech_seconds:.2f}s stt={_ms(stt_seconds)} "
            f"rtf={rtf:.3f} words={word_count}",
            model=model_label,
            engine=engine,
            device=device,
            audio_seconds=round(speech_seconds, 2),
            stt_ms=round(stt_seconds * 1000),
            rtf=round(rtf, 3),
            words=word_count,
            language=result.language,
            captured_seconds=round(audio_buffer.duration_seconds, 3),
            speech_seconds=round(speech_seconds, 3),
        )

        raw_text = result.text
        context_summary = context.summary() if context is not None else None

        if self._active_mode_id == VOICE_AGENT_MODE_ID:
            latency.total_seconds = time.perf_counter() - pipeline_start
            logger.info(
                f"Pipeline complete (voice agent) | model={model_label} "
                f"total={_ms(latency.total_seconds)} stt={_ms(stt_seconds)}",
                model=model_label,
                total_ms=round(latency.total_seconds * 1000),
                stt_ms=round(stt_seconds * 1000),
            )
            return PipelineResult(
                text=raw_text,
                raw_text=raw_text,
                language=result.language,
                audio_duration_seconds=audio_buffer.duration_seconds,
                speech_ratio=speech_ratio,
                model_id=model_id,
                engine=engine,
                model_name=model_name,
                latency=latency,
                context_summary=context_summary,
                handled_by=VOICE_AGENT_MODE_ID,
            )

        # ------------------------------------------------------------------
        # Stage 2.5: LLM post-processing (optional, non-fatal)
        #
        # Four modes determined by (llm_enabled, translation_enabled):
        #   (True,  True)  -> transform prompt + translate suffix - single call
        #   (True,  False) -> transform only - existing behaviour
        #   (False, True)  -> translate only - dedicated translation prompt
        #   (False, False) → skip LLM entirely
        # ------------------------------------------------------------------
        corrected_text: str | None = None
        llm_start = time.perf_counter()
        _llm_active = (
            self._llm_enabled or self._translation_enabled
        ) and self._llm_provider is not None
        correction_uses_general_llm = False
        try:
            if (
                self._correction_provider is not None
                and not self._translation_enabled
                and self._active_mode_id not in (ASK_AI_MODE_ID, VOICE_AGENT_MODE_ID)
            ):
                _emit_stage(stage_callback, "polishing")
                correction_uses_general_llm = (
                    getattr(self._correction_provider, "uses_general_llm", False) is True
                )
                corrected_text = self._correction_provider.correct(
                    raw_text,
                    mode_id=self._active_mode_id,
                    mode_prompt=self._prompt_template,
                )
                if corrected_text is not None:
                    logger.info(
                        "Local correction applied",
                        mode=self._active_mode_id,
                        original_length=len(raw_text),
                        result_length=len(corrected_text),
                    )

            if corrected_text is None and _llm_active and not correction_uses_general_llm:
                if self._active_mode_id not in (ASK_AI_MODE_ID, VOICE_AGENT_MODE_ID):
                    _emit_stage(stage_callback, "polishing")
                if self._active_mode_id == ASK_AI_MODE_ID and self._llm_enabled:
                    # Ask AI mode: transcribed audio is the user question; the captured
                    # context (copied text, documents, images) is the reference material.
                    # Translation is intentionally skipped in Ask AI mode -
                    # the LLM generates the answer, not a translation.
                    logger.info(
                        "Ask AI mode - sending query to LLM",
                        question_length=len(raw_text),
                        context_length=len(context.text or "") if context is not None else 0,
                        documents=len(context.documents) if context is not None else 0,
                        images=len(context.images) if context is not None else 0,
                    )
                    corrected_text = self._ask_ai(raw_text, context)
                    logger.info(
                        "Ask AI response received",
                        response_length=len(corrected_text),
                    )
                elif self._llm_enabled and self._translation_enabled:
                    # Transformation + translation in one call.
                    # Append the translation instruction to the mode prompt.
                    base_prompt = self._prompt_template.format(text=raw_text)
                    prompt = (
                        f"{base_prompt}\n\n"
                        f"After applying the transformation above, translate the final text "
                        f"into {self._translation_language}. Preserve every fact, name, number, "
                        f"unit, date and technical term. Match the transformed tone and do not "
                        f"summarize, explain or add notes. Return only the translation."
                    )
                    logger.info(
                        "LLM transform+translate - single call",
                        target_language=self._translation_language,
                    )
                    corrected_text = self._llm_provider.generate(  # type: ignore[union-attr]
                        prompt,
                        temperature=self._llm_temperature,
                        max_tokens=self._llm_max_tokens,
                    )
                    logger.info(
                        "LLM transform+translate complete",
                        original_length=len(raw_text),
                        result_length=len(corrected_text),
                    )
                elif self._llm_enabled:
                    # Transformation only - existing behaviour.
                    prompt = self._prompt_template.format(text=raw_text)
                    corrected_text = self._llm_provider.generate(  # type: ignore[union-attr]
                        prompt,
                        temperature=self._llm_temperature,
                        max_tokens=self._llm_max_tokens,
                    )
                    logger.info(
                        "LLM post-processing complete",
                        original_length=len(raw_text),
                        corrected_length=len(corrected_text),
                    )
                else:
                    # Translation only (transformation disabled).
                    prompt = build_translation_prompt(raw_text, self._translation_language)
                    logger.info(
                        "Translation-only mode",
                        target_language=self._translation_language,
                        source_length=len(raw_text),
                    )
                    corrected_text = self._llm_provider.generate(  # type: ignore[union-attr]
                        prompt,
                        temperature=self._llm_temperature,
                        max_tokens=self._llm_max_tokens,
                    )
                    logger.info(
                        "Translation complete",
                        result_length=len(corrected_text),
                    )
        except Exception as exc:
            logger.warning("LLM post-processing failed - using raw transcription", error=str(exc))
            corrected_text = None
        finally:
            latency.llm_seconds = time.perf_counter() - llm_start

        corrected_text = _nonempty_text(corrected_text)
        final_text = corrected_text if corrected_text is not None else raw_text

        # ------------------------------------------------------------------
        # Stage 3: Clipboard (non-fatal - log and continue on failure)
        # ------------------------------------------------------------------
        clipboard_start = time.perf_counter()
        _emit_stage(stage_callback, "delivering")
        copied = False
        pasted = False
        deferred_paste = False
        try:
            from groundcontrol.system.clipboard import (
                copy_text,
                paste_text,
                snapshot_clipboard,
                with_trailing_paste_space,
            )

            snapshot: object | None = None
            if auto_paste and not suppress_paste and self._restore_clipboard:
                try:
                    snapshot = snapshot_clipboard()
                except Exception as exc:
                    logger.debug("Clipboard snapshot failed", error=str(exc))

            clipboard_text = (
                with_trailing_paste_space(final_text)
                if auto_paste and not suppress_paste
                else final_text
            )
            copy_text(clipboard_text)
            copied = True

            native_shell_paste = (
                auto_paste
                and not suppress_paste
                and sys.platform == "darwin"
                and os.environ.get("GROUNDCONTROL_NATIVE_PASTE") == "1"
            )
            if native_shell_paste:
                # The transcript is on NSPasteboard. The Tauri process owns the app's
                # Accessibility grant and sends Command+V as soon as it receives the result.
                deferred_paste = True
            elif auto_paste and not suppress_paste:
                paste_text(delay_seconds=self._paste_delay_ms / 1000)
                pasted = True
            if snapshot is not None and deferred_paste:
                # Wait for the Tauri shell to acknowledge Command+V. The deferred
                # registry also has a fallback timer if the app disappears.
                from groundcontrol.system.clipboard import defer_clipboard_restore

                defer_clipboard_restore(snapshot, clipboard_text)
            elif snapshot is not None and pasted:
                timer = threading.Timer(
                    0.18,
                    _restore_clipboard_snapshot,
                    args=(snapshot, clipboard_text),
                )
                timer.daemon = True
                timer.start()
        except Exception as exc:
            logger.warning("Clipboard operation failed", error=str(exc))
        finally:
            latency.clipboard_seconds = time.perf_counter() - clipboard_start

        latency.total_seconds = time.perf_counter() - pipeline_start

        logger.info(
            f"Pipeline complete | model={model_label} total={_ms(latency.total_seconds)} "
            f"vad={_ms(latency.vad_seconds)} stt={_ms(stt_seconds)} "
            f"llm={_ms(latency.llm_seconds)} clipboard={_ms(latency.clipboard_seconds)}",
            model=model_label,
            total_ms=round(latency.total_seconds * 1000),
            vad_ms=round(latency.vad_seconds * 1000),
            stt_ms=round(stt_seconds * 1000),
            llm_ms=round(latency.llm_seconds * 1000),
            clipboard_ms=round(latency.clipboard_seconds * 1000),
        )

        return PipelineResult(
            text=final_text,
            raw_text=raw_text,
            corrected_text=corrected_text,
            language=result.language,
            audio_duration_seconds=audio_buffer.duration_seconds,
            speech_ratio=speech_ratio,
            model_id=model_id,
            engine=engine,
            model_name=model_name,
            latency=latency,
            copied_to_clipboard=copied,
            pasted=pasted,
            paste_deferred=deferred_paste,
            context_summary=context_summary,
        )

    def _ask_ai(self, question: str, context: CapturedContext | None) -> str:
        """Answer *question* with the captured context; images go through streaming chat.

        Text-only questions keep the single ``generate`` call (and therefore the exact prompt)
        used before image support. When the model rejects images the question is retried once
        without them.
        """
        provider = self._llm_provider
        if provider is None:
            raise PipelineError("No LLM provider configured")
        if context is None or not context.images:
            return provider.generate(
                build_ask_ai_prompt(self._prompt_template, question, context),
                temperature=self._llm_temperature,
                max_tokens=self._llm_max_tokens,
            )
        chat = as_chat_provider(provider)
        try:
            messages = build_ask_ai_messages(
                self._prompt_template, question, context, with_images=chat.supports_vision()
            )
            return self._complete(chat, messages)
        except LLMVisionUnsupportedError:
            logger.warning("LLM rejected the image; retrying Ask AI without it")
            messages = build_ask_ai_messages(
                self._prompt_template, question, context, with_images=False
            )
            return self._complete(chat, messages)

    def _complete(self, chat: ChatLLMProvider, messages: Sequence[ChatMessage]) -> str:
        deltas = chat.stream_chat(
            messages, temperature=self._llm_temperature, max_tokens=self._llm_max_tokens
        )
        return "".join(deltas).strip()

    def _engine_details(self, model_id: str) -> tuple[str, str]:
        """Return ``(device, display_name)`` from the engine metadata, never raising.

        The display name is only used when the metadata describes the model that actually
        produced the text; otherwise *model_id* stands in for it.
        """
        try:
            meta = self._speech_engine.metadata()
        except SpeechError:
            logger.debug("Engine metadata unavailable for pipeline log")
            return _UNKNOWN_LABEL, model_id
        name = meta.display_name if meta.model_id == model_id else ""
        return meta.device or _UNKNOWN_LABEL, name or model_id
