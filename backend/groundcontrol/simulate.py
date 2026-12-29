"""Offline end-to-end dictation simulator.

This CLI exercises the same VAD → speech engine → optional LLM → clipboard path as the
desktop app, but takes its audio from a file instead of opening the microphone. On macOS
``--text`` synthesizes a private voice sample to a temporary file with ``say``; nothing is
played through the speakers. Use ``--paste`` to exercise the real focused-app paste path.

Examples::

    python -m groundcontrol.simulate --text "Quarterly report due Friday" --polish
    python -m groundcontrol.simulate --wav sample.wav --paste --json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final

import numpy as np
from loguru import logger

from groundcontrol.audio._types import AudioBuffer
from groundcontrol.config import load_settings_from_db, override_settings
from groundcontrol.models import DEFAULT_SPEECH_MODEL_ID
from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline
from groundcontrol.speech import SpeechError, get_speech_engine
from groundcontrol.system.paths import resolve_db_path
from groundcontrol.vad import effective_vad_threshold, get_vad

_DEFAULT_TEXT: Final = "Please send the quarterly report to the team before Friday afternoon."
_SAY: Final = "/usr/bin/say"
_AFCONVERT: Final = "/usr/bin/afconvert"


@dataclass(frozen=True)
class SimulationReport:
    """Measured result from one offline dictation run."""

    text: str
    expected_text: str
    model_id: str
    model_load_ms: int
    vad_ms: int
    stt_ms: int
    total_ms: int
    audio_seconds: float
    speech_ratio: float
    copied: bool
    pasted: bool
    word_error_rate: float
    polish_enabled: bool = False
    polish_ms: int = 0
    polish_load_ms: int = 0
    raw_text: str = ""


def _synthesize_wav(text: str, directory: Path, voice: str | None) -> Path:
    """Write *text* as a private 16 kHz mono voice WAV without playing any sound."""
    aiff = directory / "voice.aiff"
    wav = directory / "voice.wav"
    say_command = [_SAY]
    if voice:
        say_command += ["-v", voice]
    say_command += ["-o", str(aiff), text]
    subprocess.run(say_command, check=True, timeout=30)  # noqa: S603 - fixed tool, argv list
    subprocess.run(  # noqa: S603 - fixed tool, argv list
        [_AFCONVERT, "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(aiff), str(wav)],
        check=True,
        timeout=30,
    )
    return wav


def read_wav(path: Path) -> AudioBuffer:
    """Read a PCM WAV file into the pipeline's normalised float32 buffer."""
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        rate = handle.getframerate()
        frames = handle.readframes(handle.getnframes())
    if width != 2:
        raise ValueError(f"Expected 16-bit PCM WAV, got {width * 8}-bit")
    pcm = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        pcm = pcm.reshape(-1, channels).mean(axis=1)
    return AudioBuffer(data=pcm, sample_rate=rate, duration_seconds=len(pcm) / rate)


def _word_error_rate(reference: str, hypothesis: str) -> float:
    """Return word-level edit distance normalised by the reference word count."""
    import re

    ref = re.findall(r"[a-z0-9']+", reference.lower())
    hyp = re.findall(r"[a-z0-9']+", hypothesis.lower())
    previous = list(range(len(hyp) + 1))
    for row, ref_word in enumerate(ref, start=1):
        current = [row]
        for col, hyp_word in enumerate(hyp, start=1):
            current.append(
                min(
                    previous[col] + 1,
                    current[col - 1] + 1,
                    previous[col - 1] + int(ref_word != hyp_word),
                )
            )
        previous = current
    return previous[-1] / max(1, len(ref))


def run_simulation(
    audio: AudioBuffer,
    *,
    expected_text: str,
    model_id: str = DEFAULT_SPEECH_MODEL_ID,
    paste: bool = False,
    polish: bool = False,
    mode_id: str = "default",
    unload_after: bool = True,
    reuse_loaded: bool = False,
) -> SimulationReport:
    """Run the production pipeline against *audio* and return measured latencies."""
    db_path = resolve_db_path()
    settings = load_settings_from_db(db_path)
    if sys.platform == "darwin" and settings.downloads.custom_model_dir is None:
        # Development runs keep cache under the repo, while the installed app downloads
        # models into ~/Library/Caches/Ground Control. Prefer the installed copy when present so
        # the simulator tests the exact model the Mac app uses without a second download.
        production_models = Path.home() / "Library" / "Caches" / "Ground Control" / "models"
        if (production_models / "speech" / model_id).is_dir():
            settings.downloads.custom_model_dir = str(production_models)
    if polish:
        settings = settings.model_copy(
            update={"corrections": settings.corrections.model_copy(update={"enabled": True})}
        )
    override_settings(settings)

    selected_mode = next((m for m in settings.llm.modes if m.id == mode_id), None)
    if selected_mode is None:
        raise ValueError(f"Unknown transformation mode: {mode_id}")
    mode_prompt = selected_mode.prompt_template

    if paste and sys.platform == "darwin":
        # Match the installed app, which warms AppKit and Quartz while the speech model
        # loads. Model/import startup is reported separately from pipeline latency.
        from groundcontrol.system._clipboard_macos import warm_up

        warm_up()

    engine = get_speech_engine()
    load_started = time.perf_counter()
    if not (reuse_loaded and engine.is_loaded()):
        engine.load(model_id, "auto")
    model_load_ms = round((time.perf_counter() - load_started) * 1000)

    vad = get_vad()
    if not vad.is_loaded():
        vad.load()

    correction_provider = None
    polish_load_ms = 0
    if polish:
        from groundcontrol.corrections import get_correction_runtime

        correction_provider = get_correction_runtime()
        # Default cleanup is deterministic and must not wake the MLX tone model.
        if mode_id != "default":
            polish_started = time.perf_counter()
            correction_provider.warm_up()
            polish_load_ms = round((time.perf_counter() - polish_started) * 1000)

    pipeline = DefaultTranscriptionPipeline(
        vad=vad,
        speech_engine=engine,
        vad_enabled=settings.speech.vad_enabled,
        vad_threshold=effective_vad_threshold(settings),
        llm_enabled=False,
        correction_provider=correction_provider,
        prompt_template=mode_prompt,
        active_mode_id=mode_id,
        paste_delay_ms=settings.clipboard.paste_delay_ms,
        restore_clipboard=settings.clipboard.restore_clipboard,
    )

    started = time.perf_counter()
    result = pipeline.run(audio, language="en", auto_paste=paste)
    total_ms = round((time.perf_counter() - started) * 1000)
    try:
        if result is None:
            raise SpeechError("No speech was detected in the simulated audio")
        return SimulationReport(
            text=result.text,
            expected_text=expected_text,
            model_id=result.model_id or model_id,
            model_load_ms=model_load_ms,
            vad_ms=round(result.latency.vad_seconds * 1000),
            stt_ms=round(result.latency.transcription_seconds * 1000),
            total_ms=total_ms,
            audio_seconds=round(result.audio_duration_seconds, 3),
            speech_ratio=round(result.speech_ratio, 3),
            copied=result.copied_to_clipboard,
            pasted=result.pasted,
            word_error_rate=round(_word_error_rate(expected_text, result.text), 4),
            polish_enabled=polish,
            polish_ms=round(result.latency.llm_seconds * 1000),
            polish_load_ms=polish_load_ms,
            raw_text=result.raw_text,
        )
    finally:
        if unload_after:
            engine.unload()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--text", default=_DEFAULT_TEXT, help="text to synthesize to a private file"
    )
    source.add_argument("--wav", type=Path, help="existing 16-bit PCM WAV to simulate")
    parser.add_argument("--model", default=DEFAULT_SPEECH_MODEL_ID, help="catalog model id")
    parser.add_argument("--voice", help="optional macOS say voice name")
    parser.add_argument(
        "--paste", action="store_true", help="copy and Command+V into the focused app"
    )
    parser.add_argument(
        "--polish",
        action="store_true",
        help="run the on-device correction model after speech recognition",
    )
    parser.add_argument("--mode", default="default", help="transformation mode id")
    parser.add_argument("--json", action="store_true", help="emit one machine-readable JSON object")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; returns a process exit code."""
    args = _build_parser().parse_args(argv)
    logger.remove()
    logger.add(sys.stderr, level="WARNING")
    try:
        with tempfile.TemporaryDirectory(prefix="ground-control-sim-") as temp_dir:
            if args.wav is not None:
                audio = read_wav(args.wav)
                expected = args.text
            else:
                wav = _synthesize_wav(args.text, Path(temp_dir), args.voice)
                audio = read_wav(wav)
                expected = args.text
        report = run_simulation(
            audio,
            expected_text=expected,
            model_id=args.model,
            paste=args.paste,
            polish=args.polish,
            mode_id=args.mode,
        )
    except (OSError, ValueError, subprocess.SubprocessError, SpeechError) as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}))
        else:
            print(f"Simulation failed: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps({"ok": True, **asdict(report)}))
    else:
        print(f"Transcript: {report.text}")
        print(f"Expected:   {report.expected_text}")
        if report.raw_text:
            print(f"Raw STT:    {report.raw_text}")
        print(f"WER:        {report.word_error_rate:.2%}")
        print(
            f"Latency:    VAD {report.vad_ms} ms | STT {report.stt_ms} ms | "
            f"Polish {report.polish_ms} ms (load {report.polish_load_ms} ms) | "
            f"pipeline {report.total_ms} ms (speech load {report.model_load_ms} ms)"
        )
        print(f"Delivery:   copied={report.copied} pasted={report.pasted}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
