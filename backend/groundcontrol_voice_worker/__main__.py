"""Entry point: ``python -m groundcontrol_voice_worker`` serves the voice protocol on stdin/stdout.

The protocol stream is a private duplicate of the original stdout; fd 1 is pointed at stderr so
that any native (espeak-ng, onnxruntime) or library print can never corrupt the framing.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import os
import sys
from typing import TYPE_CHECKING, BinaryIO, Final

from loguru import logger

from groundcontrol_voice_worker.engine import KokoroSynth
from groundcontrol_voice_worker.output import null_stream_factory, sounddevice_stream_factory
from groundcontrol_voice_worker.player import StreamingPlayer
from groundcontrol_voice_worker.server import WorkerServer

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

LOG_LEVEL_ENV: Final = "GROUNDCONTROL_WORKER_LOG_LEVEL"
DEFAULT_LOG_LEVEL: Final = "INFO"
_LOG_FORMAT: Final = "{time:HH:mm:ss.SSS} | {level: <8} | {message} {extra}"
_DIST_NAME: Final = "groundcontrol"
_UNKNOWN: Final = "unknown"


def claim_protocol_streams() -> tuple[BinaryIO, BinaryIO]:
    """Return ``(instream, outstream)`` and redirect fd 1 and ``sys.stdout`` to stderr."""
    outstream = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    return sys.stdin.buffer, outstream


def configure_logging(level: str | None) -> None:
    """Send loguru output to stderr only; unknown levels fall back to INFO."""
    name = (level or DEFAULT_LOG_LEVEL).upper()
    logger.remove()
    try:
        logger.add(sys.stderr, level=name, format=_LOG_FORMAT, colorize=False)
    except ValueError:
        logger.add(sys.stderr, level=DEFAULT_LOG_LEVEL, format=_LOG_FORMAT, colorize=False)
        logger.warning("Unknown worker log level; using the default", level=name)


def _version(distribution: str) -> str | None:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return None


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse the worker command line."""
    parser = argparse.ArgumentParser(prog="groundcontrol_voice_worker")
    parser.add_argument(
        "--null-audio",
        action="store_true",
        help="play into a silent real-time sink instead of a sound device (tests, benchmarks)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the worker until shutdown or EOF; return the process exit code."""
    args = parse_args(argv)
    instream, outstream = claim_protocol_streams()
    configure_logging(os.environ.get(LOG_LEVEL_ENV))
    stream_factory = null_stream_factory if args.null_audio else sounddevice_stream_factory

    def player_factory(emit: Callable[[dict[str, object]], None]) -> StreamingPlayer:
        return StreamingPlayer(stream_factory, emit)

    server = WorkerServer(
        KokoroSynth(),
        player_factory,
        instream,
        outstream,
        worker_version=_version(_DIST_NAME) or _UNKNOWN,
        ort_version=_version("onnxruntime"),
    )
    logger.info("Voice worker ready", pid=os.getpid(), null_audio=args.null_audio)
    return server.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
