"""Text-to-speech for the Voice Agent: voice catalog, streaming chunker and the voice engine.

Kokoro-82M runs in the isolated voice worker process (``groundcontrol_voice_worker``); this
package only talks to it and never imports kokoro, phonemizer or espeak-ng.

Exported symbols
----------------
VoiceEngine
    Protocol for streaming speech output.
VoiceEngineState, VoiceEvent, VoiceEngineError
    Engine lifecycle, events delivered to subscribers, and the engine error.
SubprocessVoiceEngine
    Engine backed by the voice worker process (constructed by the composition root).
SentenceChunker
    Splits a streaming LLM answer into speakable, geometrically growing chunks.
normalise_for_speech
    Strips markdown, links and emoji from text before it is spoken.
VoiceInfo, list_voices, get_voice, is_known_voice, lang_for_voice, DEFAULT_VOICE_ID,
UnknownVoiceError
    Voice catalog.
create_voice_engine
    Build the production engine from the path resolvers.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from loguru import logger

from groundcontrol.voice._catalog import (
    DEFAULT_VOICE_ID,
    UnknownVoiceError,
    VoiceInfo,
    get_voice,
    is_known_voice,
    lang_for_voice,
    list_voices,
)
from groundcontrol.voice._chunker import SentenceChunker
from groundcontrol.voice._text import normalise_for_speech
from groundcontrol.voice._types import VoiceEngine, VoiceEngineError, VoiceEngineState, VoiceEvent
from groundcontrol.voice._worker_client import SubprocessVoiceEngine

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = [
    "DEFAULT_VOICE_ID",
    "SentenceChunker",
    "SubprocessVoiceEngine",
    "UnknownVoiceError",
    "VoiceEngine",
    "VoiceEngineError",
    "VoiceEngineState",
    "VoiceEvent",
    "VoiceInfo",
    "create_voice_engine",
    "get_voice",
    "is_known_voice",
    "kokoro_model_available",
    "lang_for_voice",
    "list_voices",
    "normalise_for_speech",
    "resolve_voice_files",
]


def resolve_voice_files() -> tuple[Path, Path] | None:
    """Return ``(model, voices)`` paths of the installed Kokoro model, or ``None``.

    Looks in the downloaded-model registry first (where the app installs
    Kokoro-82M on demand), then falls back to the bundled/development roots.
    """
    from groundcontrol.system.paths import resolve_voice_model_files

    try:
        from groundcontrol.models import KOKORO_MODEL_ID, ModelType, get_model_registry

        registry = get_model_registry()
        candidates = [registry.get_model(KOKORO_MODEL_ID)]
        candidates.extend(registry.list_models(installed_only=True, model_type=ModelType.VOICE))
        seen: set[str] = set()
        for info in candidates:
            if info is None or info.id in seen or not info.is_installed or not info.path:
                continue
            seen.add(info.id)
            model_dir = Path(info.path)
            model = model_dir / "model_q8f16.onnx"
            voices = model_dir / "voices-v1.0.bin"
            if model.is_file() and voices.is_file():
                return model, voices
    except Exception as exc:  # pragma: no cover - registry lookup is defensive
        logger.warning("Could not resolve the voice model from the registry", error=str(exc))
    return resolve_voice_model_files()


def kokoro_model_available() -> bool:
    """Return whether both required Kokoro model files are installed."""
    return resolve_voice_files() is not None


def create_voice_engine(output: Callable[[], tuple[str | None, float]]) -> VoiceEngine:
    """Return the production voice engine; *output* supplies the device and volume on start."""
    from groundcontrol.system.paths import resolve_voice_worker_command

    return SubprocessVoiceEngine(
        command_resolver=resolve_voice_worker_command,
        model_resolver=resolve_voice_files,
        output=output,
    )
