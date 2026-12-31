"""Data-driven registry of model runtimes supported by Ground Control."""

from __future__ import annotations

import importlib.util
import platform
import sys
from dataclasses import dataclass

from groundcontrol.models._types import (
    ENGINE_CORRECTION,
    ENGINE_PHONON,
    ENGINE_VOICE,
    ENGINE_WHISPER,
    ModelType,
)

ENGINE_LLAMA_CPP = "llama_cpp"


@dataclass(frozen=True)
class EngineInfo:
    """Capabilities and import contract for one local inference runtime."""

    id: str
    name: str
    runtime: str
    description: str
    model_types: tuple[str, ...]
    formats: tuple[str, ...]
    source_kind: str
    importable: bool = True
    downloadable: bool = True
    requires_worker: str | None = None
    available: bool = True


_ENGINE_DEFINITIONS: tuple[EngineInfo, ...] = (
    EngineInfo(
        id=ENGINE_PHONON,
        name="Phonon",
        runtime="MLX on Apple Silicon, CPU elsewhere",
        description=(
            "Fermion Research Phonon models for fast, local speech recognition across "
            "Phonon 2, 2.5, Nano and Phonon-1 profiles."
        ),
        model_types=(ModelType.PHONON.value,),
        formats=(
            (
                "Phonon 2 or 2.5: config.json, model.fermion, packed_manifest.json | "
                "Nano: phonon_nano.fmn, tokenizer.model | "
                "Phonon-1: config.json, packed_manifest.json, model*.safetensors"
            ),
        ),
        source_kind="directory",
        requires_worker="phonon",
    ),
    EngineInfo(
        id=ENGINE_WHISPER,
        name="Whisper",
        runtime="faster-whisper / CTranslate2",
        description=(
            "Multilingual speech recognition from a local CTranslate2 model directory. "
            "Useful for languages beyond Phonon's English-only models."
        ),
        model_types=(ModelType.WHISPER.value,),
        formats=("CTranslate2 directory: model.bin and config.json",),
        source_kind="directory",
        requires_worker=None,
    ),
    EngineInfo(
        id=ENGINE_CORRECTION,
        name="Local Polish",
        runtime="MLX through the Phonon worker, or llama.cpp",
        description=(
            "Small instruction models that clean grammar and rewrite tone on this Mac. "
            "Imported MLX directories use config.json and safetensors weights."
        ),
        model_types=(ModelType.CORRECTION.value,),
        formats=("MLX directory: config.json and model.safetensors",),
        source_kind="directory",
        requires_worker="phonon",
    ),
    EngineInfo(
        id=ENGINE_LLAMA_CPP,
        name="llama.cpp",
        runtime="llama.cpp GGUF",
        description=(
            "General local language models for Ask AI and transformations. "
            "GGUF files are linked in place and never copied into the app."
        ),
        model_types=(ModelType.GGUF.value,),
        formats=("GGUF file: *.gguf with valid GGUF header",),
        source_kind="file",
        requires_worker=None,
    ),
    EngineInfo(
        id=ENGINE_VOICE,
        name="Voice",
        runtime="Kokoro ONNX through the isolated voice worker",
        description=("Text-to-speech packs with an ONNX model and compatible Kokoro voices file."),
        model_types=(ModelType.VOICE.value,),
        formats=("Kokoro directory: model_q8f16.onnx and voices-v1.0.bin",),
        source_kind="directory",
        requires_worker="voice",
    ),
)


def _runtime_available(spec: EngineInfo) -> bool:
    """Return whether the runtime required by *spec* is present in this install."""
    try:
        if spec.id == ENGINE_PHONON:
            from groundcontrol.system.paths import resolve_phonon_worker_command

            return resolve_phonon_worker_command() is not None
        if spec.id == ENGINE_WHISPER:
            return importlib.util.find_spec("faster_whisper") is not None
        if spec.id == ENGINE_CORRECTION:
            if sys.platform == "darwin" and platform.machine().lower() in {"arm64", "aarch64"}:
                from groundcontrol.system.paths import resolve_phonon_worker_command

                return resolve_phonon_worker_command() is not None
            return importlib.util.find_spec("llama_cpp") is not None
        if spec.id == ENGINE_LLAMA_CPP:
            return importlib.util.find_spec("llama_cpp") is not None
        if spec.id == ENGINE_VOICE:
            from groundcontrol.system.paths import resolve_voice_worker_command

            return resolve_voice_worker_command() is not None
    except Exception:
        return False
    return False


def list_engines() -> list[EngineInfo]:
    """Return all built-in engines with current runtime availability."""
    return [
        EngineInfo(
            id=spec.id,
            name=spec.name,
            runtime=spec.runtime,
            description=spec.description,
            model_types=spec.model_types,
            formats=spec.formats,
            source_kind=spec.source_kind,
            importable=spec.importable,
            downloadable=spec.downloadable,
            requires_worker=spec.requires_worker,
            available=_runtime_available(spec),
        )
        for spec in _ENGINE_DEFINITIONS
    ]


def get_engine(engine_id: str) -> EngineInfo | None:
    """Return one engine by id, or ``None``."""
    return next((engine for engine in list_engines() if engine.id == engine_id), None)
