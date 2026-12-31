"""Entry point: ``python -m groundcontrol_phonon_worker`` serves protocol v1 on stdin/stdout.

The protocol stream is a private duplicate of the original stdout; fd 1 is pointed at stderr so
that any native or library print can never corrupt the framing.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import os
import sys
from typing import TYPE_CHECKING, BinaryIO, Final

from loguru import logger

from groundcontrol_phonon_worker.server import ModelLoader, SpeechModelLike, WorkerServer

if TYPE_CHECKING:
    from pathlib import Path
    from types import ModuleType

LOG_LEVEL_ENV: Final = "GROUNDCONTROL_WORKER_LOG_LEVEL"
DEFAULT_LOG_LEVEL: Final = "INFO"
THREADS_ENV: Final = "FERMION_CPU_THREADS"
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


def worker_version() -> str:
    """Return the installed ``groundcontrol`` distribution version, or ``"unknown"``."""
    try:
        return importlib.metadata.version(_DIST_NAME)
    except importlib.metadata.PackageNotFoundError:
        return _UNKNOWN


def import_fermion() -> ModuleType | None:
    """Import ``fermion`` lazily; return None when it is not installed in this environment."""
    try:
        return importlib.import_module("fermion")
    except ImportError:
        logger.warning("fermion is not importable; every load request will fail")
        return None


def make_fermion_loader(fermion: ModuleType | None) -> ModelLoader:
    """Build the default loader that wraps ``fermion.load_speech``."""

    def load(model_dir: Path, threads: int) -> SpeechModelLike:
        if fermion is None:
            raise RuntimeError("fermion is not installed in this environment")
        if threads > 0:
            os.environ[THREADS_ENV] = str(threads)
        from groundcontrol.models._phonon_profiles import prepare_phonon_model_dir
        from groundcontrol_phonon_worker.mlx_runtime import (
            install_fast_packed_reader,
            install_fast_tdt_compat,
        )

        install_fast_packed_reader()
        speech = fermion.load_speech(str(prepare_phonon_model_dir(model_dir)))
        install_fast_tdt_compat(speech)
        return speech

    return load


def main() -> int:
    """Run the worker until shutdown or EOF; return the process exit code."""
    instream, outstream = claim_protocol_streams()
    configure_logging(os.environ.get(LOG_LEVEL_ENV))
    fermion = import_fermion()
    raw_version = getattr(fermion, "__version__", None)
    server = WorkerServer(
        make_fermion_loader(fermion),
        instream,
        outstream,
        worker_version=worker_version(),
        fermion_version=raw_version if isinstance(raw_version, str) else None,
    )
    logger.info("Phonon worker ready", pid=os.getpid())
    return server.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
