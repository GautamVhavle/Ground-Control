"""Entry point for the isolated Telegram TinyASR worker."""

from __future__ import annotations

import importlib.metadata
import os
import sys
from typing import TYPE_CHECKING, Final

from loguru import logger

from groundcontrol_phonon_worker.server import ModelLoader, SpeechModelLike, WorkerServer
from groundcontrol_tinyasr_worker._speech import TinyAsrSpeechModel

if TYPE_CHECKING:
    from pathlib import Path
    from typing import BinaryIO

_DIST_NAME: Final = "groundcontrol"
_UNKNOWN: Final = "unknown"
_DEFAULT_LOG_LEVEL: Final = "INFO"
_LOG_FORMAT: Final = "{time:HH:mm:ss.SSS} | {level: <8} | {message} {extra}"


def claim_protocol_streams() -> tuple[BinaryIO, BinaryIO]:
    """Return binary protocol streams and redirect stdout to stderr."""
    outstream = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    return sys.stdin.buffer, outstream


def configure_logging(level: str | None) -> None:
    """Send loguru output to stderr only."""
    name = (level or _DEFAULT_LOG_LEVEL).upper()
    logger.remove()
    try:
        logger.add(sys.stderr, level=name, format=_LOG_FORMAT, colorize=False)
    except ValueError:
        logger.add(sys.stderr, level=_DEFAULT_LOG_LEVEL, format=_LOG_FORMAT, colorize=False)
        logger.warning("Unknown worker log level; using the default", level=name)


def worker_version() -> str:
    """Return the installed Ground Control distribution version."""
    try:
        return importlib.metadata.version(_DIST_NAME)
    except importlib.metadata.PackageNotFoundError:
        return _UNKNOWN


def make_tinyasr_loader() -> ModelLoader:
    """Return the model loader used by the worker server."""

    def load(model_dir: Path, threads: int) -> SpeechModelLike:
        return TinyAsrSpeechModel.load(model_dir, threads)

    return load


def main() -> int:
    """Run the framed protocol worker until shutdown or EOF."""
    instream, outstream = claim_protocol_streams()
    configure_logging(os.environ.get("GROUNDCONTROL_WORKER_LOG_LEVEL"))
    server = WorkerServer(
        make_tinyasr_loader(),
        instream,
        outstream,
        worker_version=worker_version(),
        fermion_version=None,
    )
    logger.info("TinyASR worker ready", pid=os.getpid())
    return server.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
