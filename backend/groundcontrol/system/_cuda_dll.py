"""CUDA DLL path registration for Windows.

On Windows, ctranslate2 loads CUDA runtime libraries (``cublas64_12.dll``,
``cudart64_12.dll``, etc.) via the OS DLL search path.  When the CUDA Toolkit
is **not** installed system-wide, these DLLs must be located inside the Python
environment (installed via the ``nvidia-cublas-cu12`` / ``nvidia-cuda-runtime-cu12``
packages) and their ``bin/`` directories must be registered before the first
``import ctranslate2``.

This module is a no-op on non-Windows platforms and when the nvidia packages are
absent.  It is safe to call multiple times.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from loguru import logger

_NVIDIA_SUBPACKAGES: tuple[str, ...] = (
    "cublas",
    "cuda_runtime",
    "cuda_nvrtc",
    "cudnn",
)

_registered: bool = False


def cuda_bin_dirs() -> list[Path]:
    """Find bundled or installed NVIDIA runtime DLL directories on Windows."""
    if sys.platform != "win32":
        return []

    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        roots = [Path(meipass)] if meipass else []
    else:
        roots = [Path(entry) for entry in sys.path if "site-packages" in entry]

    return [
        bin_dir
        for root in roots
        for subpkg in _NVIDIA_SUBPACKAGES
        if (bin_dir := root / "nvidia" / subpkg / "bin").is_dir()
    ]


def register_cuda_dll_dirs() -> None:
    """Register NVIDIA ``bin/`` directories before importing ctranslate2."""
    global _registered

    if _registered or sys.platform != "win32":
        return

    added: list[str] = []
    for bin_dir in cuda_bin_dirs():
        try:
            os.add_dll_directory(str(bin_dir))
            # Delay-loaded native extensions can also search PATH.
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
            added.append(str(bin_dir))
        except OSError as exc:
            logger.warning(
                "Failed to register CUDA DLL directory",
                directory=str(bin_dir),
                error=str(exc),
            )

    _registered = True

    if added:
        logger.info("Registered CUDA DLL directories", directories=added)
    else:
        logger.debug("register_cuda_dll_dirs: no nvidia bin directories found")
