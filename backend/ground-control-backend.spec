# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec file for the Ground Control backend sidecar.

Produces a one-folder bundle containing:
  - ground-control-backend.exe  - the entry point
  - All Python runtime files and groundcontrol submodules
  - ctranslate2 / faster-whisper CUDA DLLs (when present)
  - Silero VAD ONNX model (shipped inside faster_whisper/assets)

Output is then renamed to the Tauri sidecar naming convention:
  Windows: ground-control-backend-x86_64-pc-windows-msvc.exe
  macOS:   ground-control-backend-aarch64-apple-darwin

Run via: scripts/build-sidecar.ps1 (Windows) or scripts/macos/build-sidecar.sh (macOS).
"""

import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

block_cipher = None

# ---------------------------------------------------------------------------
# Hidden imports - groundcontrol submodules not discovered by static analysis
# ---------------------------------------------------------------------------

hidden_imports: list[str] = [
    # Core framework
    "groundcontrol",
    "groundcontrol.__main__",
    "groundcontrol.exceptions",
    # API layer
    "groundcontrol.api",
    "groundcontrol.api.app",
    "groundcontrol.api.models",
    "groundcontrol.api.routes",
    "groundcontrol.api.routes.audio",
    "groundcontrol.api.routes.downloads",
    "groundcontrol.api.routes.health",
    "groundcontrol.api.routes.history",
    "groundcontrol.api.routes.hotkeys",
    "groundcontrol.api.routes.llm",
    "groundcontrol.api.routes.logs",
    "groundcontrol.api.routes.models",
    "groundcontrol.api.routes.recording",
    "groundcontrol.api.routes.settings",
    "groundcontrol.api.routes.speech",
    "groundcontrol.api.routes.system",
    "groundcontrol.api.routes.websocket",
    # Audio
    "groundcontrol.audio",
    "groundcontrol.audio._capture",
    "groundcontrol.audio._devices",
    "groundcontrol.audio._resample",
    "groundcontrol.audio._types",
    # Clipboard
    "groundcontrol.clipboard",
    # Config
    "groundcontrol.config",
    "groundcontrol.config._repository",
    "groundcontrol.config._service",
    "groundcontrol.config.settings",
    # Database
    "groundcontrol.database",
    "groundcontrol.database._connection",
    "groundcontrol.database._migrations",
    "groundcontrol.database._transcript_repo",
    "groundcontrol.database._types",
    "groundcontrol.database.migrations",
    "groundcontrol.database.migrations.0001_initial",
    "groundcontrol.database.migrations.0002_drop_logs_table",
    "groundcontrol.database.migrations.0003_transcript_stt_latency",
    "groundcontrol.database.migrations.0004_agent_turns",
    # Downloads
    "groundcontrol.downloads",
    "groundcontrol.downloads._manager",
    "groundcontrol.downloads._types",
    # History
    "groundcontrol.history",
    "groundcontrol.history._export",
    "groundcontrol.history._import",
    # Hotkeys
    "groundcontrol.hotkeys",
    "groundcontrol.hotkeys._pynput",
    "groundcontrol.hotkeys._types",
    # LLM
    "groundcontrol.llm",
    "groundcontrol.llm._types",
    "groundcontrol.llm._http_providers",
    "groundcontrol.llm._llama_cpp",
    # Models
    "groundcontrol.models",
    "groundcontrol.models._catalog",
    "groundcontrol.models._compatibility",
    "groundcontrol.models._engines",
    "groundcontrol.models._installer",
    "groundcontrol.models._phonon_archive",
    "groundcontrol.models._registry",
    "groundcontrol.models._types",
    # Notifications
    "groundcontrol.notifications",
    # Observability
    "groundcontrol.observability",
    "groundcontrol.observability._performance",
    # Pipeline
    "groundcontrol.pipeline",
    "groundcontrol.pipeline._runner",
    "groundcontrol.pipeline._types",
    # Plugins
    "groundcontrol.plugins",
    # Service
    "groundcontrol.service",
    "groundcontrol.service._impl",
    # Speech
    "groundcontrol.speech",
    "groundcontrol.speech._phonon",
    "groundcontrol.speech._quantization",
    "groundcontrol.speech._router",
    "groundcontrol.speech._startup",
    "groundcontrol.speech._types",
    "groundcontrol.speech._whisper",
    # Startup
    "groundcontrol.startup",
    "groundcontrol.startup.bootstrap",
    # System
    "groundcontrol.system",
    "groundcontrol.system._cuda_dll",
    "groundcontrol.system.clipboard",
    "groundcontrol.system.crash_reporter",
    "groundcontrol.system.disk",
    "groundcontrol.system.gpu",
    "groundcontrol.system.paths",
    "groundcontrol.system.startup_registration",
    # Utils
    "groundcontrol.utils",
    # VAD
    "groundcontrol.vad",
    "groundcontrol.vad._monitor",
    "groundcontrol.vad._silero",
    "groundcontrol.vad._types",
    # FastAPI / Starlette internals loaded dynamically
    "uvicorn",
    "uvicorn.lifespan.on",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.http.httptools_impl",
    "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.protocols.websockets.wsproto_impl",
    "uvicorn.logging",
    "fastapi",
    "fastapi.middleware",
    "fastapi.middleware.cors",
    "fastapi.responses",
    "starlette.routing",
    "starlette.middleware",
    "starlette.middleware.cors",
    "starlette.middleware.base",
    "anyio._backends._asyncio",
    "anyio._backends._trio",
    # Pydantic
    "pydantic",
    "pydantic_settings",
    "pydantic.v1",
    # Logging
    "loguru",
    "ctypes",
    # Process management - used by the single-instance lock in bootstrap.py
    "psutil",
    "psutil._common",
]

if sys.platform == "win32":
    hidden_imports.extend(["winreg", "ctypes.wintypes", "psutil._pswindows"])
else:
    # macOS / Unix: AppKit-backed clipboard and privacy probes are imported lazily.
    hidden_imports.extend(
        [
            "psutil._psosx",
            "groundcontrol.system._clipboard_macos",
            "groundcontrol.system._permissions_macos",
        ]
    )
    for _pyobjc_module in ("AppKit", "Foundation"):
        try:
            __import__(_pyobjc_module)
            hidden_imports.append(_pyobjc_module)
        except ImportError:
            pass

# Collect ctranslate2 / faster-whisper if available (speech extra)
try:
    datas_ct2, binaries_ct2, hidden_ct2 = collect_all("ctranslate2")
    hidden_imports.extend(hidden_ct2)
except Exception:
    datas_ct2, binaries_ct2 = [], []

try:
    datas_fw, binaries_fw, hidden_fw = collect_all("faster_whisper")
    hidden_imports.extend(hidden_fw)
except Exception:
    datas_fw, binaries_fw = [], []

# Collect llama-cpp-python if available (llm extra)
try:
    datas_llama, binaries_llama, hidden_llama = collect_all("llama_cpp")
    hidden_imports.extend(hidden_llama)
except Exception:
    datas_llama, binaries_llama = [], []

# sounddevice (audio extra); numpy is covered by PyInstaller's own hook
try:
    hidden_imports.extend(collect_submodules("sounddevice"))
except Exception:
    pass

# nvidia CUDA 12 runtime packages (cuda extra) - collect DLLs so they are
# present in the frozen bundle and register_cuda_dll_dirs() can find them.
# These are optional: if the packages are absent (CPU-only install) the
# try/except is a no-op and GPU simply won't be available in the build.
try:
    datas_cublas, binaries_cublas, hidden_cublas = collect_all("nvidia.cublas")
    hidden_imports.extend(hidden_cublas)
except Exception:
    datas_cublas, binaries_cublas = [], []

try:
    datas_cuda_rt, binaries_cuda_rt, hidden_cuda_rt = collect_all("nvidia.cuda_runtime")
    hidden_imports.extend(hidden_cuda_rt)
except Exception:
    datas_cuda_rt, binaries_cuda_rt = [], []

try:
    datas_cuda_nvrtc, binaries_cuda_nvrtc, hidden_cuda_nvrtc = collect_all("nvidia.cuda_nvrtc")
    hidden_imports.extend(hidden_cuda_nvrtc)
except Exception:
    datas_cuda_nvrtc, binaries_cuda_nvrtc = [], []

# psutil - required by the single-instance lock in bootstrap.py to check
# whether an existing PID lock file belongs to a live process.
try:
    hidden_imports.extend(collect_submodules("psutil"))
except Exception:
    pass

# pynput (hotkeys extra) - its platform backends are imported dynamically at runtime.
try:
    hidden_imports.extend(collect_submodules("pynput"))
    if sys.platform == "win32":
        hidden_imports.extend(["pynput.keyboard._win32", "pynput.mouse._win32"])
    elif sys.platform == "darwin":
        hidden_imports.extend(["pynput.keyboard._darwin", "pynput.mouse._darwin"])
except Exception:
    pass

# Voice Agent context capture (agent extra): imported lazily inside functions.
for _agent_package in ("pypdf", "PIL"):
    try:
        hidden_imports.extend(collect_submodules(_agent_package))
    except Exception:
        pass

# huggingface_hub - runtime dependency imported by faster_whisper itself;
# collect_all("faster_whisper") does not recursively collect it, so it is
# collected explicitly so the Whisper engine can import faster_whisper.
try:
    datas_hf, binaries_hf, hidden_hf = collect_all("huggingface_hub")
    hidden_imports.extend(hidden_hf)
except Exception:
    datas_hf, binaries_hf = [], []

# zstandard - decompresses the pinned Phonon-2 release archive during on-demand install.
try:
    datas_zstd, binaries_zstd, hidden_zstd = collect_all("zstandard")
    hidden_imports.extend(hidden_zstd)
except Exception:
    datas_zstd, binaries_zstd = [], []

# ---------------------------------------------------------------------------
# Data files
# ---------------------------------------------------------------------------

datas: list[tuple[str, str]] = []

# Models are NOT bundled with the installer. Every model is downloaded on demand
# when the user chooses it (see groundcontrol.models._installer) and stored in the
# user's model directory, which keeps the installer small.

# Merge in collected datas from optional extras
datas.extend(datas_ct2)
datas.extend(datas_fw)
datas.extend(datas_llama)
datas.extend(datas_hf)
datas.extend(datas_zstd)
# NVIDIA include files and import libraries are build-time assets, not runtime DLLs.
datas.extend(
    (source, destination)
    for source, destination in (*datas_cublas, *datas_cuda_rt, *datas_cuda_nvrtc)
    if "include" not in Path(source).parts and Path(source).suffix.lower() != ".lib"
)

# ---------------------------------------------------------------------------
# Binaries
# ---------------------------------------------------------------------------

binaries: list[tuple[str, str]] = []
binaries.extend(binaries_ct2)
binaries.extend(binaries_fw)
binaries.extend(binaries_hf)
binaries.extend(binaries_zstd)
binaries.extend(binaries_llama)
# NVIDIA CUDA 12 DLLs - bundled when nvidia-*-cu12 packages are installed.
binaries.extend(binaries_cublas)
binaries.extend(binaries_cuda_rt)
binaries.extend(binaries_cuda_nvrtc)

# ---------------------------------------------------------------------------
# Excludes - keep the bundle lean
# ---------------------------------------------------------------------------

excludes: list[str] = [
    "pytest",
    "pytest_asyncio",
    "pytest_cov",
    "pytest_mock",
    "ruff",
    "pyright",
    "pyinstaller",
    "setuptools",
    "pip",
    "wheel",
    "tkinter",
    "tkinter.ttk",
    "matplotlib",
    "IPython",
    "jedi",
    "PIL.ImageQt",
    "torch",
    "torchaudio",
    "torchvision",
    "torchgen",
    "functorch",
    # Voice worker only: GPL-3.0 phonemizer/espeak-ng must never enter the main sidecar.
    "kokoro_onnx",
    "phonemizer",
    "espeakng_loader",
    "segments",
    "csvw",
    "language_tags",
    "dlinfo",
    "groundcontrol_voice_worker",
    "sympy",
    "networkx",
    "mpmath",
    "_pytest",
    "pluggy",
    "silero_vad",
    "notebook",
    "jupyter",
    "sphinx",
    "docutils",
    "black",
    "isort",
    "mypy",
]

# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

a = Analysis(
    ["groundcontrol/__main__.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ground-control-backend",
    debug=False,
    bootloader_ignore_signals=True,
    strip=False,
    upx=False,
    console=True,  # Console app: Tauri reads stdout for port announcement
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ground-control-backend",
)
