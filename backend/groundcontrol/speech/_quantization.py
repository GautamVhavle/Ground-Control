"""Compute-type selection based on how a CTranslate2 model's weights are stored.

A CTranslate2 ``model.bin`` records the dtype of every weight tensor.  Models
converted with ``--quantization int8_float16`` store the large matrices as int8,
which is why the bundled models are small and load without a conversion step.
Reading that dtype lets the engine pick the matching compute type instead of
guessing from a model name, so float16 models (user downloads, a re-downloaded
upstream snapshot) keep their original behaviour.
"""

from __future__ import annotations

import struct
from typing import TYPE_CHECKING, BinaryIO, Final

from loguru import logger

if TYPE_CHECKING:
    from pathlib import Path

MODEL_FILE_NAME: Final = "model.bin"

# Dtype ids written by ctranslate2.specs.model_spec (ModelSpec.save).
_DTYPE_NAMES: Final[dict[int, str]] = {
    0: "float32",
    1: "int8",
    2: "int16",
    3: "int32",
    4: "float16",
    5: "bfloat16",
}
# Binary format versions whose layout this reader understands.
_SUPPORTED_BINARY_VERSIONS: Final = frozenset({5, 6})
_MAX_VARIABLES: Final = 100_000

_U8: Final = struct.Struct("<B")
_U16: Final = struct.Struct("<H")
_U32: Final = struct.Struct("<I")


def _read_exact(fh: BinaryIO, size: int) -> bytes:
    data = fh.read(size)
    if len(data) != size:
        raise EOFError("truncated model.bin")
    return data


def _skip_string(fh: BinaryIO) -> None:
    (length,) = _U16.unpack(_read_exact(fh, _U16.size))
    fh.seek(length, 1)


def read_stored_weight_dtype(model_dir: Path) -> str | None:
    """Return the dtype of the largest weight tensor in ``model_dir/model.bin``.

    Only the tensor headers are read; the weight data is skipped with seeks.
    The largest tensor dominates the file, so it reflects the quantisation used
    for the model.

    Args:
        model_dir: Directory containing a CTranslate2 ``model.bin``.

    Returns:
        A dtype name such as ``"int8"`` or ``"float16"``, or ``None`` when the
        file is missing, is not a recognised CTranslate2 model (for example an
        unresolved Git LFS pointer) or cannot be parsed.
    """
    model_file = model_dir / MODEL_FILE_NAME
    try:
        with model_file.open("rb") as fh:
            (version,) = _U32.unpack(_read_exact(fh, _U32.size))
            if version not in _SUPPORTED_BINARY_VERSIONS:
                return None
            _skip_string(fh)  # spec name
            if version >= 5:
                fh.seek(_U32.size, 1)  # spec revision
            (count,) = _U32.unpack(_read_exact(fh, _U32.size))
            if count == 0 or count > _MAX_VARIABLES:
                return None

            largest_bytes = -1
            largest_dtype: int | None = None
            for _ in range(count):
                _skip_string(fh)
                (rank,) = _U8.unpack(_read_exact(fh, _U8.size))
                fh.seek(rank * _U32.size, 1)
                (dtype_id,) = _U8.unpack(_read_exact(fh, _U8.size))
                (nbytes,) = _U32.unpack(_read_exact(fh, _U32.size))
                if nbytes > largest_bytes:
                    largest_bytes = nbytes
                    largest_dtype = dtype_id
                fh.seek(nbytes, 1)
    except (OSError, EOFError, struct.error) as exc:
        logger.debug("Could not read model weight dtype", path=str(model_file), error=str(exc))
        return None

    return _DTYPE_NAMES.get(largest_dtype) if largest_dtype is not None else None


def select_compute_type(device: str, stored_dtype: str | None) -> str:
    """Pick the CTranslate2 compute type for *device* given the stored weight dtype.

    CPU always runs int8 (int8 weights load as-is, float16 weights are quantised
    on load).  CUDA runs ``int8_float16`` for int8-stored weights and ``float16``
    for everything else, including unknown formats.

    Args:
        device: Resolved device, ``"cpu"`` or ``"cuda"``.
        stored_dtype: Result of :func:`read_stored_weight_dtype`.

    Returns:
        The ``compute_type`` argument for ``faster_whisper.WhisperModel``.
    """
    if device != "cuda":
        return "int8"
    return "int8_float16" if stored_dtype == "int8" else "float16"
