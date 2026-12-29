"""Shared anti-aliased mono sample-rate conversion.

Long inputs use PyAV (libswresample, already bundled for faster-whisper); short
inputs and any PyAV failure use a pure-numpy windowed-sinc polyphase filter.
PyAV has a fixed ~3 ms setup cost per call, which numpy beats below ~1 s of audio.

Calls are stateless: the filter sees zeros beyond the ends of *audio*, so the
first and last ~26 * max(1, src/dst) source samples of each call are distorted
(76 at 48 kHz -> 16 kHz).  Callers resampling a stream in chunks should overlap
consecutive chunks by at least 2x that and discard the overlapped output.
"""

from __future__ import annotations

import math
import threading
from functools import lru_cache
from typing import TYPE_CHECKING, Final

from loguru import logger

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

_AV_MIN_SAMPLES: Final = 48_000  # below this the numpy path is faster than PyAV setup
_CUTOFF: Final = 0.95  # fraction of the lower Nyquist kept in the passband
_ZERO_CROSSINGS: Final = 24  # per side, at the cutoff frequency
_KAISER_BETA: Final = 8.0
_CHUNK_ROWS: Final = 8192  # output samples per gather, bounds temporary memory

_av_warned = False
_av_warn_lock = threading.Lock()


def resample(audio: NDArray[np.float32], src_rate: int, dst_rate: int) -> NDArray[np.float32]:
    """Resample mono float32 *audio* from *src_rate* to *dst_rate* with anti-aliasing.

    Args:
        audio: 1-D float32 samples.
        src_rate: Sample rate of *audio* in Hz.
        dst_rate: Desired sample rate in Hz.

    Returns:
        A contiguous float32 array of about ``len(audio) * dst_rate / src_rate``
        samples.  *audio* itself is returned unchanged when the rates match.

    Raises:
        ValueError: If either rate is not positive.
    """
    import numpy as np

    if src_rate <= 0 or dst_rate <= 0:
        raise ValueError(f"Sample rates must be positive, got {src_rate} -> {dst_rate}")
    if src_rate == dst_rate:
        return audio
    if len(audio) == 0:
        return np.zeros(0, dtype=np.float32)

    samples = np.ascontiguousarray(audio, dtype=np.float32)
    if len(samples) >= _AV_MIN_SAMPLES:
        try:
            return _resample_av(samples, src_rate, dst_rate)
        except Exception as exc:  # any PyAV failure must fall back
            _warn_av_unavailable(exc)
    return _resample_numpy(samples, src_rate, dst_rate)


def _warn_av_unavailable(exc: BaseException) -> None:
    """Log the PyAV failure once per process."""
    global _av_warned
    with _av_warn_lock:
        if _av_warned:
            return
        _av_warned = True
    logger.warning("PyAV resampler unavailable, using numpy fallback", error=repr(exc))


def _resample_av(audio: NDArray[np.float32], src_rate: int, dst_rate: int) -> NDArray[np.float32]:
    """Resample with libswresample via PyAV."""
    import av
    import numpy as np

    resampler = av.AudioResampler(format="flt", layout="mono", rate=dst_rate)
    frame = av.AudioFrame.from_ndarray(audio.reshape(1, -1), format="flt", layout="mono")
    frame.sample_rate = src_rate
    # Sending None flushes the filter tail, otherwise the last samples are lost.
    frames = [*resampler.resample(frame), *resampler.resample(None)]
    if not frames:
        return np.zeros(0, dtype=np.float32)
    parts = [f.to_ndarray().reshape(-1) for f in frames]
    return np.ascontiguousarray(np.concatenate(parts), dtype=np.float32)


@lru_cache(maxsize=8)
def _filter_bank(up: int, down: int) -> tuple[NDArray[np.float32], int]:
    """Return ``(bank, half)``: one Kaiser-windowed sinc FIR per output phase.

    ``bank[p]`` has ``2 * half`` taps applied to source samples
    ``b - half + 1 .. b + half`` for an output at source position ``b + p / up``.
    """
    import numpy as np

    cutoff = _CUTOFF * min(1.0, up / down)  # relative to the source Nyquist
    half = math.ceil(_ZERO_CROSSINGS / cutoff)
    offsets = np.arange(-half + 1, half + 1, dtype=np.float64)
    frac = np.arange(up, dtype=np.float64)[:, None] / up
    t = offsets[None, :] - frac
    window = np.i0(_KAISER_BETA * np.sqrt(np.clip(1.0 - (t / half) ** 2, 0.0, None)))
    bank = cutoff * np.sinc(cutoff * t) * window / np.i0(_KAISER_BETA)
    bank /= bank.sum(axis=1, keepdims=True)  # unit DC gain for every phase
    return bank.astype(np.float32), half


def _resample_numpy(
    audio: NDArray[np.float32], src_rate: int, dst_rate: int
) -> NDArray[np.float32]:
    """Rational polyphase resampler using a windowed-sinc low-pass (pure numpy)."""
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view

    divisor = math.gcd(src_rate, dst_rate)
    up, down = dst_rate // divisor, src_rate // divisor
    bank, half = _filter_bank(up, down)

    n_out = -(-len(audio) * up // down)
    padded = np.concatenate([np.zeros(half - 1, np.float32), audio, np.zeros(half + 1, np.float32)])
    windows = sliding_window_view(padded, 2 * half)
    out = np.empty(n_out, dtype=np.float32)

    # Output n sits at source position n * down / up: phase (n * down) % up.
    first_of_phase = pow(down, -1, up) if up > 1 else 0
    for phase in range(up):
        n_first = (phase * first_of_phase) % up
        for start in range(n_first, n_out, up * _CHUNK_ROWS):
            n = np.arange(start, min(start + up * _CHUNK_ROWS, n_out), up)
            out[n] = windows[(n * down) // up] @ bank[phase]
    return out
