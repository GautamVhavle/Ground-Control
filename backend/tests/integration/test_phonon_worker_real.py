"""Real-process integration test: PhononEngine against the bundled Phonon-2 worker.

Spawns the actual ``groundcontrol_phonon_worker`` from ``.venv-phonon`` and transcribes a speech
fixture. Skips cleanly when the worker environment or the bundled model is missing.
"""

from __future__ import annotations

import re
import threading
import time
import wave
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

import numpy as np
import psutil
import pytest

from groundcontrol.models import PHONON_MODEL_ID
from groundcontrol.speech import RoutingSpeechEngine, SpeechEngine, SpeechError
from groundcontrol.speech._phonon import (
    PhononEngine,
    SubprocessWorkerTransport,
    WorkerTransport,
    build_worker_env,
    default_phonon_threads,
)
from groundcontrol.system.paths import resolve_phonon_worker_command

if TYPE_CHECKING:
    from collections.abc import Iterator

    from numpy.typing import NDArray

pytestmark = [pytest.mark.slow, pytest.mark.integration]

BACKEND_DIR: Final = Path(__file__).resolve().parents[2]
MODEL_DIR: Final = BACKEND_DIR / "_bundled_models" / PHONON_MODEL_ID
FIXTURE_WAV: Final = BACKEND_DIR / "tests" / "fixtures" / "audio" / "en_dictation_5s.wav"
FIXTURE_TXT: Final = FIXTURE_WAV.with_suffix(".txt")
MAX_WER: Final = 0.15
WORKER_MODULE: Final = "groundcontrol_phonon_worker"
ABORT_DEADLINE_SECONDS: Final = 10.0


class _FakeWhisper:
    """In-process stand-in for the Whisper engine: the router only loads and unloads it."""

    def __init__(self) -> None:
        self.loaded = False

    @property
    def is_loading(self) -> bool:
        return False

    def is_loaded(self) -> bool:
        return self.loaded

    def load(self, model_id: str = "whisper-tiny", device: str = "auto") -> None:
        self.loaded = True

    def unload(self) -> None:
        self.loaded = False


def _engine_for(model_id: str) -> str:
    return "phonon" if model_id == PHONON_MODEL_ID else "whisper"


def _worker_processes() -> list[psutil.Process]:
    """Return this process's descendants that run the Phonon worker module.

    A venv ``python.exe`` launcher re-executes the real interpreter as its own child on
    Windows, so both appear in the tree; only the outermost process of each chain is returned
    so each worker counts once.
    """
    found: list[psutil.Process] = []
    for child in psutil.Process().children(recursive=True):
        try:
            if WORKER_MODULE in " ".join(child.cmdline()):
                found.append(child)
        except psutil.NoSuchProcess:
            continue
    found_pids = {proc.pid for proc in found}
    return [proc for proc in found if proc.ppid() not in found_pids]


def _read_wav(path: Path) -> tuple[NDArray[np.float32], int]:
    """Read a mono PCM16 WAV file as float32 samples in [-1, 1]."""
    with wave.open(str(path), "rb") as wav:
        assert wav.getnchannels() == 1
        assert wav.getsampwidth() == 2
        rate = wav.getframerate()
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    return (pcm.astype(np.float32) / 32768.0), rate


def _words(text: str) -> list[str]:
    """Lower-case *text* and split it into words, dropping punctuation."""
    return re.findall(r"[a-z0-9']+", text.lower())


def _word_error_rate(reference: str, hypothesis: str) -> float:
    """Return the word-level Levenshtein distance divided by the reference length."""
    ref, hyp = _words(reference), _words(hypothesis)
    previous = list(range(len(hyp) + 1))
    for i, ref_word in enumerate(ref, start=1):
        current = [i]
        for j, hyp_word in enumerate(hyp, start=1):
            cost = 0 if ref_word == hyp_word else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost))
        previous = current
    return previous[-1] / len(ref)


@pytest.fixture(scope="module")
def worker_command() -> list[str]:
    command = resolve_phonon_worker_command()
    if command is None:
        pytest.skip("The Phonon worker environment (.venv-phonon) is not installed")
    if not MODEL_DIR.is_dir():
        pytest.skip(f"The bundled Phonon-2 model is missing: {MODEL_DIR}")
    if not FIXTURE_WAV.is_file() or not FIXTURE_TXT.is_file():
        pytest.skip("The speech fixture is missing")
    return command


@pytest.fixture
def engine_and_transports(
    worker_command: list[str], tmp_path_factory: pytest.TempPathFactory
) -> Iterator[tuple[PhononEngine, list[WorkerTransport]]]:
    """Yield a real engine plus the transports it spawns (to inspect the worker pid)."""
    spawned: list[WorkerTransport] = []
    threads = default_phonon_threads()
    env = build_worker_env(threads=threads, cache_dir=tmp_path_factory.mktemp("fermion"))

    def factory() -> WorkerTransport:
        transport = SubprocessWorkerTransport(worker_command, env)
        spawned.append(transport)
        return transport

    engine = PhononEngine(factory, lambda _model_id: MODEL_DIR, threads)
    try:
        yield engine, spawned
    finally:
        engine.unload()


def test_real_worker_transcribes_fixture_and_unloads_cleanly(
    engine_and_transports: tuple[PhononEngine, list[WorkerTransport]],
) -> None:
    engine, transports = engine_and_transports
    audio, rate = _read_wav(FIXTURE_WAV)
    reference = FIXTURE_TXT.read_text(encoding="utf-8")

    engine.load(PHONON_MODEL_ID)
    assert engine.is_loaded()
    assert engine.languages() == ["en"]
    worker_pid = transports[-1].pid
    assert worker_pid is not None
    assert psutil.pid_exists(worker_pid)

    first = engine.transcribe(audio, rate)
    second = engine.transcribe(audio, rate)

    # The model hears "a quarterly report" instead of "the quarterly report" (1 substitution in
    # 11 words, about 9.1 % WER), so the threshold leaves headroom without hiding regressions.
    assert _word_error_rate(reference, first.text) <= MAX_WER
    assert _word_error_rate(reference, second.text) <= MAX_WER
    # load() warms the model up, so both calls cost ~0.126 s; only a missing warm-up (first call
    # far slower) should fail, and 1.5x + 50 ms absorbs scheduler noise on a loaded machine.
    assert first.latency_seconds <= second.latency_seconds * 1.5 + 0.05
    assert first.word_timestamps

    engine.unload()

    assert not engine.is_loaded()
    assert not psutil.pid_exists(worker_pid)


def test_switching_to_whisper_leaves_no_worker_process(
    engine_and_transports: tuple[PhononEngine, list[WorkerTransport]],
) -> None:
    phonon, transports = engine_and_transports
    router = RoutingSpeechEngine(
        {"phonon": cast("SpeechEngine", phonon), "whisper": cast("SpeechEngine", _FakeWhisper())},
        _engine_for,
    )

    router.load(PHONON_MODEL_ID)
    worker_pid = transports[-1].pid
    assert worker_pid is not None
    assert len(_worker_processes()) == 1

    router.load("whisper-tiny")

    assert _worker_processes() == []
    assert not psutil.pid_exists(worker_pid)
    assert not phonon.is_loaded()
    assert router.is_loaded()


def test_unload_during_load_kills_the_worker_and_fails_the_load(
    engine_and_transports: tuple[PhononEngine, list[WorkerTransport]],
) -> None:
    engine, transports = engine_and_transports
    errors: list[BaseException] = []

    def load() -> None:
        try:
            engine.load(PHONON_MODEL_ID)
        except BaseException as exc:
            errors.append(exc)

    thread = threading.Thread(target=load, daemon=True)
    thread.start()
    deadline = time.monotonic() + ABORT_DEADLINE_SECONDS
    while (not transports or transports[-1].pid is None) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert transports
    worker_pid = transports[-1].pid
    assert worker_pid is not None

    started = time.monotonic()
    engine.unload()
    thread.join(ABORT_DEADLINE_SECONDS)

    assert time.monotonic() - started < ABORT_DEADLINE_SECONDS
    assert not thread.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], SpeechError)
    assert not psutil.pid_exists(worker_pid)
    assert _worker_processes() == []
    assert not engine.is_loaded()
