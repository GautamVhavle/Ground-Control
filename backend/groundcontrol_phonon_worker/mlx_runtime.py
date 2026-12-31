"""Apple Silicon MLX runtime compatibility and packed-weight loading speedups.

Fermion's packed Phonon container stores 604M ternary encoder weights. The upstream
reader expands every record sequentially into temporary dense NumPy arrays, then discards
those arrays immediately for packed MLX loading. This adapter keeps the exact same record
decode and validation but reads the container once and decodes independent records in
parallel. It is enabled only for the Apple Silicon MLX path.
"""

from __future__ import annotations

import json
import os
import platform
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Final

import numpy as np

FORMAT: Final = "fermion-five-value-parakeet-v1"
MAX_WORKERS: Final = 8

# Byte-to-five-trit lookup avoids five integer divisions for every packed byte.
_TRIT_LOOKUP: Final[np.ndarray] = np.array(
    [[(value // (3**k)) % 3 for k in range(5)] for value in range(256)],
    dtype=np.uint8,
)


def _decode_five_value_raw(
    blob: bytes, shape: tuple[int, int]
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Decode one packed ternary matrix into the raw record expected by Fermion's MLX runtime."""
    rows, cols = shape
    row_bytes = (cols + 4) // 5
    packed = np.frombuffer(blob, dtype=np.uint8, count=rows * row_bytes).reshape(rows, row_bytes)
    codes = _TRIT_LOOKUP[packed].reshape(rows, row_bytes * 5)[:, :cols]
    nonzero = codes != 1
    count = int(np.count_nonzero(nonzero))
    offset = rows * row_bytes
    bit_bytes = (count + 7) // 8
    bits = np.unpackbits(
        np.frombuffer(blob[offset : offset + bit_bytes], dtype=np.uint8), bitorder="little"
    )[:count].astype(bool)
    offset += bit_bytes
    lo = np.frombuffer(blob[offset : offset + 2 * rows], dtype=np.float16).copy()
    hi = np.frombuffer(blob[offset + 2 * rows : offset + 4 * rows], dtype=np.float16).copy()
    if offset + 4 * rows != len(blob):
        raise ValueError("Malformed five-value record length")
    sign = codes.astype(np.int8)
    sign -= 1
    is_hi = np.zeros((rows, cols), dtype=bool)
    is_hi[nonzero] = bits
    return sign, is_hi, lo, hi


def read_container_packed(
    path: str | Path,
) -> tuple[dict[str, np.ndarray], list[dict[str, Any]], dict[str, dict[str, np.ndarray]]]:
    """Read a Fermion five-value container without materializing discarded dense weights.

    The return shape matches ``fermion_container.read_container(path, with_raw=True)``.
    Five-value placeholders are empty because the packed MLX loader replaces them with
    ``PackedFiveValueLinear`` records immediately after its name-map check.
    """
    from fermion._speech._engine_phonon2.fermion_container import _intn

    raw_data = Path(path).read_bytes()
    header_length = int.from_bytes(raw_data[:8], "little")
    header = json.loads(raw_data[8 : 8 + header_length])
    if header.get("format") != FORMAT:
        raise ValueError(f"Unsupported Fermion container format: {header.get('format')!r}")

    offset = 8 + header_length
    packed_jobs: list[tuple[dict[str, Any], bytes]] = []
    packed_tensors: dict[str, np.ndarray] = {}
    raw: dict[str, dict[str, np.ndarray]] = {}
    for entry in header["index"]:
        size = int(entry["b"])
        blob = raw_data[offset : offset + size]
        offset += size
        if len(blob) != size:
            raise ValueError("Truncated Fermion container record")
        kind = entry["k"]
        if kind == "five_value":
            packed_jobs.append((entry, blob))
        elif kind.startswith("int"):
            packed_tensors[f"{entry['n']}"] = _intn(blob, tuple(entry["shape"]), int(kind[3:]))
        elif kind == "fp16":
            packed_tensors[f"{entry['n']}"] = (
                np.frombuffer(blob, dtype=np.float16).reshape(tuple(entry["shape"])).copy()
            )
        else:
            raise ValueError(f"Unsupported Fermion record type: {kind!r}")
    if offset != len(raw_data):
        raise ValueError("Fermion container has trailing bytes")

    def decode(job: tuple[dict[str, Any], bytes]) -> tuple[str, tuple[np.ndarray, ...]]:
        entry, blob = job
        rows, cols = (int(entry["shape"][0]), int(entry["shape"][1]))
        return str(entry["n"]), _decode_five_value_raw(blob, (rows, cols))

    workers = min(MAX_WORKERS, os.cpu_count() or 1)
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="phonon-pack") as pool:
        decoded = list(pool.map(decode, packed_jobs))

    for name, (sign, is_hi, lo, hi) in decoded:
        raw[name] = {"sign": sign, "is_hi": is_hi, "lo": lo, "hi": hi}
        packed_tensors[f"{name}.weight"] = np.empty(0, dtype=np.float16)
    return packed_tensors, list(header["index"]), raw


def install_fast_packed_reader() -> bool:
    """Patch Fermion's container reader for the current worker process.

    Returns ``True`` when the Apple Silicon optimization is active. The patch is deliberately
    process-local and version-compatible with ``fermion-research==0.3.36``; a missing internal
    module simply leaves the upstream reader untouched.
    """
    if sys.platform != "darwin" or platform.machine().lower() not in ("arm64", "aarch64"):
        return False
    try:
        from fermion._speech._engine_phonon2 import load as load_engine

        # Fermion keeps these modules in a flat-name registry (``sys.modules["load_parakeet"]``),
        # so patch the exact instance returned by its loader rather than the package attribute.
        load_parakeet = load_engine("load_parakeet")
    except ImportError:
        return False
    if getattr(load_parakeet, "_groundcontrol_fast_reader", False):
        return True
    original = load_parakeet.read_container
    load_parakeet.read_container = _compatible_container_reader(original)
    vars(load_parakeet)["_groundcontrol_fast_reader"] = True
    return True


def _scalar_output(value: Any) -> Any:
    """Collapse a one-element MLX array to a scalar for Fermion's TDT host sync."""
    return value.reshape(()) if getattr(value, "shape", None) == (1,) else value


def install_fast_tdt_compat(speech: Any) -> bool:
    """Keep Fermion's compiled TDT loop compatible with current MLX shape rules.

    ``fast_decode._decode_fast`` stacks each block's token, timestamp, duration and
    time outputs before one host synchronization. Current MLX returns the first
    step's time while the remaining outputs are one-element arrays, which made the
    first Phonon-2.5 transcription fail with ``All arrays must have the same shape``.
    Normalizing only the scalar integer outputs preserves the compiled GPU step and
    its tokens, timings and latency.
    """
    model = getattr(speech, "model", None)
    step = getattr(model, "_fast_step", None)
    if step is None or getattr(step, "_groundcontrol_scalar_compat", False):
        return False

    def compatible_step(*args: Any) -> Any:
        outputs = step(*args)
        if not isinstance(outputs, tuple) or len(outputs) != 9:
            return outputs
        normalized = list(outputs)
        for index in (0, 1, 2, 3, 4, 7, 8):
            normalized[index] = _scalar_output(normalized[index])
        return tuple(normalized)

    vars(compatible_step)["_groundcontrol_scalar_compat"] = True
    vars(model)["_fast_step"] = compatible_step
    return True


def _compatible_container_reader(original: Any) -> Any:
    """Adapt Fermion 0.3's packed reader signature without changing dense reads."""

    def compatible_reader(
        path: str,
        *,
        with_raw: bool = False,
        five_value_dense: bool = True,
        threads: int | None = None,
    ) -> (
        tuple[dict[str, np.ndarray], list[dict[str, Any]], dict[str, dict[str, np.ndarray]]]
        | tuple[dict[str, np.ndarray], list[dict[str, Any]]]
    ):
        if not with_raw or five_value_dense:
            return original(
                path,
                with_raw=with_raw,
                five_value_dense=five_value_dense,
                threads=threads,
            )
        return read_container_packed(path)

    return compatible_reader
