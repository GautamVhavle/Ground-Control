"""Unit tests for the shared anti-aliased resampler."""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from unittest.mock import patch

import numpy as np
import pytest
from numpy.typing import NDArray

from groundcontrol.audio import _resample
from groundcontrol.audio import resample as exported_resample
from groundcontrol.audio._resample import _AV_MIN_SAMPLES, _resample_av, _resample_numpy, resample

pytestmark = pytest.mark.unit

_Backend = Callable[[NDArray[np.float32], int, int], NDArray[np.float32]]
_AMPLITUDE = 0.5


@pytest.fixture(autouse=True)
def _reset_warning_flag() -> Iterator[None]:
    _resample._av_warned = False
    yield
    _resample._av_warned = False


def _tone(freq: float, rate: int, seconds: float = 1.0) -> NDArray[np.float32]:
    t = np.arange(int(rate * seconds)) / rate
    return (_AMPLITUDE * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def _level_db(samples: NDArray[np.float32]) -> float:
    """RMS level relative to the tone amplitude, ignoring the filter edges."""
    trim = len(samples) // 10
    core = samples[trim:-trim].astype(np.float64)
    reference = _AMPLITUDE / np.sqrt(2)
    return float(20 * np.log10(np.sqrt(np.mean(core**2)) / reference + 1e-12))


_BACKENDS = [
    pytest.param(_resample_av, id="av"),
    pytest.param(_resample_numpy, id="numpy"),
]


class TestPublicApi:
    def test_exported_from_audio_package(self) -> None:
        assert exported_resample is resample

    def test_identity_when_rates_equal(self) -> None:
        audio = _tone(1000, 16_000)
        assert resample(audio, 16_000, 16_000) is audio

    def test_empty_input_returns_empty_float32(self) -> None:
        out = resample(np.zeros(0, dtype=np.float32), 48_000, 16_000)
        assert out.shape == (0,)
        assert out.dtype == np.float32

    @pytest.mark.parametrize(("src", "dst"), [(0, 16_000), (48_000, 0), (-1, 16_000)])
    def test_rejects_non_positive_rates(self, src: int, dst: int) -> None:
        with pytest.raises(ValueError, match="positive"):
            resample(_tone(1000, 16_000, 0.1), src, dst)

    def test_converts_non_float32_input(self) -> None:
        audio = _tone(1000, 48_000, 0.2).astype(np.float64)
        out = resample(audio, 48_000, 16_000)  # pyright: ignore[reportArgumentType]
        assert out.dtype == np.float32
        assert out.flags["C_CONTIGUOUS"]

    def test_short_input_skips_pyav(self) -> None:
        audio = _tone(1000, 48_000, 0.1)
        assert len(audio) < _AV_MIN_SAMPLES
        with patch.object(_resample, "_resample_av", side_effect=AssertionError("called")):
            assert len(resample(audio, 48_000, 16_000)) == 1600

    def test_long_input_uses_pyav(self) -> None:
        audio = _tone(1000, 48_000, 2.0)
        with patch.object(_resample, "_resample_av", wraps=_resample_av) as spy:
            resample(audio, 48_000, 16_000)
        spy.assert_called_once()

    def test_falls_back_to_numpy_when_pyav_missing(self) -> None:
        audio = _tone(1000, 48_000, 2.0)
        with patch.dict(sys.modules, {"av": None}):
            out = resample(audio, 48_000, 16_000)
        np.testing.assert_array_equal(out, _resample_numpy(audio, 48_000, 16_000))

    def test_falls_back_to_numpy_when_pyav_raises(self) -> None:
        audio = _tone(1000, 48_000, 2.0)
        with patch.object(_resample, "_resample_av", side_effect=RuntimeError("boom")):
            out = resample(audio, 48_000, 16_000)
        assert len(out) == 32_000
        assert _level_db(out) == pytest.approx(0.0, abs=1.0)

    def test_pyav_failure_is_logged_once(self) -> None:
        audio = _tone(1000, 48_000, 2.0)
        with (
            patch.object(_resample, "_resample_av", side_effect=RuntimeError("boom")),
            patch.object(_resample.logger, "warning") as warning,
        ):
            resample(audio, 48_000, 16_000)
            resample(audio, 48_000, 16_000)
        warning.assert_called_once()


class TestBackends:
    @pytest.mark.parametrize("backend", _BACKENDS)
    @pytest.mark.parametrize(
        ("src", "dst"),
        [(48_000, 16_000), (32_000, 16_000), (44_100, 16_000), (8_000, 16_000), (16_000, 48_000)],
    )
    def test_output_length_matches_ratio(self, backend: _Backend, src: int, dst: int) -> None:
        audio = _tone(1000, src)
        out = backend(audio, src, dst)
        assert abs(len(out) - len(audio) * dst / src) <= 1

    @pytest.mark.parametrize("backend", _BACKENDS)
    def test_output_is_contiguous_float32(self, backend: _Backend) -> None:
        out = backend(_tone(1000, 48_000), 48_000, 16_000)
        assert out.dtype == np.float32
        assert out.flags["C_CONTIGUOUS"]
        assert out.ndim == 1

    @pytest.mark.parametrize("backend", _BACKENDS)
    def test_passband_tone_keeps_amplitude(self, backend: _Backend) -> None:
        out = backend(_tone(1000, 48_000), 48_000, 16_000)
        assert _level_db(out) == pytest.approx(0.0, abs=1.0)

    @pytest.mark.parametrize("backend", _BACKENDS)
    def test_tone_below_target_nyquist_is_preserved(self, backend: _Backend) -> None:
        out = backend(_tone(7000, 48_000), 48_000, 16_000)
        assert _level_db(out) > -1.0

    @pytest.mark.parametrize("backend", _BACKENDS)
    @pytest.mark.parametrize("freq", [10_000, 12_000, 20_000])
    def test_tone_above_target_nyquist_is_attenuated(self, backend: _Backend, freq: int) -> None:
        # Linear interpolation folds these into the speech band at ~-1 to -5 dB.
        out = backend(_tone(freq, 48_000), 48_000, 16_000)
        assert _level_db(out) < -60.0

    @pytest.mark.parametrize("backend", _BACKENDS)
    def test_upsampling_preserves_tone(self, backend: _Backend) -> None:
        out = backend(_tone(1000, 8_000), 8_000, 16_000)
        assert len(out) == 16_000
        assert _level_db(out) == pytest.approx(0.0, abs=1.0)

    @pytest.mark.parametrize("backend", _BACKENDS)
    def test_non_integer_ratio_preserves_tone_and_attenuates_alias(self, backend: _Backend) -> None:
        passband = backend(_tone(1000, 44_100), 44_100, 16_000)
        stopband = backend(_tone(11_000, 44_100), 44_100, 16_000)
        assert len(passband) == 16_000
        assert _level_db(passband) == pytest.approx(0.0, abs=1.0)
        assert _level_db(stopband) < -60.0

    @pytest.mark.parametrize("backend", _BACKENDS)
    def test_output_is_phase_aligned_with_input(self, backend: _Backend) -> None:
        out = backend(_tone(500, 48_000), 48_000, 16_000)
        expected = _tone(500, 16_000)
        mid = slice(400, -400)
        np.testing.assert_allclose(out[mid], expected[mid], atol=1e-3)

    @pytest.mark.parametrize("backend", _BACKENDS)
    def test_single_sample_input_does_not_raise(self, backend: _Backend) -> None:
        out = backend(np.array([0.25], dtype=np.float32), 8_000, 16_000)
        assert out.dtype == np.float32

    def test_backends_agree_on_passband_signal(self) -> None:
        audio = _tone(1000, 48_000) + _tone(3000, 48_000)
        via_av = _resample_av(audio, 48_000, 16_000)
        via_numpy = _resample_numpy(audio, 48_000, 16_000)
        assert len(via_av) == len(via_numpy)
        mid = slice(400, -400)
        np.testing.assert_allclose(via_av[mid], via_numpy[mid], atol=1e-3)

    def test_numpy_path_handles_output_shorter_than_phase_count(self) -> None:
        out = _resample_numpy(_tone(1000, 44_100, 0.0005), 44_100, 16_000)
        assert len(out) == 8
