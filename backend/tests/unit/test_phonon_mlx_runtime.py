"""Unit tests for the Apple Silicon packed Phonon container reader."""

from __future__ import annotations

import numpy as np
import pytest

from groundcontrol_phonon_worker import mlx_runtime
from groundcontrol_phonon_worker.mlx_runtime import _decode_five_value_raw


def _encode_tiny_five_value(
    signs: np.ndarray, is_hi: np.ndarray, lo: np.ndarray, hi: np.ndarray
) -> bytes:
    """Encode a five-column ternary matrix in Fermion's packed record layout."""
    _rows, cols = signs.shape
    assert cols == 5
    codes = signs.astype(np.int16) + 1
    packed = sum(codes[:, k].astype(np.uint8) * (3**k) for k in range(5))
    nonzero = codes.reshape(-1) != 1
    bits = np.packbits(is_hi.reshape(-1)[nonzero].astype(np.uint8), bitorder="little").tobytes()
    return (
        packed.tobytes() + bits + lo.astype(np.float16).tobytes() + hi.astype(np.float16).tobytes()
    )


def test_decodes_five_value_record_exactly() -> None:
    signs = np.array([[-1, 0, 1, 0, -1], [1, 1, 0, 0, 1]], dtype=np.int8)
    is_hi = np.array([[True, False, False, True, True], [False, True, False, True, False]])
    is_hi[signs == 0] = False
    lo = np.array([0.25, 0.5], dtype=np.float16)
    hi = np.array([1.5, 2.0], dtype=np.float16)
    blob = _encode_tiny_five_value(signs, is_hi, lo, hi)

    decoded_sign, decoded_hi, decoded_lo, decoded_hi_value = _decode_five_value_raw(blob, (2, 5))

    np.testing.assert_array_equal(decoded_sign, signs)
    np.testing.assert_array_equal(decoded_hi, is_hi)
    np.testing.assert_array_equal(decoded_lo, lo)
    np.testing.assert_array_equal(decoded_hi_value, hi)


def test_rejects_trailing_bytes_in_record() -> None:
    signs = np.zeros((1, 5), dtype=np.int8)
    zeros = np.zeros((1, 5), dtype=bool)
    lo = np.array([0.0], dtype=np.float16)
    hi = np.array([0.0], dtype=np.float16)
    blob = _encode_tiny_five_value(signs, zeros, lo, hi) + b"x"

    with pytest.raises(ValueError, match="record length"):
        _decode_five_value_raw(blob, (1, 5))


def test_reader_adapter_uses_packed_fast_path_and_preserves_dense_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    def original(
        path: str,
        *,
        with_raw: bool = False,
        five_value_dense: bool = True,
        threads: int | None = None,
    ) -> object:
        calls.append(
            {
                "path": path,
                "with_raw": with_raw,
                "five_value_dense": five_value_dense,
                "threads": threads,
            }
        )
        return "upstream"

    reader = mlx_runtime._compatible_container_reader(original)
    monkeypatch.setattr(mlx_runtime, "read_container_packed", lambda path: f"packed:{path}")

    assert reader("weights.fermion", with_raw=True, five_value_dense=False, threads=4) == (
        "packed:weights.fermion"
    )
    assert reader("weights.fermion", with_raw=True, five_value_dense=True, threads=4) == (
        "upstream"
    )
    assert calls == [
        {
            "path": "weights.fermion",
            "with_raw": True,
            "five_value_dense": True,
            "threads": 4,
        }
    ]


class _FakeScalarArray:
    def __init__(self, shape: tuple[int, ...], value: int) -> None:
        self.shape = shape
        self.value = value

    def reshape(self, shape: tuple[int, ...]) -> tuple[str, tuple[int, ...], int]:
        return ("reshaped", shape, self.value)


def test_tdt_compat_normalizes_one_element_integer_outputs_once() -> None:
    class Model:
        def __init__(self) -> None:
            self.calls = 0

        def _fast_step(self, *args: object) -> tuple[object, ...]:
            self.calls += 1
            return (
                "tok",
                _FakeScalarArray((), 0),
                _FakeScalarArray((1,), 1),
                _FakeScalarArray((1,), 1),
                _FakeScalarArray((1,), 2),
                "hidden",
                "cell",
                _FakeScalarArray((1,), 0),
                _FakeScalarArray((1,), 1),
            )

    class Speech:
        def __init__(self) -> None:
            self.model = Model()

    speech = Speech()

    assert mlx_runtime.install_fast_tdt_compat(speech) is True
    assert mlx_runtime.install_fast_tdt_compat(speech) is False
    first = speech.model._fast_step("args")
    assert first[0] == "tok"
    assert isinstance(first[1], _FakeScalarArray) and first[1].shape == ()
    assert first[2:5] == (("reshaped", (), 1), ("reshaped", (), 1), ("reshaped", (), 2))
    assert first[5:7] == ("hidden", "cell")
    assert first[7:9] == (("reshaped", (), 0), ("reshaped", (), 1))
    assert speech.model.calls == 1


def test_tdt_compat_ignores_non_phonon_speech() -> None:
    assert mlx_runtime.install_fast_tdt_compat(object()) is False
