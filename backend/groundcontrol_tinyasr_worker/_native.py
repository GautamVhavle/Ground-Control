"""Typed ctypes bindings for the pinned TinyASR Rust C API."""

from __future__ import annotations

import ctypes as ct
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np

if TYPE_CHECKING:
    from numpy.typing import NDArray

ENV_NATIVE_LIBRARY: Final = "GROUNDCONTROL_TINYASR_LIBRARY"
SUPPORTED_RUNTIME_VERSION: Final = 10
_ERROR_BUFFER_CHARS: Final = 512
_LANGUAGE_OUTPUT_CHARS: Final = 32
_MAX_LIBRARY_LANGUAGES: Final = 512


class TinyAsrNativeError(RuntimeError):
    """The TinyASR native runtime could not load or rejected an operation."""


def _library_filename() -> str:
    if sys.platform == "darwin":
        return "libtinyasr.dylib"
    if sys.platform == "win32":
        return "tinyasr.dll"
    return "libtinyasr.so"


def native_library_candidates() -> tuple[Path, ...]:
    """Return candidate native library paths in priority order."""
    filename = _library_filename()
    candidates: list[Path] = []
    override = os.environ.get(ENV_NATIVE_LIBRARY, "").strip()
    if override:
        candidates.append(Path(override).expanduser())
    meipass = getattr(sys, "_MEIPASS", None)
    if isinstance(meipass, str) and meipass:
        candidates.extend(
            (
                Path(meipass) / filename,
                Path(meipass) / "_internal" / filename,
            )
        )
    executable_dir = Path(sys.executable).resolve().parent
    candidates.extend(
        (
            executable_dir / filename,
            executable_dir / "_internal" / filename,
            executable_dir.parent / "Resources" / filename,
        )
    )
    repo_root = Path(__file__).resolve().parents[2]
    candidates.append(repo_root / "native" / "tinyasr" / "target" / "release" / filename)
    return tuple(candidates)


def find_native_library() -> Path | None:
    """Return the first existing TinyASR native library, or ``None``."""
    return next((path for path in native_library_candidates() if path.is_file()), None)


def resolve_native_library() -> Path:
    """Return the TinyASR native library or raise a clear build instruction."""
    library = find_native_library()
    if library is None:
        raise TinyAsrNativeError(
            "TinyASR native library was not found. Run scripts/macos/build-tinyasr.sh."
        )
    return library


def _decode_error(buffer: Any) -> str:
    raw = bytes(buffer.value)
    return raw.decode("utf-8", errors="replace") if raw else "unknown TinyASR error"


def _byte_pointer(data: bytes) -> tuple[Any, ct.c_void_p]:
    buffer = (ct.c_uint8 * len(data)).from_buffer_copy(data)
    return buffer, ct.cast(buffer, ct.c_void_p)


def _float_pointer(
    audio: NDArray[np.float32],
) -> tuple[NDArray[np.float32], ct.POINTER(ct.c_float)]:
    contiguous = np.ascontiguousarray(audio, dtype=np.float32)
    return contiguous, contiguous.ctypes.data_as(ct.POINTER(ct.c_float))


class TinyAsrNative:
    """Small typed wrapper over the exported TinyASR and tinylid C functions."""

    def __init__(self, library_path: Path | None = None) -> None:
        path = library_path or resolve_native_library()
        try:
            self._lib = ct.CDLL(str(path))
        except OSError as exc:
            raise TinyAsrNativeError(f"Could not load TinyASR native library: {exc}") from exc
        try:
            self._bind()
        except AttributeError as exc:
            raise TinyAsrNativeError(f"TinyASR native library is incompatible: {exc}") from exc
        version = int(self._lib.tinyasr_version())
        if version < SUPPORTED_RUNTIME_VERSION:
            raise TinyAsrNativeError(
                f"TinyASR runtime version {version} is older than required version "
                f"{SUPPORTED_RUNTIME_VERSION}"
            )
        self.version = version

    def _bind(self) -> None:
        lib = self._lib
        lib.tinyasr_version.argtypes = []
        lib.tinyasr_version.restype = ct.c_uint32
        lib.tinyasr_load_file.argtypes = [ct.c_char_p, ct.c_char_p, ct.c_void_p, ct.c_size_t]
        lib.tinyasr_load_file.restype = ct.c_void_p
        lib.tinyasr_set_para_file.argtypes = [ct.c_void_p, ct.c_char_p, ct.c_void_p, ct.c_size_t]
        lib.tinyasr_set_para_file.restype = ct.c_int
        lib.tinyasr_set_threads.argtypes = [ct.c_void_p, ct.c_uint32]
        lib.tinyasr_set_threads.restype = None
        lib.tinyasr_lang_count.argtypes = [ct.c_void_p]
        lib.tinyasr_lang_count.restype = ct.c_uint32
        lib.tinyasr_lang.argtypes = [ct.c_void_p, ct.c_uint32]
        lib.tinyasr_lang.restype = ct.c_char_p
        lib.tinyasr_file_new.argtypes = [
            ct.c_void_p,
            ct.c_char_p,
            ct.c_uint32,
            ct.c_void_p,
            ct.c_size_t,
        ]
        lib.tinyasr_file_new.restype = ct.c_void_p
        lib.tinyasr_file_push.argtypes = [ct.c_void_p, ct.POINTER(ct.c_float), ct.c_size_t]
        lib.tinyasr_file_push.restype = None
        lib.tinyasr_file_finish.argtypes = [ct.c_void_p]
        lib.tinyasr_file_finish.restype = None
        lib.tinyasr_file_next.argtypes = [ct.c_void_p]
        lib.tinyasr_file_next.restype = ct.c_char_p
        lib.tinyasr_file_lang.argtypes = [ct.c_void_p]
        lib.tinyasr_file_lang.restype = ct.c_char_p
        lib.tinyasr_file_free.argtypes = [ct.c_void_p]
        lib.tinyasr_file_free.restype = None
        lib.tinyasr_free.argtypes = [ct.c_void_p]
        lib.tinyasr_free.restype = None
        lib.tinylid_load.argtypes = [ct.c_void_p, ct.c_size_t]
        lib.tinylid_load.restype = ct.c_void_p
        lib.tinylid_free.argtypes = [ct.c_void_p]
        lib.tinylid_free.restype = None
        lib.tinylid_set_vad.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_size_t]
        lib.tinylid_set_vad.restype = ct.c_int32
        lib.tinylid_detect.argtypes = [
            ct.c_void_p,
            ct.POINTER(ct.c_float),
            ct.c_size_t,
            ct.c_char_p,
            ct.c_void_p,
            ct.c_size_t,
            ct.POINTER(ct.c_float),
        ]
        lib.tinylid_detect.restype = ct.c_int32

    def load_model(self, asr_path: Path, vad_path: Path) -> int:
        error = ct.create_string_buffer(_ERROR_BUFFER_CHARS)
        handle = self._lib.tinyasr_load_file(
            os.fsencode(str(asr_path)),
            os.fsencode(str(vad_path)),
            ct.cast(error, ct.c_void_p),
            len(error),
        )
        if not handle:
            raise TinyAsrNativeError(
                f"TinyASR could not load the speech pack: {_decode_error(error)}"
            )
        return int(handle)

    def set_para_file(self, model: int, para_path: Path) -> None:
        error = ct.create_string_buffer(_ERROR_BUFFER_CHARS)
        ok = self._lib.tinyasr_set_para_file(
            model,
            os.fsencode(str(para_path)),
            ct.cast(error, ct.c_void_p),
            len(error),
        )
        if ok != 1:
            raise TinyAsrNativeError(f"TinyASR could not load tinypar: {_decode_error(error)}")

    def set_threads(self, model: int, threads: int) -> None:
        self._lib.tinyasr_set_threads(model, max(0, int(threads)))

    def languages(self, model: int) -> tuple[str, ...]:
        count = min(int(self._lib.tinyasr_lang_count(model)), _MAX_LIBRARY_LANGUAGES)
        languages: list[str] = []
        for index in range(count):
            raw = self._lib.tinyasr_lang(model, index)
            if raw:
                languages.append(bytes(raw).decode("utf-8", errors="replace"))
        return tuple(languages)

    def file_new(self, model: int, language: str, beam: int = 4) -> int:
        error = ct.create_string_buffer(_ERROR_BUFFER_CHARS)
        handle = self._lib.tinyasr_file_new(
            model,
            language.encode("utf-8"),
            max(1, int(beam)),
            ct.cast(error, ct.c_void_p),
            len(error),
        )
        if not handle:
            raise TinyAsrNativeError(
                f"TinyASR rejected language {language!r}: {_decode_error(error)}"
            )
        return int(handle)

    def file_push(self, file_handle: int, audio: NDArray[np.float32]) -> None:
        if not len(audio):
            return
        contiguous, pointer = _float_pointer(audio)
        self._lib.tinyasr_file_push(file_handle, pointer, len(contiguous))

    def file_finish(self, file_handle: int) -> None:
        self._lib.tinyasr_file_finish(file_handle)

    def file_next(self, file_handle: int) -> list[dict[str, Any]] | None:
        raw = self._lib.tinyasr_file_next(file_handle)
        if not raw:
            return None
        try:
            parsed = json.loads(bytes(raw).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise TinyAsrNativeError(f"TinyASR returned malformed word data: {exc}") from exc
        if not isinstance(parsed, list) or not all(isinstance(item, dict) for item in parsed):
            raise TinyAsrNativeError("TinyASR returned an unexpected word payload")
        return parsed

    def file_language(self, file_handle: int) -> str | None:
        raw = self._lib.tinyasr_file_lang(file_handle)
        return bytes(raw).decode("utf-8", errors="replace") if raw else None

    def file_free(self, file_handle: int) -> None:
        self._lib.tinyasr_file_free(file_handle)

    def free_model(self, model: int) -> None:
        self._lib.tinyasr_free(model)

    def tinylid_load(self, data: bytes) -> int:
        if not data:
            raise TinyAsrNativeError("tinylid model is empty")
        buffer, pointer = _byte_pointer(data)
        handle = self._lib.tinylid_load(pointer, len(data))
        del buffer
        if not handle:
            raise TinyAsrNativeError("tinylid.bin is not a valid TinyASR language detector")
        return int(handle)

    def tinylid_set_vad(self, tinylid: int, vad_bytes: bytes) -> None:
        buffer, pointer = _byte_pointer(vad_bytes)
        result = self._lib.tinylid_set_vad(tinylid, pointer, len(vad_bytes))
        del buffer
        if result != 0:
            raise TinyAsrNativeError("tinylid could not use silero_vad.onnx")

    def tinylid_detect(
        self, tinylid: int, audio: NDArray[np.float32], candidates: str
    ) -> tuple[str | None, float]:
        contiguous, pointer = _float_pointer(audio)
        language = ct.create_string_buffer(_LANGUAGE_OUTPUT_CHARS)
        probability = ct.c_float(0.0)
        result = self._lib.tinylid_detect(
            tinylid,
            pointer,
            len(contiguous),
            candidates.encode("utf-8"),
            ct.cast(language, ct.c_void_p),
            len(language),
            ct.byref(probability),
        )
        if result != 1:
            return None, 0.0
        return language.value.decode("utf-8", errors="replace") or None, float(probability.value)

    def tinylid_free(self, tinylid: int) -> None:
        self._lib.tinylid_free(tinylid)
