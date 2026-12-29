"""Unit tests for stored-weight dtype detection and compute-type selection."""

from __future__ import annotations

import io
import struct
from unittest.mock import MagicMock

import pytest

from groundcontrol.speech._quantization import read_stored_weight_dtype, select_compute_type

_DTYPE_IDS = {"float32": 0, "int8": 1, "float16": 4}


def _string(value: str) -> bytes:
    raw = value.encode() + b"\x00"
    return struct.pack("<H", len(raw)) + raw


def _model_bin(
    tensors: list[tuple[str, str, int]],
    *,
    version: int = 6,
) -> bytes:
    """Build a minimal CTranslate2 model.bin from ``(name, dtype, nbytes)`` tensors."""
    out = struct.pack("<I", version) + _string("TransformerSpec")
    out += struct.pack("<I", 1)  # spec revision
    out += struct.pack("<I", len(tensors))
    for name, dtype, nbytes in tensors:
        out += _string(name)
        out += struct.pack("<B", 2) + struct.pack("<II", 4, 4)
        out += struct.pack("<B", _DTYPE_IDS[dtype]) + struct.pack("<I", nbytes)
        out += b"\x00" * nbytes
    return out


def _dir_with(content: bytes) -> MagicMock:
    """Return a directory double whose ``model.bin`` yields *content*."""
    model_dir = MagicMock()
    model_dir.__truediv__.return_value.open.return_value = io.BytesIO(content)
    return model_dir


class TestReadStoredWeightDtype:
    def test_int8_weights_detected_from_largest_tensor(self) -> None:
        content = _model_bin(
            [("scale", "float32", 16), ("encoder/weight", "int8", 4096), ("bias", "float16", 64)]
        )
        assert read_stored_weight_dtype(_dir_with(content)) == "int8"

    def test_float16_weights_detected(self) -> None:
        content = _model_bin([("scale", "float32", 16), ("encoder/weight", "float16", 4096)])
        assert read_stored_weight_dtype(_dir_with(content)) == "float16"

    def test_older_binary_version_supported(self) -> None:
        content = _model_bin([("w", "int8", 128)], version=5)
        assert read_stored_weight_dtype(_dir_with(content)) == "int8"

    def test_unsupported_binary_version_returns_none(self) -> None:
        content = _model_bin([("w", "int8", 128)], version=99)
        assert read_stored_weight_dtype(_dir_with(content)) is None

    def test_lfs_pointer_returns_none(self) -> None:
        pointer = b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 1\n"
        assert read_stored_weight_dtype(_dir_with(pointer)) is None

    def test_truncated_file_returns_none(self) -> None:
        content = _model_bin([("w", "int8", 4096)])[:30]
        assert read_stored_weight_dtype(_dir_with(content)) is None

    def test_zero_variables_returns_none(self) -> None:
        assert read_stored_weight_dtype(_dir_with(_model_bin([]))) is None

    def test_implausible_variable_count_returns_none(self) -> None:
        content = struct.pack("<I", 6) + _string("Spec") + struct.pack("<I", 1)
        content += struct.pack("<I", 10_000_000)
        assert read_stored_weight_dtype(_dir_with(content)) is None

    def test_unknown_dtype_id_returns_none(self) -> None:
        content = _model_bin([("w", "int8", 8)])
        # Overwrite the dtype byte (immediately before the 4-byte size and 8 data bytes).
        index = len(content) - 8 - 4 - 1
        patched = content[:index] + b"\x7f" + content[index + 1 :]
        assert read_stored_weight_dtype(_dir_with(patched)) is None

    def test_missing_file_returns_none(self) -> None:
        model_dir = MagicMock()
        model_dir.__truediv__.return_value.open.side_effect = FileNotFoundError("model.bin")
        assert read_stored_weight_dtype(model_dir) is None


class TestSelectComputeType:
    @pytest.mark.parametrize(
        ("device", "stored", "expected"),
        [
            ("cpu", "int8", "int8"),
            ("cpu", "float16", "int8"),
            ("cpu", None, "int8"),
            ("cuda", "int8", "int8_float16"),
            ("cuda", "float16", "float16"),
            ("cuda", "float32", "float16"),
            ("cuda", None, "float16"),
        ],
    )
    def test_selection_matrix(self, device: str, stored: str | None, expected: str) -> None:
        assert select_compute_type(device, stored) == expected
