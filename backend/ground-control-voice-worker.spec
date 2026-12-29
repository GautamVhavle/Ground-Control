# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the isolated Voice Agent TTS worker (Kokoro + espeak-ng), one-folder build.

Produces ``dist/ground-control-voice-worker/ground-control-voice-worker`` (``.exe`` on Windows) plus
``_internal/``. The worker speaks the framed protocol on stdin/stdout, so it is a console app;
the parent sidecar hides the window with CREATE_NO_WINDOW. It is the only component that may
contain kokoro-onnx, phonemizer and espeak-ng (GPL-3.0); the main sidecar spec excludes all of
them.

Build with scripts/build-voice-worker.ps1 (Windows) or scripts/macos/build-workers.sh (macOS)
(they also run the frozen smoke test and copy the licence texts next to the executable).
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata

NAME = "ground-control-voice-worker"
BACKEND_DIR = Path(SPECPATH)  # noqa: F821 - injected by PyInstaller

# Packages that load data files or native libraries relative to their own location.
COLLECTED = (
    "kokoro_onnx",
    "espeakng_loader",
    "phonemizer",
    "segments",
    "csvw",
    "language_tags",
    "dlinfo",
    "sounddevice",
    "_sounddevice_data",
    "onnxruntime",
)

datas: list[tuple[str, str]] = []
binaries: list[tuple[str, str]] = []
hiddenimports: list[str] = []
for package in COLLECTED:
    try:
        package_datas, package_binaries, package_hidden = collect_all(package)
    except Exception:  # noqa: BLE001 - optional transitive packages may not be installed
        continue
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden

# The worker reports the app version from the groundcontrol distribution metadata.
datas += copy_metadata("groundcontrol")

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
]

a = Analysis(
    [str(BACKEND_DIR / "groundcontrol_voice_worker" / "__main__.py")],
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
    bootloader_ignore_signals=False,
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
