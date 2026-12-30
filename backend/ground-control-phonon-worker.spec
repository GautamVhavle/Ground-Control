# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the isolated Phonon worker (MLX/fermion or torch), one-folder build.

Produces ``dist/ground-control-phonon-worker/ground-control-phonon-worker`` (``.exe`` on Windows) plus
``_internal/``. The worker talks framed binary protocol over stdin/stdout, so it is a console
app; the parent sidecar hides the window with CREATE_NO_WINDOW. The main sidecar spec never
bundles torch.

Build with scripts/build-phonon-worker.ps1 (Windows) or scripts/macos/build-workers.sh (macOS)
from the .venv-phonon interpreter (it has torch, fermion and the pinned PyInstaller). Writes
``trim-report.json`` next to the build work files.
"""

import json
import os
import sys as _sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata

NAME = "ground-control-phonon-worker"
BACKEND_DIR = Path(SPECPATH)  # noqa: F821 - injected by PyInstaller
IS_APPLE_MLX = _sys.platform == "darwin" and __import__("platform").machine().lower() in (
    "arm64",
    "aarch64",
)

# ---------------------------------------------------------------------------
# fermion: native kernels (fermion/bin), pins and data are loaded relative to __file__.
# ---------------------------------------------------------------------------

datas, binaries, hiddenimports = collect_all("fermion")
if IS_APPLE_MLX:
    # The Apple Silicon worker always runs the MLX engine. Keep Fermion's MLX modules and
    # native data, but do not let collect_all pull the PyTorch-only CPU engine or vendor
    # model submodules into Analysis (that duplicate was 451 MB in the .app).
    _fermion_torch_prefixes = (
        "fermion._speech._engine_cpu",
        "fermion._speech.engine_phonon2_cpu",
        "fermion._vendor",
        "fermion.cli",
        "fermion.server",
        "fermion.transcribe",
        "fermion.listen",
        "fermion.inspect",
        "fermion.bench",
        "fermion.phonon_cli",
        "fermion._neutrino2",
    )
    hiddenimports = [
        name for name in hiddenimports if not name.startswith(_fermion_torch_prefixes)
    ]
    # collect_all also returns package data. Fermion's unrelated Neutrino 2 LLM engine
    # ships a 25 MB tokenizer and native Metal libraries that Phonon never loads.
    datas = [entry for entry in datas if not str(entry[1]).startswith("fermion/_neutrino2/")]
    binaries = [
        entry for entry in binaries if not str(entry[1]).startswith("fermion/_neutrino2/")
    ]
# worker_version() reads the groundcontrol distribution metadata.
datas += copy_metadata("groundcontrol")

# Fermion loads its Apple Silicon speech runtime dynamically, so PyInstaller cannot discover
# MLX through static imports. Collect the runtime and its native Metal library explicitly.
if IS_APPLE_MLX:
    for _package in (
        "mlx",
        "mlx_audio",
        "mlx_lm",
        "soundfile",
        "sentencepiece",
        "jinja2",
        "markupsafe",
    ):
        _pkg_datas, _pkg_binaries, _pkg_hidden = collect_all(_package)
        datas += _pkg_datas
        binaries += _pkg_binaries
        hiddenimports.append(_package)
        # PyInstaller follows the concrete imports from Fermion into mlx-audio. Collecting every
        # LLM/TTS submodule would drag optional frameworks back into the speech-only worker.
        if _package in ("soundfile", "sentencepiece", "jinja2", "markupsafe"):
            hiddenimports += _pkg_hidden
    for _distribution in (
        "mlx",
        "mlx-metal",
        "mlx-audio",
        "mlx-lm",
        "soundfile",
        "sentencepiece",
        "jinja2",
        "markupsafe",
    ):
        datas += copy_metadata(_distribution)


def _foreign_platform_binary(dest: str) -> bool:
    """Return True for fermion's bundled native libraries built for another OS/architecture.

    fermion ships Linux and Windows builds of its Phonon-2 kernels alongside the macOS dylibs.
    PyInstaller cannot parse them as Mach-O on macOS (and the reverse on Windows), so keep
    only binaries that are foreign to the build host.
    """
    normalized = dest.replace("\\", "/").lower()
    import platform as _platform

    is_osx = _sys.platform == "darwin"
    is_arm = _platform.machine() in ("arm64", "aarch64")
    if is_osx:
        if normalized.endswith((".dll", ".so")):
            return True
        # Keep only the dylibs for the architecture being built.
        if "-macos-x86_64" in normalized and is_arm:
            return True
        if "-macos-arm64" in normalized and not is_arm:
            return True
        return False
    if normalized.endswith(".dylib"):
        return True
    if "macos" in normalized:
        return True
    return False

# ---------------------------------------------------------------------------
# Excludes: only what the dependency spike proved the worker never imports.
# ---------------------------------------------------------------------------

excludes: list[str] = [
    # torch hooks import tensorboard/distributed helpers during collection; neither is used
    # by the worker and tensorboard is not installed, so excluding it avoids slow failures.
    "tensorboard",
    "torch.utils.tensorboard",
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
    "torchvision",
    "torchaudio",
    "functorch",
    "torch.utils.tensorboard",
    "sympy",
    "mpmath",
    "networkx",
    "jinja2",
    "markupsafe",
    "fermion.cli",
    "fermion.server",
]
if IS_APPLE_MLX:
    excludes += [
        "torch",
        "torchgen",
        "torch._C",
        "torch._tensor",
        "torch.fx",
        "torch.distributed",
        "transformers.torch_utils",
        "accelerate",
    ]

# fermion's gate only needs scipy locatable; scipy.signal is used solely to resample file input,
# and the worker feeds 16 kHz arrays. Keep scipy._lib (imported by scipy/__init__).
excludes += [
    f"scipy.{sub}"
    for sub in (
        "cluster",
        "constants",
        "datasets",
        "differentiate",
        "fft",
        "fftpack",
        "integrate",
        "interpolate",
        "io",
        "linalg",
        "ndimage",
        "odr",
        "optimize",
        "signal",
        "sparse",
        "spatial",
        "special",
        "stats",
    )
]

def _entry_source(entry) -> str:
    """Return the source path of a PyInstaller entry.

    Inputs to ``Analysis`` are ``(source, dest)`` pairs; TOC entries produced by it are
    ``(dest, source, kind)`` triples.
    """
    if len(entry) >= 3:
        return str(entry[1])
    source = str(entry[0])
    if not Path(source).is_absolute():
        return str(Path(str(entry[1])) / source)
    return source


binaries = [entry for entry in binaries if not _foreign_platform_binary(_entry_source(entry))]
datas = [entry for entry in datas if not _foreign_platform_binary(_entry_source(entry))]

# collect_all() treats every file in the package as a potential submodule, so the foreign
# native libraries (already filtered out above) would come back as bogus hidden imports.
def _is_binary_artifact_import(name: str) -> bool:
    """True for hidden imports that are actually bundled native libraries, not Python modules."""
    normalized = name.replace(".", "/").lower()
    return any(
        marker in normalized for marker in (".so", ".dll", ".dylib", "-macos-", "-linux-", "-windows-")
    )


hiddenimports = [name for name in hiddenimports if not _is_binary_artifact_import(name)]

# ---------------------------------------------------------------------------
# Pinned fermion kernels: fermion verifies the SHA-256 of its native libraries at load time
# (``<file>.sha256`` next to each library). PyInstaller rewrites Mach-O headers and re-signs
# every collected binary on macOS, which changes those bytes and makes the worker refuse to
# load. Move every pinned library out of the binary TOC into plain data, which PyInstaller
# copies verbatim, and disable PyInstaller's binary collection for those files.
# ---------------------------------------------------------------------------

import shutil as _shutil


def _pinned_hash(source: Path) -> str | None:
    """Return the published SHA-256 of *source* when fermion pins it, else ``None``.

    fermion ships per-file ``<name>.sha256`` files for its ``fermion/bin`` helpers and a
    ``SHA256SUMS.txt`` manifest for the ``_engine_phonon2_cpu`` / ``_native_mlx`` kernels.
    """
    if not source.is_file():
        return None
    pin_file = source.with_name(source.name + ".sha256")
    if pin_file.is_file():
        parts = pin_file.read_text(encoding="utf-8").split()
        return parts[0].lower() if parts else None
    sums = source.parent / "SHA256SUMS.txt"
    if sums.is_file():
        for line in sums.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == source.name:
                return parts[0].lower()
    return None


def _has_sha_pin(entry) -> bool:
    return _pinned_hash(Path(_entry_source(entry))) is not None


def _is_sha_pin_file(entry) -> bool:
    """True for ``<library>.sha256`` pin files collected as binaries by collect_all."""
    return _entry_source(entry).lower().endswith(".sha256")


# Pin files themselves are data, never binaries.
pin_binaries = [entry for entry in binaries if _is_sha_pin_file(entry)]
binaries = [entry for entry in binaries if not _is_sha_pin_file(entry)]
datas += [(str(_entry_source(entry)), str(entry[1])) for entry in pin_binaries]

pinned = [entry for entry in binaries if _has_sha_pin(entry)]
binaries = [entry for entry in binaries if entry not in pinned]
datas += [(str(_entry_source(entry)), str(entry[1])) for entry in pinned]


def _companion_data(entry) -> list[tuple[str, str]]:
    """Add the ``<name>.sha256`` pin next to a collected binary when it exists on disk."""
    source = Path(_entry_source(entry))
    pin = source.with_name(source.name + ".sha256")
    return [(str(pin), str(entry[1]))] if pin.is_file() else []


datas += [item for entry in binaries for item in _companion_data(entry)]

# The specs' binary processing does not touch DATA entries, so the pinned bytes survive.
# torch 2.16 on macOS imports sympy (via torch.fx), and torch.distributed needs networkx/jinja2
# at import time; the Windows trim spike dropped them, so keep them in macOS builds.
if _sys.platform == "darwin" and not IS_APPLE_MLX:
    _keep_for_torch = {"sympy", "mpmath", "networkx", "jinja2", "markupsafe", "fsspec"}
    excludes = [name for name in excludes if name not in _keep_for_torch]

a = Analysis(
    [str(BACKEND_DIR / "groundcontrol_phonon_worker" / "__main__.py")],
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

# PyInstaller's binary dependency analysis re-classifies the pinned kernels as BINARY even when
# they were passed as DATA. Move any such entry out of the binary TOC again so COLLECT copies
# it verbatim instead of rewriting and re-signing it.
_repinned = [entry for entry in a.binaries if _has_sha_pin(entry)]
if _repinned:
    a.binaries = [entry for entry in a.binaries if not _has_sha_pin(entry)]
    existing_data = {entry[0] for entry in a.datas}
    a.datas += [
        (entry[0], entry[1], "DATA") for entry in _repinned if entry[0] not in existing_data
    ]

# ---------------------------------------------------------------------------
# Trim build-time-only torch assets (headers, CMake files, import libraries, tools).
# ---------------------------------------------------------------------------

TRIM_PREFIXES = (
    "torch/include/",
    "torch/share/",
    "torch/bin/",
    "torch/utils/tensorboard/",
    "functorch/",
    "scipy.libs/",
    "mlx/include/",
    "mlx/share/",
)


# torch/bin holds protoc on Windows (build tool) and torch_shm_manager on every platform,
# which torch's __init__ locates at import time on macOS/Linux. Keep that one manager file.
TORCH_KEEP = ("torch/bin/torch_shm_manager",)


def _is_trimmed(dest: str) -> bool:
    normalized = dest.replace("\\", "/").lower()
    if any(normalized.startswith(keep) or normalized.endswith("/" + keep) for keep in TORCH_KEEP):
        return False
    return normalized.startswith(TRIM_PREFIXES) or normalized.endswith(".lib")


def _size(entries) -> int:
    return sum(os.path.getsize(src) for _dest, src, _kind in entries if os.path.isfile(src))


before_bytes = _size(a.binaries) + _size(a.datas)
a.binaries = [entry for entry in a.binaries if not _is_trimmed(entry[0])]
a.datas = [entry for entry in a.datas if not _is_trimmed(entry[0])]
after_bytes = _size(a.binaries) + _size(a.datas)

Path(workpath).mkdir(parents=True, exist_ok=True)  # noqa: F821 - injected by PyInstaller
(Path(workpath) / "trim-report.json").write_text(  # noqa: F821
    json.dumps({"before_bytes": before_bytes, "after_bytes": after_bytes}),
    encoding="utf-8",
)

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    debug=False,
    strip=False,
    upx=False,
    console=True,  # stdin/stdout pipes carry the protocol
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=NAME,
)


def _verify_pinned_copies() -> None:
    """Restore and verify the exact bytes of SHA-256-pinned fermion kernels in the bundle."""
    import hashlib

    root = Path(DISTPATH) / NAME / "_internal"  # noqa: F821

    def _check(entry) -> str | None:
        dest_name = entry[0]
        source = Path(entry[1])
        expected = _pinned_hash(source)
        if expected is None:
            return None
        target = root / dest_name
        if not target.is_file():
            return None
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        return None if actual == expected else dest_name

    broken = [name for entry in a.datas if (name := _check(entry))]
    for dest_name in broken:
        # Restore the exact source bytes; PyInstaller may have rewritten a header or
        # re-signed the copy, which invalidates fermion's SHA-256 pin.
        original = next(Path(entry[1]) for entry in a.datas if entry[0] == dest_name)
        target = root / dest_name
        target.unlink()
        _shutil.copy2(original, target)
        os.chmod(target, 0o755)

    remaining = [name for entry in a.datas if (name := _check(entry))]
    if remaining:
        raise SystemExit("Pinned fermion kernels were altered during the build: " + ", ".join(remaining))


_verify_pinned_copies()
