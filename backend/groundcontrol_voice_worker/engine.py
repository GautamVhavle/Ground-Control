"""Kokoro-82M synthesis on onnxruntime (CPU)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any, Protocol

import numpy as np
from loguru import logger

if TYPE_CHECKING:
    from numpy.typing import NDArray

    from groundcontrol_voice_worker.protocol import GraphOptimization

_WARMUP_TEXT = "Hi."
_WARMUP_LANG = "en-us"


class SynthLoadError(Exception):
    """Raised when the model or the voices pack cannot be loaded."""


class SynthError(Exception):
    """Raised when synthesising a text chunk fails."""


class Synthesizer(Protocol):
    """Text-to-speech engine used by the worker server."""

    def load(
        self, model_path: str, voices_path: str, threads: int, graph_opt: GraphOptimization
    ) -> list[str]:
        """Load the model, warm it up and return the available voice ids."""
        ...

    def synth(self, text: str, voice: str, speed: float, lang: str) -> NDArray[np.float32]:
        """Synthesise *text* and return mono float32 samples at the protocol sample rate."""
        ...


class KokoroSynth:
    """Kokoro-82M through ``kokoro_onnx`` with an explicitly configured onnxruntime session.

    ``model_q8f16.onnx`` must be loaded with ``ORT_ENABLE_BASIC``: full graph optimisation
    crashes onnxruntime natively while the session is created.
    """

    def __init__(self) -> None:
        """Create an unloaded synthesiser."""
        self._kokoro: Any = None

    def load(
        self, model_path: str, voices_path: str, threads: int, graph_opt: GraphOptimization
    ) -> list[str]:
        """Create the onnxruntime session, wrap it in Kokoro and run one warm-up synthesis.

        Raises:
            SynthLoadError: If the files are missing or onnxruntime/kokoro reject them.
        """
        started = time.perf_counter()
        try:
            import onnxruntime as ort
            from kokoro_onnx import Kokoro  # type: ignore[import-untyped,import-not-found]

            options = ort.SessionOptions()
            options.graph_optimization_level = (
                ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                if graph_opt == "all"
                else ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
            )
            if threads > 0:
                options.intra_op_num_threads = threads
            session = ort.InferenceSession(model_path, options, providers=["CPUExecutionProvider"])
            kokoro = Kokoro.from_session(session, voices_path)
            # Kokoro types ``voices`` as ndarray, but np.load returns an NpzFile for the pack.
            voices_pack: Any = kokoro.voices
            voices = sorted(str(name) for name in voices_pack.files)
            if not voices:
                raise SynthLoadError("the voices pack contains no voices")
            preferred = "af_heart" if "af_heart" in voices else voices[0]
            kokoro.create(_WARMUP_TEXT, voice=preferred, speed=1.0, lang=_WARMUP_LANG)
        except SynthLoadError:
            raise
        except (ImportError, OSError, ValueError, RuntimeError) as exc:
            raise SynthLoadError(f"{type(exc).__name__}: {exc}") from exc
        self._kokoro = kokoro
        logger.info(
            "Kokoro loaded",
            load_ms=round((time.perf_counter() - started) * 1000),
            voices=len(voices),
            graph_opt=graph_opt,
            threads=threads,
        )
        return voices

    def synth(self, text: str, voice: str, speed: float, lang: str) -> NDArray[np.float32]:
        """Synthesise one chunk with leading/trailing silence trimmed.

        Raises:
            SynthError: If the model is not loaded or synthesis fails.
        """
        if self._kokoro is None:
            raise SynthError("model is not loaded")
        try:
            samples, _rate = self._kokoro.create(text, voice=voice, speed=speed, lang=lang)
        except (ValueError, RuntimeError, IndexError, KeyError) as exc:
            raise SynthError(f"{type(exc).__name__}: {exc}") from exc
        return np.asarray(samples, dtype=np.float32).reshape(-1)
