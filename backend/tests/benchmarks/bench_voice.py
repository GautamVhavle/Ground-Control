"""Voice Agent TTS benchmark (plan VA1.6): cold start, first-chunk latency, RTF, gaps, stop latency.

Spawns the real voice worker with ``--null-audio`` (silent real-time sink), so it plays nothing.
Run from the repo root::

    .venv\\Scripts\\python.exe backend\\tests\\benchmarks\\bench_voice.py

Writes ``temp/voice-bench.json`` and logs a summary.
"""

from __future__ import annotations

import json
import statistics
import threading
import time
import uuid
from pathlib import Path
from typing import Final

import psutil
from loguru import logger

from groundcontrol.system.paths import resolve_voice_model_files, resolve_voice_worker_command
from groundcontrol.voice import SentenceChunker, SubprocessVoiceEngine, VoiceEvent

RUNS: Final = 5
VOICE: Final = "af_heart"
FIRST_CHUNK: Final = "Sure, here is a quick overview of that."
ANSWER: Final = (
    "That error means the database connection was closed before the query ran. "
    "This usually happens when a request takes longer than the pool timeout. "
    "First, reopen the connection inside the request handler. "
    "Second, raise the pool timeout in the configuration file. "
    "Finally, add a retry with backoff so short network drops do not break the request."
)
OUTPUT: Final = Path(__file__).resolve().parents[3] / "temp" / "voice-bench.json"


class _Recorder:
    def __init__(self) -> None:
        self.events: list[tuple[float, VoiceEvent]] = []
        self.finished = threading.Event()
        self.target: str | None = None

    def __call__(self, event: VoiceEvent) -> None:
        self.events.append((time.perf_counter(), event))
        if event.kind == "utterance_finished" and event.utterance_id == self.target:
            self.finished.set()

    def reset(self, utterance_id: str) -> None:
        self.events.clear()
        self.finished.clear()
        self.target = utterance_id

    def first(self, kind: str) -> float | None:
        return next((t for t, e in self.events if e.kind == kind), None)

    def finish_event(self) -> VoiceEvent | None:
        return next((e for _, e in self.events if e.kind == "utterance_finished"), None)


def _worker_rss_mb() -> float:
    children = psutil.Process().children(recursive=True)
    return round(sum(c.memory_info().rss for c in children) / 1e6, 1)


def _speak_all(engine: SubprocessVoiceEngine, utterance_id: str, chunks: list[str]) -> None:
    for seq, chunk in enumerate(chunks):
        engine.speak(utterance_id, seq, chunk, voice=VOICE, speed=1.0, final=False)
    engine.speak(utterance_id, len(chunks), "", voice=VOICE, speed=1.0, final=True)


def main() -> int:
    """Run the benchmark; return a process exit code."""
    command = resolve_voice_worker_command()
    model = resolve_voice_model_files()
    if command is None or model is None:
        logger.error("Voice worker or Kokoro model missing; run scripts/fetch-kokoro-model.ps1")
        return 1
    engine = SubprocessVoiceEngine(lambda: [*command, "--null-audio"], lambda: model)
    recorder = _Recorder()
    engine.subscribe(recorder)

    started = time.perf_counter()
    engine.ensure_started()
    if not engine.wait_until_ready(180):
        logger.error("Voice engine did not become ready", error=engine.last_error)
        return 1
    cold_start_s = time.perf_counter() - started

    first_chunk_ms: list[float] = []
    for _ in range(RUNS):
        utterance_id = uuid.uuid4().hex
        recorder.reset(utterance_id)
        sent = time.perf_counter()
        _speak_all(engine, utterance_id, [FIRST_CHUNK])
        recorder.finished.wait(60)
        audio_start = recorder.first("utterance_started")
        if audio_start is not None:
            first_chunk_ms.append((audio_start - sent) * 1000)

    chunker = SentenceChunker()
    chunks = [*chunker.feed(ANSWER), *chunker.flush()]
    utterance_id = uuid.uuid4().hex
    recorder.reset(utterance_id)
    sent = time.perf_counter()
    _speak_all(engine, utterance_id, chunks)
    rss_mb = _worker_rss_mb()
    recorder.finished.wait(120)
    synth = [e for _, e in recorder.events if e.kind == "chunk_synthesized"]
    synth_ms = sum(e.synth_ms or 0 for e in synth)
    audio_ms = sum(e.audio_ms or 0 for e in synth)
    audio_start = recorder.first("utterance_started") or sent
    finished = recorder.first("utterance_finished") or time.perf_counter()
    finish_event = recorder.finish_event()
    played_ms = finish_event.played_ms if finish_event and finish_event.played_ms else audio_ms
    gap_ms = max(0.0, (finished - audio_start) * 1000 - played_ms)

    utterance_id = uuid.uuid4().hex
    recorder.reset(utterance_id)
    _speak_all(engine, utterance_id, chunks)
    while recorder.first("utterance_started") is None and not recorder.finished.is_set():
        time.sleep(0.01)
    time.sleep(0.5)
    stop_sent = time.perf_counter()
    engine.stop(utterance_id)
    recorder.finished.wait(5)
    stopped = recorder.first("utterance_finished")
    stop_ms = (stopped - stop_sent) * 1000 if stopped else None

    engine.shutdown()
    report = {
        "B1_cold_start_s": round(cold_start_s, 2),
        "B2_first_chunk_ms_median": round(statistics.median(first_chunk_ms), 1),
        "B2_first_chunk_ms_p90": round(
            sorted(first_chunk_ms)[int(len(first_chunk_ms) * 0.9) - 1], 1
        ),
        "B3_rtf": round(synth_ms / audio_ms, 3) if audio_ms else None,
        "B4_total_gap_ms": round(gap_ms, 1),
        "B4_chunks": [len(c) for c in chunks],
        "B5_stop_ms": round(stop_ms, 1) if stop_ms is not None else None,
        "B8_worker_rss_mb": rss_mb,
        "cpu_count": psutil.cpu_count(),
        "cpu_percent_during_run": psutil.cpu_percent(interval=0.5),
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    logger.info("Voice benchmark complete", **report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
