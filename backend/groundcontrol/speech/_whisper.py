"""Whisper speech engine backed by faster-whisper / CTranslate2.

Uses :class:`faster_whisper.WhisperModel` for efficient CPU and GPU inference.
CUDA is detected automatically at load time; falls back to CPU when unavailable.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, cast

from loguru import logger

from groundcontrol.audio import resample
from groundcontrol.models import ENGINE_WHISPER, WHISPER_ID_PREFIX, normalize_speech_model_id
from groundcontrol.speech._quantization import read_stored_weight_dtype, select_compute_type
from groundcontrol.speech._types import (
    ModelMetadata,
    SpeechError,
    TranscriptionResult,
)
from groundcontrol.system import _cuda_dll

if TYPE_CHECKING:
    from collections.abc import Callable

    import numpy as np
    from numpy.typing import NDArray

    from groundcontrol.models import ModelInfo

# All ISO 639-1 codes supported by Whisper (99 languages).
_WHISPER_LANGUAGES: list[str] = [
    "af",
    "am",
    "ar",
    "as",
    "az",
    "ba",
    "be",
    "bg",
    "bn",
    "bo",
    "br",
    "bs",
    "ca",
    "cs",
    "cy",
    "da",
    "de",
    "el",
    "en",
    "es",
    "et",
    "eu",
    "fa",
    "fi",
    "fo",
    "fr",
    "gl",
    "gu",
    "ha",
    "haw",
    "he",
    "hi",
    "hr",
    "ht",
    "hu",
    "hy",
    "id",
    "is",
    "it",
    "ja",
    "jw",
    "ka",
    "kk",
    "km",
    "kn",
    "ko",
    "la",
    "lb",
    "ln",
    "lo",
    "lt",
    "lv",
    "mg",
    "mi",
    "mk",
    "ml",
    "mn",
    "mr",
    "ms",
    "mt",
    "my",
    "ne",
    "nl",
    "nn",
    "no",
    "oc",
    "pa",
    "pl",
    "ps",
    "pt",
    "ro",
    "ru",
    "sa",
    "sd",
    "si",
    "sk",
    "sl",
    "sn",
    "so",
    "sq",
    "sr",
    "su",
    "sv",
    "sw",
    "ta",
    "te",
    "tg",
    "th",
    "tk",
    "tl",
    "tr",
    "tt",
    "uk",
    "ur",
    "uz",
    "vi",
    "yi",
    "yo",
    "zh",
]

_BENCHMARK_RUNS = 3
_WHISPER_SAMPLE_RATE = 16_000
# Greedy decoding is ~2x faster than beam search on CPU with no material accuracy loss for
# short dictation clips; GPUs absorb the beam cost, so they keep the higher-accuracy setting.
_CPU_BEAM_SIZE = 1
_CUDA_BEAM_SIZE = 5
# Whisper decodes 30 s windows. Without timestamp tokens each window becomes one hard-cut
# segment and long audio loses text, so timestamps are only skipped for single-window clips.
_SINGLE_WINDOW_SECONDS: Final = 30.0
_SINGLE_WINDOW_MARGIN_SECONDS: Final = 0.5
_DEFAULT_WHISPER_SIZE: Final = "base"
_DEFAULT_WHISPER_MODEL_ID: Final = f"{WHISPER_ID_PREFIX}{_DEFAULT_WHISPER_SIZE}"
_REGISTRY_UNCHECKED: Final = object()


def _whisper_size(model_id: str) -> str:
    """Return the faster-whisper size for *model_id* (``whisper-small`` -> ``small``).

    A bare size such as ``small`` is still accepted for one release.

    Raises:
        SpeechError: If *model_id* names a non-Whisper model (e.g. ``phonon-2``).
    """
    canonical = normalize_speech_model_id(model_id)
    if not canonical.startswith(WHISPER_ID_PREFIX) or canonical == WHISPER_ID_PREFIX:
        raise SpeechError(f"WhisperEngine cannot load model '{model_id}'")
    return canonical[len(WHISPER_ID_PREFIX) :]


class WhisperEngine:
    """faster-whisper based speech-to-text engine.

    Wraps :class:`faster_whisper.WhisperModel` and adapts it to the
    :class:`~groundcontrol.speech.SpeechEngine` Protocol.

    GPU support is automatic: if CUDA is available when :meth:`load` is called
    with ``device="auto"``, the model loads onto the GPU with ``int8_float16``
    for int8-stored weights (the bundled models) and ``float16`` otherwise.
    Otherwise it falls back to CPU with ``int8``.
    """

    def __init__(
        self,
        *,
        cpu_threads: int = 0,
        beam_size: int | None = None,
        gpu_enabled: bool = True,
    ) -> None:
        """Initialise without loading the model.

        Args:
            cpu_threads: Threads for CPU inference; ``0`` lets CTranslate2 choose.
                Applies on the next :meth:`load`.
            beam_size: Beam width override; ``None`` picks 1 on CPU and 5 on CUDA.
                Applies to the next transcription.
            gpu_enabled: When ``False`` the model always loads on the CPU.
                Applies on the next :meth:`load`.
        """
        self._model: Any = None
        self._model_size: str = _DEFAULT_WHISPER_SIZE
        self._model_id: str = _DEFAULT_WHISPER_MODEL_ID
        self._display_name: str = ""
        self._device: str = "cpu"
        self._compute_type: str = "int8"
        self._loading: bool = False
        self._cpu_threads: int = cpu_threads
        self._beam_size: int | None = beam_size
        self._gpu_enabled: bool = gpu_enabled

    def configure(
        self,
        *,
        cpu_threads: int,
        beam_size: int | None,
        gpu_enabled: bool,
    ) -> None:
        """Update decode and load options without reloading the model.

        ``beam_size`` takes effect on the next transcription; ``cpu_threads`` and
        ``gpu_enabled`` only take effect the next time :meth:`load` runs.
        """
        self._cpu_threads = cpu_threads
        self._beam_size = beam_size
        self._gpu_enabled = gpu_enabled

    def _effective_beam_size(self) -> int:
        """Return the configured beam size, or the per-device default."""
        if self._beam_size is not None:
            return self._beam_size
        return _CUDA_BEAM_SIZE if self._device == "cuda" else _CPU_BEAM_SIZE

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    @property
    def is_loading(self) -> bool:
        """Return ``True`` while a model load is in progress."""
        return self._loading

    def load(self, model_id: str = _DEFAULT_WHISPER_MODEL_ID, device: str = "auto") -> None:
        """Load the Whisper model into memory.

        Args:
            model_id: Registry id such as ``whisper-small`` or ``whisper-large-v3``.
                A bare size (``small``) is still accepted for one release.
            device: ``"auto"`` to detect GPU, ``"cpu"``, or ``"cuda"``.

        Raises:
            SpeechError: If *model_id* is not a Whisper model, faster-whisper is not
                installed or loading fails, or if a load is already in progress.
        """
        if self._loading:
            raise SpeechError("A model load is already in progress")
        canonical_id = normalize_speech_model_id(model_id)
        model_size = _whisper_size(canonical_id)
        self._loading = True
        try:
            self._load_impl(
                model_size=model_size,
                device=device,
                model_id=canonical_id,
            )
        finally:
            self._loading = False

    def _load_impl(
        self,
        model_size: str = _DEFAULT_WHISPER_SIZE,
        device: str = "auto",
        model_id: str | None = None,
        registry_info: object = _REGISTRY_UNCHECKED,
    ) -> None:
        """Internal load implementation (caller must manage ``_loading`` flag).

        Raises:
            SpeechError: If faster-whisper is not installed or loading fails.
        """
        # ctranslate2 loads cuBLAS lazily; register and preload the bundled
        # runtime DLLs before constructing the model.
        _cuda_dlls_available = True  # Optimistic; set False if critical DLLs fail to load.
        try:
            import ctypes
            import os
            import sys
            from pathlib import Path as _Path

            if sys.platform == "win32":
                _nvidia_dirs = _cuda_dll.cuda_bin_dirs()
                _bin_dirs = list(_nvidia_dirs)
                _is_frozen = getattr(sys, "frozen", False)
                if _is_frozen:
                    _meipass = _Path(getattr(sys, "_MEIPASS", ""))
                    if _meipass.is_dir():
                        _ct2_dir = _meipass / "ctranslate2"
                        if _ct2_dir.is_dir():
                            os.add_dll_directory(str(_ct2_dir))
                            _bin_dirs.append(_ct2_dir)
                        _bin_dirs.append(_meipass)

                for _bin_dir in _nvidia_dirs:
                    os.add_dll_directory(str(_bin_dir))

                # Preload in dependency order: runtime → nvrtc → cublas → cudnn.
                # cublas and cublasLt are required for CUDA inference; if they cannot
                # be found in ANY search directory, mark CUDA unavailable so we skip
                # device="cuda" and avoid a ctranslate2 hang on systems where the GPU
                # driver exists but the CUDA compute libraries are incomplete.
                _critical_cuda_dlls = {"cublas64_12.dll", "cublasLt64_12.dll"}
                _dll_load_order = [
                    "cudart64_12.dll",
                    "nvrtc64_120_0.dll",
                    "cublas64_12.dll",
                    "cublasLt64_12.dll",
                    "cudnn64_9.dll",
                ]
                for _dll_name in _dll_load_order:
                    _dll_loaded = False
                    for _d in _bin_dirs:
                        _dll_path = _d / _dll_name
                        try:
                            ctypes.windll.LoadLibrary(str(_dll_path))
                            logger.debug("Preloaded CUDA DLL", dll=_dll_name)
                            _dll_loaded = True
                            break
                        except OSError as _load_exc:
                            logger.debug(
                                "Could not preload CUDA DLL",
                                dll=_dll_name,
                                error=str(_load_exc),
                            )
                    if not _dll_loaded and _dll_name in _critical_cuda_dlls:
                        logger.warning(
                            "Critical CUDA DLL not found - forcing CPU inference",
                            dll=_dll_name,
                            is_frozen=_is_frozen,
                        )
                        _cuda_dlls_available = False
        except (OSError, TypeError) as _dll_exc:
            logger.opt(exception=True).warning("Could not preload CUDA DLL libraries")
            _cuda_dlls_available = False

        try:
            import ctranslate2
        except ImportError as exc:
            raise SpeechError(
                "faster-whisper is not installed. Install with: pip install groundcontrol[speech]"
            ) from exc

        resolved_device = device
        if not self._gpu_enabled:
            resolved_device = "cpu"
        elif device == "auto":
            try:
                if not _cuda_dlls_available:
                    resolved_device = "cpu"
                else:
                    resolved_device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
            except Exception:
                resolved_device = "cpu"

        # Resolve the locally-cached HF snapshot path so faster-whisper
        # loads from disk rather than triggering a re-download.
        model_path: str = model_size
        model_id = model_id or f"{WHISPER_ID_PREFIX}{model_size}"
        display_name = f"Whisper {model_size}"
        try:
            from groundcontrol.models import get_model_registry

            if registry_info is _REGISTRY_UNCHECKED:
                info = get_model_registry().get_model(model_id)
            else:
                info = cast("ModelInfo | None", registry_info)
            if info is not None:
                display_name = info.name
            if info is not None and info.is_installed and info.path:
                model_path = info.path
                logger.debug(
                    "Resolved installed model directory",
                    model_size=model_size,
                    local_path=model_path,
                )
        except Exception:  # noqa: S110
            pass  # Fall back to model_size string if registry is unavailable.

        compute_type = select_compute_type(
            resolved_device, read_stored_weight_dtype(Path(model_path))
        )

        logger.info(
            "Loading Whisper model",
            model_size=model_size,
            device=resolved_device,
            compute_type=compute_type,
        )
        try:
            from faster_whisper import WhisperModel

            try:
                candidate_model = WhisperModel(
                    model_path,
                    device=resolved_device,
                    compute_type=compute_type,
                    cpu_threads=self._cpu_threads,
                    num_workers=1,
                )
            except ValueError as compute_exc:
                # CTranslate2 raises ValueError when the GPU lacks efficient int8 support.
                if compute_type != "int8_float16":
                    raise
                logger.warning(
                    "int8_float16 unsupported on this device, falling back to float16",
                    error=str(compute_exc),
                )
                compute_type = "float16"
                candidate_model = WhisperModel(
                    model_path,
                    device=resolved_device,
                    compute_type=compute_type,
                    cpu_threads=self._cpu_threads,
                    num_workers=1,
                )
            # A silent inference doubles as the CUDA probe: if runtime libraries
            # (e.g. cublas64_12.dll) are missing, the WhisperModel constructor
            # succeeds but encoding fails.  Detect that now and fall back to CPU/int8.
            try:
                self._warm_up(candidate_model, resolved_device)
            except RuntimeError as probe_exc:
                if resolved_device == "cuda" and (
                    "cublas" in str(probe_exc).lower() or "cublaslt" in str(probe_exc).lower()
                ):
                    logger.warning(
                        "CUDA inference failed (cublas missing), falling back to CPU",
                        error=str(probe_exc),
                    )
                    del candidate_model
                    resolved_device = "cpu"
                    compute_type = "int8"
                    candidate_model = WhisperModel(
                        model_path,  # use resolved local path, not bare model_size
                        device=resolved_device,
                        compute_type=compute_type,
                        cpu_threads=self._cpu_threads,
                        num_workers=1,
                    )
                    self._warm_up(candidate_model, resolved_device)
                else:
                    raise
            self._model = candidate_model
            self._model_size = model_size
            self._model_id = model_id
            self._display_name = display_name
            self._device = resolved_device
            self._compute_type = compute_type
            logger.info(
                "Whisper model loaded",
                model_size=model_size,
                device=resolved_device,
            )
        except Exception as exc:
            raise SpeechError(f"Failed to load Whisper model '{model_size}': {exc}") from exc

    @staticmethod
    def _warm_up(model: Any, device: str) -> None:
        """Run one silent inference so the first real dictation pays no start-up cost.

        Failures on CPU are logged and swallowed; on CUDA they propagate so that
        :meth:`_load_impl` can detect missing runtime libraries.
        """
        import numpy as _np  # noqa: ICN001

        start = time.perf_counter()
        try:
            silence = _np.zeros(_WHISPER_SAMPLE_RATE, dtype=_np.float32)
            list(model.transcribe(silence, language="en", beam_size=1, without_timestamps=True)[0])
        except Exception:
            if device == "cuda":
                raise
            logger.opt(exception=True).warning("Whisper warm-up inference failed; continuing")
            return
        logger.debug(
            "Whisper warm-up complete",
            device=device,
            elapsed_seconds=round(time.perf_counter() - start, 3),
        )

    def unload(self) -> None:
        """Release model resources and free memory."""
        if self._model is not None:
            self._model = None
            logger.info("Whisper model unloaded", model_size=self._model_size)

    def is_loaded(self) -> bool:
        """Return ``True`` when the model is ready to process audio."""
        return self._model is not None

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    def transcribe(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        language: str | None = None,
    ) -> TranscriptionResult:
        """Transcribe *audio* to text using the loaded Whisper model.

        If *sample_rate* differs from 16 kHz the audio is resampled (anti-aliased)
        before inference; callers that already supply 16 kHz pay nothing.

        Args:
            audio: Float32 mono audio samples.
            sample_rate: Sample rate of *audio* in Hz.
            language: ISO 639-1 code for forced decoding, or ``None`` for
                automatic language detection.

        Returns:
            :class:`TranscriptionResult` with text, detected language, and
            latency information.

        Raises:
            SpeechError: If the model is not loaded or inference fails.
        """
        return self._transcribe_impl(
            audio, sample_rate, language, None, failure_label="Transcription failed"
        )

    def transcribe_streaming(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        language: str | None = None,
        *,
        on_segment: Callable[[str], None],
    ) -> TranscriptionResult:
        """Transcribe *audio* and call *on_segment* for each completed segment.

        Identical to :meth:`transcribe` but invokes *on_segment* with each
        segment's text as the model finishes it, enabling progressive UI updates.

        Args:
            audio: Float32 mono audio samples.
            sample_rate: Sample rate of *audio* in Hz.
            language: ISO 639-1 code for forced decoding, or ``None`` for auto-detect.
            on_segment: Callback invoked with segment text as each segment completes.

        Returns:
            :class:`TranscriptionResult` with the full assembled text.

        Raises:
            SpeechError: If the model is not loaded or inference fails.
        """
        return self._transcribe_impl(
            audio,
            sample_rate,
            language,
            on_segment,
            failure_label="Streaming transcription failed",
        )

    def _transcribe_impl(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        language: str | None,
        on_segment: Callable[[str], None] | None,
        *,
        failure_label: str,
    ) -> TranscriptionResult:
        """Run one decode pass, optionally reporting each segment as it completes.

        Raises:
            SpeechError: If the model is not loaded or inference fails.
        """
        if not self.is_loaded():
            raise SpeechError("Model is not loaded. Call load() first.")

        audio = resample(audio, sample_rate, _WHISPER_SAMPLE_RATE)

        duration_seconds = len(audio) / _WHISPER_SAMPLE_RATE

        start = time.perf_counter()
        try:
            segments_gen, info = self._model.transcribe(
                audio,
                language=language,
                beam_size=self._effective_beam_size(),
                word_timestamps=False,
                without_timestamps=(
                    duration_seconds <= _SINGLE_WINDOW_SECONDS - _SINGLE_WINDOW_MARGIN_SECONDS
                ),
                # Dictation clips are short; carrying context only invites repetition loops.
                condition_on_previous_text=False,
                # The pipeline already VAD-filters before transcription.
                vad_filter=False,
            )

            text_parts: list[str] = []

            for segment in segments_gen:
                text_parts.append(segment.text)
                if on_segment is not None:
                    # Fire callback after each segment so the caller can stream it.
                    try:
                        on_segment(segment.text.strip())
                    except Exception:
                        logger.warning("segment_callback raised - ignoring to protect pipeline")

            text = "".join(text_parts).strip()
            latency = time.perf_counter() - start

            return TranscriptionResult(
                text=text,
                language=info.language,
                duration_seconds=duration_seconds,
                latency_seconds=latency,
                model_id=self._model_id,
                engine=ENGINE_WHISPER,
            )
        except Exception as exc:
            raise SpeechError(f"{failure_label}: {exc}") from exc

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def languages(self) -> list[str]:
        """Return all supported ISO 639-1 language codes."""
        return list(_WHISPER_LANGUAGES)

    def benchmark(self, audio: NDArray[np.float32], sample_rate: int) -> float:
        """Transcribe *audio* three times and return the mean latency in seconds.

        Args:
            audio: Representative audio sample used for timing.
            sample_rate: Sample rate of *audio* in Hz.

        Raises:
            SpeechError: If the model is not loaded.
        """
        if not self.is_loaded():
            raise SpeechError("Model is not loaded. Call load() first.")

        latencies: list[float] = []
        for _ in range(_BENCHMARK_RUNS):
            result = self.transcribe(audio, sample_rate)
            latencies.append(result.latency_seconds)

        return sum(latencies) / len(latencies)

    def metadata(self) -> ModelMetadata:
        """Return metadata for the currently loaded model.

        Raises:
            SpeechError: If no model is loaded.
        """
        if not self.is_loaded():
            raise SpeechError("Model is not loaded. Call load() first.")

        return ModelMetadata(
            model_size=self._model_size,
            device=self._device,
            compute_type=self._compute_type,
            supported_languages=list(_WHISPER_LANGUAGES),
            model_id=self._model_id,
            engine=ENGINE_WHISPER,
            display_name=self._display_name or f"Whisper {self._model_size}",
        )
