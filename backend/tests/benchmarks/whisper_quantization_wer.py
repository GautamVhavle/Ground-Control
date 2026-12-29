"""Compare Whisper weight variants on fixed clips (WER, load time, real-time factor).

Not collected by pytest (no ``test_`` prefix) because it needs real model weights.
Run it from ``backend/``::

    python tests/benchmarks/whisper_quantization_wer.py --old-root <float16 models> \\
        --new-root <int8 models> --clips-dir <dir with NAME.wav + NAME.txt>

Each root holds one sub-directory per model size (``tiny``, ``base``, ``small``).
Without ``--clips-dir`` the clips are synthesised with the Windows SAPI voices into a
temporary directory (synthetic speech, not a substitute for recorded dictation).
Compute types follow the engine: CPU ``int8``; CUDA ``float16`` for float16-stored
weights and ``int8_float16`` for int8-stored weights.
"""

from __future__ import annotations

import argparse
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np

from groundcontrol.speech._quantization import read_stored_weight_dtype, select_compute_type
from groundcontrol.speech._whisper import _CPU_BEAM_SIZE, _CUDA_BEAM_SIZE
from groundcontrol.system._cuda_dll import register_cuda_dll_dirs

if TYPE_CHECKING:
    from collections.abc import Sequence

    from numpy.typing import NDArray

SAMPLE_RATE: Final = 16_000
LOAD_REPEATS: Final = 3
NOISE_SEED: Final = 20260930
MAX_AVG_WER_REGRESSION: Final = 0.02
MAX_CLIP_WER_REGRESSION: Final = 0.25

# Reference sentences are written without digits or punctuation so normalisation stays trivial.
SYNTH_SENTENCES: Final[tuple[str, ...]] = (
    "please schedule the project review for next tuesday morning",
    "the quick brown fox jumps over the lazy dog near the river",
    "remind me to call the dentist and pick up the groceries after work",
    "our quarterly results exceeded expectations in every region",
    "could you send me the latest version of the design document",
    "the weather forecast predicts heavy rain throughout the weekend",
    "open the settings panel and enable the dark appearance option",
    "she sells seashells by the seashore every summer afternoon",
    "the committee approved the budget after a lengthy discussion",
    "turn left at the next intersection and continue for two miles",
    "I would like to order a large coffee with milk and no sugar",
    "the software update fixes several security vulnerabilities and improves performance",
)
_SYNTH_SCRIPT: Final = r"""
Add-Type -AssemblyName System.Speech
$out = $args[0]
$lines = Get-Content -LiteralPath (Join-Path $out 'sentences.txt') -Encoding UTF8
$voices = @('Microsoft David Desktop', 'Microsoft Zira Desktop')
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
    16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
    [System.Speech.AudioFormat.AudioChannel]::Mono)
for ($i = 0; $i -lt $lines.Count; $i++) {
    $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $s.SelectVoice($voices[$i % $voices.Count])
    $s.Rate = @(0, 1, -1)[$i % 3]
    $name = 'clip{0:D2}' -f $i
    $s.SetOutputToWaveFile((Join-Path $out ($name + '.wav')), $fmt)
    $s.Speak($lines[$i])
    $s.Dispose()
    Set-Content -LiteralPath (Join-Path $out ($name + '.txt')) -Value $lines[$i] -Encoding UTF8
}
"""


@dataclass(frozen=True)
class Clip:
    """One benchmark clip: mono 16 kHz float32 audio and its reference transcript."""

    name: str
    audio: NDArray[np.float32]
    reference: str

    @property
    def seconds(self) -> float:
        """Clip duration in seconds."""
        return len(self.audio) / SAMPLE_RATE


@dataclass(frozen=True)
class VariantResult:
    """Metrics for one weight variant on one device."""

    errors_per_clip: list[tuple[int, int]]
    load_seconds: float
    rtf: float

    @property
    def wer(self) -> float:
        """Corpus-level word error rate."""
        errors = sum(e for e, _ in self.errors_per_clip)
        words = sum(n for _, n in self.errors_per_clip)
        return errors / words if words else 0.0


def normalise(text: str) -> list[str]:
    """Lower-case *text*, strip punctuation and split into words."""
    return re.sub(r"[^a-z0-9' ]+", " ", text.lower().replace("-", " ")).split()


def word_errors(reference: Sequence[str], hypothesis: Sequence[str]) -> int:
    """Return the word-level Levenshtein distance between two word lists."""
    previous = list(range(len(hypothesis) + 1))
    for i, ref_word in enumerate(reference, start=1):
        current = [i]
        for j, hyp_word in enumerate(hypothesis, start=1):
            cost = 0 if ref_word == hyp_word else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost))
        previous = current
    return previous[-1]


def word_error_rate(references: Sequence[str], hypotheses: Sequence[str]) -> float:
    """Return the corpus-level WER of *hypotheses* against *references*."""
    errors = 0
    words = 0
    for reference, hypothesis in zip(references, hypotheses, strict=True):
        ref_words = normalise(reference)
        errors += word_errors(ref_words, normalise(hypothesis))
        words += len(ref_words)
    return errors / words if words else 0.0


def load_wav(path: Path) -> NDArray[np.float32]:
    """Read a 16-bit mono 16 kHz WAV file as float32 in ``[-1, 1]``."""
    with wave.open(str(path), "rb") as wav:
        if wav.getframerate() != SAMPLE_RATE or wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            raise ValueError(f"{path.name}: expected 16-bit mono {SAMPLE_RATE} Hz WAV")
        raw = wav.readframes(wav.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def add_noise(audio: NDArray[np.float32], snr_db: float, seed: int) -> NDArray[np.float32]:
    """Return *audio* plus seeded white noise at *snr_db* dB signal-to-noise ratio."""
    rng = np.random.default_rng(seed)
    signal_power = float(np.mean(audio**2))
    noise_power = signal_power / (10 ** (snr_db / 10))
    noise = rng.normal(0.0, np.sqrt(noise_power), size=audio.shape).astype(np.float32)
    return np.clip(audio + noise, -1.0, 1.0).astype(np.float32)


def synthesise_clips(out_dir: Path) -> None:
    """Write ``clipNN.wav`` / ``clipNN.txt`` pairs using the Windows SAPI voices."""
    if sys.platform != "win32":
        raise RuntimeError("Clip synthesis needs Windows SAPI; pass --clips-dir instead")
    (out_dir / "sentences.txt").write_text("\n".join(SYNTH_SENTENCES), encoding="utf-8")
    script = out_dir / "synthesise.ps1"
    script.write_text(_SYNTH_SCRIPT, encoding="utf-8")
    subprocess.run(  # noqa: S603  # fixed arguments, no user-controlled input
        [
            shutil.which("powershell") or "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            str(out_dir),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def load_clips(clips_dir: Path) -> list[Clip]:
    """Load every ``NAME.wav`` with a matching ``NAME.txt`` reference from *clips_dir*."""
    clips = [
        Clip(wav.stem, load_wav(wav), wav.with_suffix(".txt").read_text(encoding="utf-8").strip())
        for wav in sorted(clips_dir.glob("*.wav"))
        if wav.with_suffix(".txt").exists()
    ]
    if not clips:
        raise FileNotFoundError(f"No NAME.wav + NAME.txt pairs found in {clips_dir}")
    return clips


def _run_variant(
    model_dir: Path, device: str, clips: Sequence[Clip], whisper_model: Any
) -> VariantResult:
    compute_type = select_compute_type(device, read_stored_weight_dtype(model_dir))
    beam_size = _CUDA_BEAM_SIZE if device == "cuda" else _CPU_BEAM_SIZE

    load_times: list[float] = []
    model: Any = None
    for _ in range(LOAD_REPEATS):
        model = None
        start = time.perf_counter()
        model = whisper_model(str(model_dir), device=device, compute_type=compute_type)
        load_times.append(time.perf_counter() - start)

    silence = np.zeros(SAMPLE_RATE, dtype=np.float32)
    list(model.transcribe(silence, language="en", beam_size=1, without_timestamps=True)[0])

    errors_per_clip: list[tuple[int, int]] = []
    decode_seconds = 0.0
    audio_seconds = 0.0
    for clip in clips:
        start = time.perf_counter()
        segments, _ = model.transcribe(clip.audio, language="en", beam_size=beam_size)
        text = " ".join(segment.text for segment in segments)
        decode_seconds += time.perf_counter() - start
        audio_seconds += clip.seconds
        ref_words = normalise(clip.reference)
        errors_per_clip.append((word_errors(ref_words, normalise(text)), len(ref_words)))

    print(
        f"    {model_dir.parent.name}/{model_dir.name} {device} {compute_type}: "
        f"load median {statistics.median(load_times):.2f}s",
        flush=True,
    )
    return VariantResult(
        errors_per_clip, statistics.median(load_times), decode_seconds / audio_seconds
    )


def _verdict(old: VariantResult, new: VariantResult) -> list[str]:
    """Return regression messages when *new* is clearly worse than *old*."""
    problems: list[str] = []
    if new.wer - old.wer > MAX_AVG_WER_REGRESSION:
        problems.append(f"average WER +{(new.wer - old.wer) * 100:.1f} points")
    for index, ((old_err, words), (new_err, _)) in enumerate(
        zip(old.errors_per_clip, new.errors_per_clip, strict=True)
    ):
        if words and (new_err - old_err) / words > MAX_CLIP_WER_REGRESSION:
            problems.append(f"clip {index}: {old_err} -> {new_err} errors of {words} words")
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    """Run the comparison and print one table; exit status 1 on a regression."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", maxsplit=1)[0])
    parser.add_argument("--old-root", type=Path, required=True)
    parser.add_argument("--new-root", type=Path, required=True)
    parser.add_argument("--clips-dir", type=Path)
    parser.add_argument("--sizes", nargs="+", default=["tiny", "base", "small"])
    parser.add_argument("--devices", nargs="+", default=["cpu", "cuda"])
    parser.add_argument("--noise-snr-db", type=float, default=10.0)
    args = parser.parse_args(argv)

    register_cuda_dll_dirs()
    from faster_whisper import WhisperModel

    with tempfile.TemporaryDirectory(prefix="sf-wer-") as tmp:
        clips_dir: Path = args.clips_dir or Path(tmp)
        if args.clips_dir is None:
            synthesise_clips(clips_dir)
        clean = load_clips(clips_dir)

    noisy = [
        Clip(c.name + "+noise", add_noise(c.audio, args.noise_snr_db, NOISE_SEED + i), c.reference)
        for i, c in enumerate(clean)
    ]
    sets = {"clean": clean, f"noisy({args.noise_snr_db:g}dB)": noisy}
    print(f"{len(clean)} clips, {sum(c.seconds for c in clean):.1f}s of audio per set")

    rows: list[str] = []
    failures: list[str] = []
    for size in args.sizes:
        for device in args.devices:
            for set_name, clips in sets.items():
                old = _run_variant(args.old_root / size, device, clips, WhisperModel)
                new = _run_variant(args.new_root / size, device, clips, WhisperModel)
                rows.append(
                    f"| {size} | {device} | {set_name} | {old.wer * 100:.1f} | {new.wer * 100:.1f} "
                    f"| {(new.wer - old.wer) * 100:+.1f} | {old.load_seconds:.2f} "
                    f"| {new.load_seconds:.2f} | {old.rtf:.3f} | {new.rtf:.3f} |"
                )
                failures.extend(f"{size}/{device}/{set_name}: {p}" for p in _verdict(old, new))

    print(
        "\n| size | device | set | WER old % | WER new % | delta | load old s | load new s "
        "| RTF old | RTF new |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|")
    print("\n".join(rows))
    if failures:
        print("\nREGRESSIONS:\n" + "\n".join(failures))
        return 1
    print("\nNo regression above the thresholds.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
