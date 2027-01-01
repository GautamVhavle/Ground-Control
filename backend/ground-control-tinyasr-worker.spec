# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the isolated Telegram TinyASR worker, one-folder build."""

from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata

NAME = "ground-control-tinyasr-worker"
BACKEND_DIR = Path(SPECPATH)  # noqa: F821 - injected by PyInstaller
REPO_ROOT = BACKEND_DIR.parent
NATIVE_LIBRARY = REPO_ROOT / "native" / "tinyasr" / "target" / "release" / "libtinyasr.dylib"
if not NATIVE_LIBRARY.is_file():
    raise SystemExit(
        f"TinyASR native library not found at {NATIVE_LIBRARY}; run scripts/macos/build-tinyasr.sh"
    )

datas = copy_metadata("groundcontrol")
binaries = [(str(NATIVE_LIBRARY), ".")]
hiddenimports = [
    "groundcontrol_tinyasr_worker._native",
    "groundcontrol_tinyasr_worker._speech",
    "groundcontrol.tinyasr_layout",
    "groundcontrol_phonon_worker.server",
    "groundcontrol_phonon_worker.protocol",
]
excludes: list[str] = [
    "pytest",
    "_pytest",
    "pluggy",
    "iniconfig",
    "tkinter",
    "matplotlib",
    "IPython",
    "setuptools",
    "pip",
    "wheel",
    "PyInstaller",
    "torch",
    "torchaudio",
    "torchvision",
    "scipy",
    "sympy",
    "networkx",
    "mpmath",
    "fastapi",
    "uvicorn",
    "starlette",
    "pydantic",
    "httpx",
    "faster_whisper",
    "ctranslate2",
    "llama_cpp",
    "PIL",
    "pypdf",
    "fermion",
    "mlx",
    "mlx_audio",
    "mlx_lm",
    "groundcontrol_phonon_worker.mlx_polish",
]

a = Analysis(  # noqa: F821 - injected by PyInstaller
    [str(BACKEND_DIR / "groundcontrol_tinyasr_worker" / "__main__.py")],
    pathex=[str(BACKEND_DIR)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)  # noqa: F821 - injected by PyInstaller

exe = EXE(  # noqa: F821 - injected by PyInstaller
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    debug=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(  # noqa: F821 - injected by PyInstaller
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=NAME,
)
