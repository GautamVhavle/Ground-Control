"""Benchmark the Phonon-2 and Whisper speech engines on the 5 s dictation fixture.

Not collected by pytest (no ``test_`` prefix) because it needs real model weights and, for
Phonon-2, the ``.venv-phonon`` worker environment. Run it with the MAIN venv from the repo root::

    ..\\.venv\\Scripts\\python.exe backend\\tests\\benchmarks\\bench_speech_engines.py \\
        --engines phonon-2,whisper-small --runs 10

Per engine it reports the wall-clock load time, the first transcription (warm-up), then ``--runs``
measured transcriptions of which the first two are discarded from the statistics (median, p95,
min, max of the engine-reported latency, plus the real-time factor). For Phonon-2 it also reports
the IPC overhead (engine latency minus the worker's ``decode_ms``, which the worker rounds to whole
milliseconds). Peak RSS covers the whole process tree, worker included. Output text is never
printed or stored, only its length. Results go to ``temp/bench-engines.json`` by default.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import threading
import time
import wave
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import psutil
from loguru import logger

from groundcontrol.speech._phonon import (
    PHONON_MODEL_ID,
    PhononEngine,
    SubprocessWorkerTransport,
    WorkerTransport,
    build_worker_env,
    default_phonon_threads,
)
from groundcontrol.system.paths import resolve_cache_dir, resolve_phonon_worker_command

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from numpy.typing import NDArray

    from groundcontrol.speech import SpeechEngine

BACKEND_DIR: Final = Path(__file__).resolve().parents[2]
REPO_ROOT: Final = BACKEND_DIR.parent
FIXTURE_WAV: Final = BACKEND_DIR / "tests" / "fixtures" / "audio" / "en_dictation_5s.wav"
DEFAULT_OUTPUT: Final = REPO_ROOT / "temp" / "bench-engines.json"
BUNDLED_MODELS_DIR: Final = BACKEND_DIR / "_bundled_models"

ENGINE_PHONON: Final = PHONON_MODEL_ID
ENGINE_WHISPER_SMALL: Final = "whisper-small"
KNOWN_ENGINES: Final = (ENGINE_PHONON, ENGINE_WHISPER_SMALL)
WHISPER_MODEL_SIZE: Final = "small"
LANGUAGE: Final = "en"
DISCARDED_RUNS: Final = 2
SAMPLE_INTERVAL_SECONDS: Final = 0.05
MIB: Final = 1024 * 1024
PHONON_STT_BUDGET_MS: Final = 250.0
PHONON_IPC_BUDGET_MS: Final = 15.0


@dataclass
class EngineReport:
    """Measurements for one engine."""

    engine: str
    device: str
    compute_type: str
    threads: int | None
    kernel_tier: str | None
    load_ms: float
    worker_load_ms: int | None
    warmup_ms: float
    runs: int
    discarded_runs: int
    stt_ms_median: float
    stt_ms_p95: float
    stt_ms_min: float
    stt_ms_max: float
    rtf_median: float
    output_chars: int
    output_non_empty: bool
    ipc_ms_median: float | None
    ipc_ms_p95: float | None
    rss_baseline_mb: float
    rss_after_load_mb: float
    rss_peak_mb: float
    stt_ms_all_runs: list[float] = field(default_factory=list)
    ipc_ms_all_runs: list[float] = field(default_factory=list)


class _PeakRssSampler:
    """Track the peak resident set size of this process plus its known descendants.

    The descendant list is only re-enumerated on :meth:`refresh`, so sampling during timed runs
    is a handful of cheap ``memory_info`` calls instead of a full process-table scan.
    """

    def __init__(self) -> None:
        self._root = psutil.Process()
        self._processes: list[psutil.Process] = [self._root]
        self._peak = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._follow_children = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="rss-sampler", daemon=True)

    def __enter__(self) -> _PeakRssSampler:
        self.sample()
        self._thread.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self._stop.set()
        self._thread.join()
        self.sample()

    @property
    def peak_mb(self) -> float:
        """Return the peak tree RSS seen so far, in MiB."""
        return self._peak / MIB

    def follow_children(self, enabled: bool) -> None:
        """Re-enumerate descendants on every tick while *enabled* (used during model load)."""
        if enabled:
            self._follow_children.set()
        else:
            self._follow_children.clear()

    def refresh(self) -> None:
        """Re-enumerate the descendants of this process."""
        try:
            processes = [self._root, *self._root.children(recursive=True)]
        except psutil.Error:
            return
        with self._lock:
            self._processes = processes

    def sample(self) -> float:
        """Record the current tree RSS and return it in MiB."""
        with self._lock:
            processes = list(self._processes)
        total = 0
        for process in processes:
            try:
                total += process.memory_info().rss
            except psutil.Error:
                continue
        with self._lock:
            self._peak = max(self._peak, total)
        return total / MIB

    def _loop(self) -> None:
        while not self._stop.wait(SAMPLE_INTERVAL_SECONDS):
            if self._follow_children.is_set():
                self.refresh()
            self.sample()


class _RecordingTransport:
    """:class:`WorkerTransport` proxy that records the worker's ``decode_ms`` per transcription."""

    def __init__(self, inner: WorkerTransport, decode_log: list[int]) -> None:
        self._inner = inner
        self._decode_log = decode_log

    @property
    def is_alive(self) -> bool:
        """Return ``True`` while the worker process is running."""
        return self._inner.is_alive

    @property
    def pid(self) -> int | None:
        """Return the worker's process id."""
        return self._inner.pid

    def start(self) -> None:
        """Spawn the worker."""
        self._inner.start()

    def request(
        self, header: Mapping[str, object], payload: bytes, timeout: float
    ) -> tuple[dict[str, object], bytes]:
        """Forward the request and note ``decode_ms`` of every successful transcription."""
        response, body = self._inner.request(header, payload, timeout)
        decode_ms = response.get("decode_ms")
        if header.get("op") == "transcribe" and isinstance(decode_ms, int):
            self._decode_log.append(decode_ms)
        return response, body

    def stop(self) -> int | None:
        """Stop the worker and return its exit code."""
        return self._inner.stop()


def load_fixture(path: Path) -> tuple[NDArray[np.float32], int]:
    """Read a mono PCM16 WAV file as float32 in ``[-1, 1]`` plus its sample rate."""
    with wave.open(str(path), "rb") as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            raise ValueError(f"{path.name}: expected a mono 16-bit WAV file")
        rate = wav.getframerate()
        raw = wav.readframes(wav.getnframes())
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0, rate


def _percentile(values: Sequence[float], q: float) -> float:
    return float(np.percentile(np.asarray(values, dtype=np.float64), q))


def build_phonon_engine(decode_log: list[int]) -> PhononEngine:
    """Build a :class:`PhononEngine` over the real worker, recording each ``decode_ms``."""
    command = resolve_phonon_worker_command()
    if command is None:
        raise SystemExit("The Phonon worker environment (.venv-phonon) is not installed")
    model_dir = BUNDLED_MODELS_DIR / PHONON_MODEL_ID
    if not model_dir.is_dir():
        raise SystemExit(f"The bundled Phonon-2 model is missing: {model_dir}")
    threads = default_phonon_threads()
    env = build_worker_env(threads=threads, cache_dir=resolve_cache_dir() / "fermion")

    def factory() -> WorkerTransport:
        return _RecordingTransport(SubprocessWorkerTransport(command, env), decode_log)

    return PhononEngine(factory, lambda _model_id: model_dir, threads)


def build_whisper_engine() -> SpeechEngine:
    """Build the production :class:`WhisperEngine` with its default decode options."""
    from groundcontrol.speech._whisper import WhisperEngine

    return WhisperEngine()


def _engine_details(engine: SpeechEngine) -> tuple[str, str]:
    """Return the ``(device, compute_type)`` the loaded engine reports."""
    metadata = engine.metadata()
    return metadata.device, metadata.compute_type


def run_engine(
    name: str,
    audio: NDArray[np.float32],
    sample_rate: int,
    runs: int,
    whisper_device: str,
) -> EngineReport:
    """Load, warm up and time one engine; always unloads it (and its worker) at the end."""
    decode_log: list[int] = []
    engine: SpeechEngine = (
        build_phonon_engine(decode_log) if name == ENGINE_PHONON else build_whisper_engine()
    )
    audio_seconds = len(audio) / sample_rate
    latencies_ms: list[float] = []
    ipc_ms: list[float] = []
    output_chars = 0
    all_non_empty = True

    with _PeakRssSampler() as sampler:
        baseline = sampler.sample()
        try:
            sampler.follow_children(True)
            load_start = time.perf_counter()
            if name == ENGINE_PHONON:
                engine.load(PHONON_MODEL_ID, "cpu")
            else:
                engine.load(WHISPER_MODEL_SIZE, whisper_device)
            load_ms = (time.perf_counter() - load_start) * 1000
            sampler.follow_children(False)
            sampler.refresh()
            after_load = sampler.sample()

            warmup_start = time.perf_counter()
            warmup = engine.transcribe(audio, sample_rate, LANGUAGE)
            warmup_ms = (time.perf_counter() - warmup_start) * 1000
            all_non_empty = bool(warmup.text)
            decode_log.clear()

            for _ in range(runs):
                result = engine.transcribe(audio, sample_rate, LANGUAGE)
                latencies_ms.append(result.latency_seconds * 1000)
                if decode_log:
                    ipc_ms.append(latencies_ms[-1] - decode_log.pop())
                output_chars = len(result.text)
                all_non_empty = all_non_empty and bool(result.text)
                sampler.sample()

            device, compute_type = _engine_details(engine)
            threads: int | None = None
            kernel_tier: str | None = None
            worker_load_ms: int | None = None
            if isinstance(engine, PhononEngine):
                threads = engine.threads
                kernel_tier = engine.kernel_tier
                worker_load_ms = engine.load_ms
        finally:
            sampler.follow_children(False)
            engine.unload()
        rss_peak = sampler.peak_mb

    stt = latencies_ms[DISCARDED_RUNS:]
    ipc = ipc_ms[DISCARDED_RUNS:]
    return EngineReport(
        engine=name,
        device=device,
        compute_type=compute_type,
        threads=threads,
        kernel_tier=kernel_tier,
        load_ms=load_ms,
        worker_load_ms=worker_load_ms,
        warmup_ms=warmup_ms,
        runs=runs,
        discarded_runs=DISCARDED_RUNS,
        stt_ms_median=statistics.median(stt),
        stt_ms_p95=_percentile(stt, 95),
        stt_ms_min=min(stt),
        stt_ms_max=max(stt),
        rtf_median=statistics.median(stt) / 1000 / audio_seconds,
        output_chars=output_chars,
        output_non_empty=all_non_empty,
        ipc_ms_median=statistics.median(ipc) if ipc else None,
        ipc_ms_p95=_percentile(ipc, 95) if ipc else None,
        rss_baseline_mb=baseline,
        rss_after_load_mb=after_load,
        rss_peak_mb=rss_peak,
        stt_ms_all_runs=latencies_ms,
        ipc_ms_all_runs=ipc_ms,
    )


def _format_optional(value: float | int | str | None, spec: str = ".1f") -> str:
    if value is None:
        return "-"
    return format(value, spec) if not isinstance(value, str) else value


def print_table(reports: Sequence[EngineReport]) -> None:
    """Print one compact row per engine."""
    header = (
        f"{'engine':<14}{'dev':<5}{'thr':>4}{'tier':>13}{'load ms':>9}{'warm ms':>9}"
        f"{'med ms':>8}{'p95 ms':>8}{'min':>7}{'max':>7}{'RTF':>7}{'IPC med':>9}{'IPC p95':>9}"
        f"{'chars':>7}{'RSS pk MiB':>12}"
    )
    print(header)
    print("-" * len(header))
    for r in reports:
        print(
            f"{r.engine:<14}{r.device:<5}{_format_optional(r.threads, 'd'):>4}"
            f"{_format_optional(r.kernel_tier):>13}{r.load_ms:>9.0f}{r.warmup_ms:>9.0f}"
            f"{r.stt_ms_median:>8.1f}{r.stt_ms_p95:>8.1f}{r.stt_ms_min:>7.1f}{r.stt_ms_max:>7.1f}"
            f"{r.rtf_median:>7.3f}{_format_optional(r.ipc_ms_median):>9}"
            f"{_format_optional(r.ipc_ms_p95):>9}{r.output_chars:>7}{r.rss_peak_mb:>12.0f}"
        )


def phonon_budget_verdicts(report: EngineReport) -> list[str]:
    """Return one verdict line per Phonon-2 budget."""
    verdicts = [
        f"Phonon STT median {report.stt_ms_median:.1f} ms vs <= {PHONON_STT_BUDGET_MS:.0f} ms: "
        + ("PASS" if report.stt_ms_median <= PHONON_STT_BUDGET_MS else "FAIL")
    ]
    if report.ipc_ms_median is not None:
        verdicts.append(
            f"Phonon IPC median {report.ipc_ms_median:.1f} ms vs <= {PHONON_IPC_BUDGET_MS:.0f} ms: "
            + ("PASS" if report.ipc_ms_median <= PHONON_IPC_BUDGET_MS else "FAIL")
        )
    return verdicts


def _environment(audio_seconds: float, runs: int, whisper_device: str) -> dict[str, Any]:
    return {
        "fixture": FIXTURE_WAV.name,
        "audio_seconds": audio_seconds,
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "psutil": psutil.__version__,
        "cpu_count_logical": os.cpu_count(),
        "cpu_count_physical": psutil.cpu_count(logical=False),
        "runs": runs,
        "discarded_runs": DISCARDED_RUNS,
        "language": LANGUAGE,
        "whisper_device_requested": whisper_device,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Run the benchmark, print the table and write the JSON; exit status 1 on a missed budget."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", maxsplit=1)[0])
    parser.add_argument("--engines", default=",".join(KNOWN_ENGINES))
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--whisper-device", choices=("cpu", "auto", "cuda"), default="cpu")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    engines = [name.strip() for name in str(args.engines).split(",") if name.strip()]
    unknown = [name for name in engines if name not in KNOWN_ENGINES]
    if unknown:
        parser.error(f"unknown engine(s) {unknown}; choose from {list(KNOWN_ENGINES)}")
    if args.runs <= DISCARDED_RUNS:
        parser.error(f"--runs must be greater than {DISCARDED_RUNS}")
    if not FIXTURE_WAV.is_file():
        raise SystemExit(f"The speech fixture is missing: {FIXTURE_WAV}")

    logger.remove()
    logger.add(sys.stderr, level="WARNING")

    audio, sample_rate = load_fixture(FIXTURE_WAV)
    audio_seconds = len(audio) / sample_rate
    print(f"fixture {FIXTURE_WAV.name}: {audio_seconds:.2f} s, {sample_rate} Hz", flush=True)

    reports: list[EngineReport] = []
    for name in engines:
        print(f"running {name} ...", flush=True)
        reports.append(run_engine(name, audio, sample_rate, args.runs, args.whisper_device))

    print()
    print_table(reports)
    verdicts = [v for r in reports if r.engine == ENGINE_PHONON for v in phonon_budget_verdicts(r)]
    if verdicts:
        print()
        print("\n".join(verdicts))

    payload = {
        "environment": _environment(audio_seconds, args.runs, args.whisper_device),
        "engines": [asdict(r) for r in reports],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nwrote {args.output}")
    return 1 if any("FAIL" in v for v in verdicts) else 0


if __name__ == "__main__":
    raise SystemExit(main())
