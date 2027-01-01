"""Loaded TinyASR model and transcript adaptation for the framed speech worker."""

from __future__ import annotations

import contextlib
import gzip
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

import numpy as np

from groundcontrol.tinyasr_layout import TinyAsrFile, inspect_tinyasr_layout
from groundcontrol_tinyasr_worker._native import TinyAsrNative, TinyAsrNativeError

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from numpy.typing import NDArray

SAMPLE_RATE: Final = 16_000
AUTO_LANGUAGE_MIN_PROBABILITY: Final = 0.4
DEFAULT_BEAM: Final = 4
_PUSH_CHUNK_SAMPLES: Final = SAMPLE_RATE * 15
_MAX_PACK_BYTES: Final = 128 * 1024 * 1024
_MAX_TINYLID_BYTES: Final = 64 * 1024 * 1024
_MAX_VAD_BYTES: Final = 16 * 1024 * 1024
_MAX_TINYPAR_BYTES: Final = 32 * 1024 * 1024


@dataclass(frozen=True)
class Transcript:
    """Worker transcript shape matching the common WorkerServer contract."""

    text: str
    audio_seconds: float
    segments: tuple[dict[str, object], ...]
    words: tuple[dict[str, object], ...]
    truncated: bool = False
    language: str | None = None


def _extract_gzip(source: Path, destination: Path, max_bytes: int) -> None:
    written = 0
    try:
        with gzip.open(source, "rb") as reader, destination.open("wb") as writer:
            while True:
                chunk = reader.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise TinyAsrNativeError(
                        f"{source.name} expands beyond the {max_bytes // (1024 * 1024)} MB safety limit"
                    )
                writer.write(chunk)
    except (OSError, EOFError) as exc:
        raise TinyAsrNativeError(f"Could not unpack {source.name}: {exc}") from exc
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def _materialize(
    file: TinyAsrFile,
    temp_dir: Path,
    output_name: str,
    max_bytes: int,
) -> Path:
    if not file.compressed:
        return file.path
    destination = temp_dir / output_name
    _extract_gzip(file.path, destination, max_bytes)
    return destination


def _word_record(raw: dict[str, object]) -> dict[str, object] | None:
    text = str(raw.get("text", ""))
    if not text:
        return None
    start_value = raw.get("start")
    start = (
        float(start_value)
        if isinstance(start_value, (int, float)) and not isinstance(start_value, bool)
        else 0.0
    )
    end_value = raw.get("end")
    end = (
        float(end_value)
        if isinstance(end_value, (int, float)) and not isinstance(end_value, bool)
        else start
    )
    return {
        "text": text,
        "start": start,
        "end": max(start, end),
        "join": bool(raw.get("join", False)),
    }


def _join_words(words: Sequence[dict[str, object]]) -> str:
    text = ""
    for word in words:
        piece = str(word["text"])
        if not text or bool(word.get("join")):
            text += piece
        else:
            text += " " + piece
    return text


class TinyAsrSpeechModel:
    """One loaded TinyASR pack exposed through the common worker model interface."""

    supports_language = True

    def __init__(
        self,
        *,
        native: TinyAsrNative,
        model: int,
        tinylid: int | None,
        languages: tuple[str, ...],
        pack_stem: str,
        threads: int,
        has_paragraphs: bool,
    ) -> None:
        self._native = native
        self._model: int | None = model
        self._tinylid: int | None = tinylid
        self.languages = languages
        self.pack_stem = pack_stem
        self.threads = threads
        self.has_paragraphs = has_paragraphs

    @classmethod
    def load(
        cls,
        model_dir: Path,
        threads: int = 0,
        *,
        native_factory: Callable[[], TinyAsrNative] = TinyAsrNative,
    ) -> TinyAsrSpeechModel:
        """Validate, unpack into a temporary directory, load, and remove temporary files."""
        layout = inspect_tinyasr_layout(model_dir)
        native = native_factory()
        effective_threads = threads if threads > 0 else max(1, min(4, os.cpu_count() or 1))
        model_handle: int | None = None
        tinylid_handle: int | None = None
        has_paragraphs = False
        with tempfile.TemporaryDirectory(prefix="groundcontrol-tinyasr-") as temporary:
            temp_dir = Path(temporary)
            try:
                pack_path = _materialize(
                    layout.pack, temp_dir, f"{layout.pack_stem}.tzf", _MAX_PACK_BYTES
                )
                vad_path = _materialize(layout.vad, temp_dir, "silero_vad.onnx", _MAX_VAD_BYTES)
                para_path = (
                    _materialize(layout.tinypar, temp_dir, "tinypar.tpar", _MAX_TINYPAR_BYTES)
                    if layout.tinypar is not None
                    else None
                )
                tinylid_path = (
                    _materialize(layout.tinylid, temp_dir, "tinylid.bin", _MAX_TINYLID_BYTES)
                    if layout.tinylid is not None
                    else None
                )
                model_handle = native.load_model(pack_path, vad_path)
                native.set_threads(model_handle, effective_threads)
                if para_path is not None:
                    native.set_para_file(model_handle, para_path)
                    has_paragraphs = True
                languages = native.languages(model_handle)
                if not languages:
                    raise TinyAsrNativeError("TinyASR pack reports no recognition languages")
                if tinylid_path is not None:
                    tinylid_handle = native.tinylid_load(tinylid_path.read_bytes())
                    native.tinylid_set_vad(tinylid_handle, vad_path.read_bytes())
                return cls(
                    native=native,
                    model=model_handle,
                    tinylid=tinylid_handle,
                    languages=languages,
                    pack_stem=layout.pack_stem,
                    threads=effective_threads,
                    has_paragraphs=has_paragraphs,
                )
            except BaseException:
                if tinylid_handle is not None:
                    native.tinylid_free(tinylid_handle)
                if model_handle is not None:
                    native.free_model(model_handle)
                raise

    def describe(self) -> dict[str, object]:
        """Return runtime facts consumed by the worker load response."""
        return {
            "runtime": f"TinyASR {self._native.version} (Rust SIMD CPU)",
            "threads": self.threads,
            "languages": list(self.languages),
            "pack": self.pack_stem,
            "auto_language": self._tinylid is not None,
            "paragraphs": self.has_paragraphs,
        }

    def _model_handle(self) -> int:
        if self._model is None:
            raise TinyAsrNativeError("TinyASR model is closed")
        return self._model

    def _select_language(self, audio: NDArray[np.float32], language: str | None) -> str:
        requested = (language or "").strip()
        if requested and requested.lower() != "auto":
            return requested
        if self._tinylid is not None:
            detected, probability = self._native.tinylid_detect(
                self._tinylid, audio, ",".join(self.languages)
            )
            if detected and probability >= AUTO_LANGUAGE_MIN_PROBABILITY:
                return detected
        return self.languages[0]

    def _drain(self, file_handle: int) -> list[list[dict[str, object]]]:
        batches: list[list[dict[str, object]]] = []
        while True:
            raw_batch = self._native.file_next(file_handle)
            if raw_batch is None:
                return batches
            words = [record for item in raw_batch if (record := _word_record(item)) is not None]
            if words:
                batches.append(words)

    def transcribe_array_detailed(
        self,
        audio: NDArray[np.float32],
        *,
        language: str | None = None,
    ) -> Transcript:
        """Transcribe mono 16 kHz float audio using TinyASR's file pass."""
        samples = np.ascontiguousarray(audio, dtype=np.float32).reshape(-1)
        if samples.size == 0:
            return Transcript("", 0.0, (), (), language=self.languages[0])
        selected = self._select_language(samples, language)
        native = self._native
        file_handle = native.file_new(self._model_handle(), selected, DEFAULT_BEAM)
        batches: list[list[dict[str, object]]] = []
        actual_language = selected
        try:
            for start in range(0, samples.size, _PUSH_CHUNK_SAMPLES):
                native.file_push(file_handle, samples[start : start + _PUSH_CHUNK_SAMPLES])
                batches.extend(self._drain(file_handle))
            native.file_finish(file_handle)
            batches.extend(self._drain(file_handle))
            actual_language = native.file_language(file_handle) or selected
        finally:
            native.file_free(file_handle)

        flat_words = [word for batch in batches for word in batch]
        words = tuple(
            {"text": str(word["text"]), "start": word["start"], "end": word["end"]}
            for word in flat_words
        )
        segments = tuple(
            {
                "text": _join_words(batch),
                "start": batch[0]["start"],
                "end": batch[-1]["end"],
            }
            for batch in batches
            if batch
        )
        return Transcript(
            text=_join_words(flat_words),
            audio_seconds=samples.size / SAMPLE_RATE,
            segments=segments,
            words=words,
            truncated=False,
            language=actual_language,
        )

    def close(self) -> None:
        """Release native model memory deterministically."""
        tinylid, model = self._tinylid, self._model
        self._tinylid = None
        self._model = None
        if tinylid is not None:
            self._native.tinylid_free(tinylid)
        if model is not None:
            self._native.free_model(model)

    def __del__(self) -> None:
        with contextlib.suppress(Exception):
            self.close()
