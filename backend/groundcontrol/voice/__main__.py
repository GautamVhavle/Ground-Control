"""Developer demo: ``python -m groundcontrol.voice --say "TEXT"`` speaks text like the agent would.

The text is fed to the chunker a few characters at a time (simulating a streaming LLM), chunks
are spoken through the real voice worker, and time-to-first-audio is logged.
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
import uuid
from typing import TYPE_CHECKING, Final

from loguru import logger

from groundcontrol.voice import (
    DEFAULT_VOICE_ID,
    SentenceChunker,
    VoiceEvent,
    create_voice_engine,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

_DELTA_CHARS: Final = 4
_DELTA_DELAY_S: Final = 0.01
_READY_TIMEOUT_S: Final = 120.0


def main(argv: Sequence[str] | None = None) -> int:
    """Speak ``--say`` text through the voice worker; return a process exit code."""
    parser = argparse.ArgumentParser(prog="python -m groundcontrol.voice")
    parser.add_argument("--say", required=True, help="text to speak")
    parser.add_argument("--voice", default=DEFAULT_VOICE_ID)
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--volume", type=float, default=0.9)
    args = parser.parse_args(argv)

    engine = create_voice_engine(lambda: (None, args.volume))
    finished = threading.Event()
    started_at: dict[str, float] = {}
    utterance_id = uuid.uuid4().hex

    def on_event(event: VoiceEvent) -> None:
        if event.kind == "utterance_started" and event.utterance_id == utterance_id:
            logger.info(
                "First audio", ttfa_ms=round((time.perf_counter() - started_at["t"]) * 1000)
            )
        elif event.kind == "chunk_synthesized":
            logger.info(
                "Chunk synthesised", seq=event.seq, synth_ms=event.synth_ms, audio_ms=event.audio_ms
            )
        elif event.kind == "utterance_finished" and event.utterance_id == utterance_id:
            logger.info("Finished", interrupted=event.interrupted, played_ms=event.played_ms)
            finished.set()
        elif event.kind in ("state", "error"):
            logger.info("Engine event", kind=event.kind, state=event.state, detail=event.message)

    engine.subscribe(on_event)
    engine.ensure_started()
    if not engine.wait_until_ready(_READY_TIMEOUT_S):
        logger.error("Voice engine is not ready", state=engine.state, error=engine.last_error)
        engine.shutdown()
        return 1

    chunker = SentenceChunker()
    seq = 0
    started_at["t"] = time.perf_counter()
    for start in range(0, len(args.say), _DELTA_CHARS):
        for chunk in chunker.feed(args.say[start : start + _DELTA_CHARS]):
            engine.speak(utterance_id, seq, chunk, voice=args.voice, speed=args.speed, final=False)
            seq += 1
        time.sleep(_DELTA_DELAY_S)
    for chunk in chunker.flush():
        engine.speak(utterance_id, seq, chunk, voice=args.voice, speed=args.speed, final=False)
        seq += 1
    engine.speak(utterance_id, seq, "", voice=args.voice, speed=args.speed, final=True)

    finished.wait(timeout=600)
    engine.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
