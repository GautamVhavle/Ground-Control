"""CUDA DLL discovery without real NVIDIA packages or filesystem access."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

from groundcontrol.system import _cuda_dll


def test_frozen_cuda_bins_use_meipass_not_venv() -> None:
    """Frozen DLLs are found in the PyInstaller bundle's nvidia tree."""
    with (
        patch.object(sys, "platform", "win32"),
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "_MEIPASS", "C:/bundle/_internal", create=True),
        patch.object(Path, "is_dir", return_value=True),
    ):
        dirs = _cuda_dll.cuda_bin_dirs()

    assert Path("C:/bundle/_internal/nvidia/cublas/bin") in dirs
    assert len(dirs) == len(_cuda_dll._NVIDIA_SUBPACKAGES)


def test_dev_cuda_bins_use_site_packages() -> None:
    """Unfrozen installs use sys.path rather than the executable directory."""
    with (
        patch.object(sys, "platform", "win32"),
        patch.object(sys, "frozen", False, create=True),
        patch.object(sys, "path", ["C:/venv/Lib/site-packages", "C:/other"]),
        patch.object(Path, "is_dir", return_value=True),
    ):
        dirs = _cuda_dll.cuda_bin_dirs()

    assert dirs[0] == Path("C:/venv/Lib/site-packages/nvidia/cublas/bin")
    assert len(dirs) == len(_cuda_dll._NVIDIA_SUBPACKAGES)


def test_missing_cuda_bins_and_non_windows_return_empty() -> None:
    """No CUDA packages means there are no directories to register."""
    with patch.object(sys, "platform", "win32"), patch.object(Path, "is_dir", return_value=False):
        assert _cuda_dll.cuda_bin_dirs() == []
    with patch.object(sys, "platform", "linux"):
        assert _cuda_dll.cuda_bin_dirs() == []


def test_registration_adds_string_paths_to_dll_search_and_path() -> None:
    """Path values must be converted before calling the Windows DLL API."""
    dll_dir = Path("C:/bundle/_internal/nvidia/cublas/bin")
    add_directory = MagicMock()
    with (
        patch.object(sys, "platform", "win32"),
        patch.object(_cuda_dll, "cuda_bin_dirs", return_value=[dll_dir]),
        patch.object(_cuda_dll, "_registered", False),
        patch.object(os, "add_dll_directory", add_directory, create=True),
        patch.dict(os.environ, {"PATH": "original"}),
    ):
        _cuda_dll.register_cuda_dll_dirs()
        assert os.environ["PATH"] == str(dll_dir) + os.pathsep + "original"
        _cuda_dll.register_cuda_dll_dirs()

    add_directory.assert_called_once_with(str(dll_dir))
