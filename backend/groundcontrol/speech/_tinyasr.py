"""Speech client for isolated Telegram TinyASR worker processes."""

from __future__ import annotations

import os
import subprocess
import sys
from typing import TYPE_CHECKING, ClassVar, Final

import psutil

from groundcontrol.models import ENGINE_TINYASR
from groundcontrol.speech._phonon import PhononEngine
from groundcontrol.speech._types import SpeechError
from groundcontrol_tinyasr_worker._native import ENV_NATIVE_LIBRARY

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

TINYASR_WORKER_NAME: Final = "TinyASR"
TINYASR_FALLBACK_THREADS: Final = 4
TINYASR_MAX_THREADS: Final = 8
ENV_IO_ENCODING: Final = "PYTHONIOENCODING"


def default_tinyasr_threads() -> int:
    """Use performance cores on Apple Silicon, physical cores elsewhere."""
    if sys.platform == "darwin":
        try:
            result = subprocess.run(
                ["/usr/sbin/sysctl", "-n", "hw.perflevel0.physicalcpu"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            value = int(result.stdout.strip())
            if value > 0:
                return min(value, TINYASR_MAX_THREADS)
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    return min(
        psutil.cpu_count(logical=False) or TINYASR_FALLBACK_THREADS,
        TINYASR_MAX_THREADS,
    )


def build_tinyasr_worker_env(
    *,
    library_path: Path | None = None,
    base_env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Return the worker environment with an optional explicit native library path."""
    env = dict(os.environ if base_env is None else base_env)
    env[ENV_IO_ENCODING] = "utf-8"
    if library_path is not None:
        env[ENV_NATIVE_LIBRARY] = str(library_path)
    return env


class TinyAsrEngine(PhononEngine):
    """Phonon-compatible worker transport configured for TinyASR models."""

    ENGINE_ID: ClassVar[str] = ENGINE_TINYASR
    ENGINE_LABEL: ClassVar[str] = TINYASR_WORKER_NAME
    ENGINE_CLIENT_NAME: ClassVar[str] = "TinyAsrEngine"
    SUPPORTED_MODEL_LABEL: ClassVar[str] = "TinyASR"
    WORKER_NAME: ClassVar[str] = TINYASR_WORKER_NAME
    COMPUTE_TYPE: ClassVar[str] = "int4-simd"
    DEFAULT_MODEL_ID: ClassVar[str] = ""
    DEFAULT_LANGUAGES: ClassVar[tuple[str, ...]] = ()
    CLIENT_SUPPORTS_POLISH: ClassVar[bool] = False

    def load(self, model_id: str = "", device: str = "auto") -> None:
        """Load one TinyASR pack in the isolated worker."""
        if not model_id:
            raise SpeechError("TinyAsrEngine requires a model id")
        super().load(model_id, device)
