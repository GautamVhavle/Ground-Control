"""Launch-at-login helpers for Windows (Registry Run key) and macOS (LaunchAgent).

Windows: registers or removes the Ground Control entry in
``HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run``. ``winreg`` is imported
inside each function so this module can be imported on other platforms.

macOS: writes or removes a per-user LaunchAgent at
``~/Library/LaunchAgents/com.groundcontrol.app.plist`` and loads/unloads it with ``launchctl``.
The agent runs the main ``Ground Control.app`` executable (never the sidecar interpreter).
"""

from __future__ import annotations

import importlib
import os
import plistlib
import subprocess
import sys
from pathlib import Path
from typing import Any, Final

from loguru import logger

_APP_NAME: str = "Ground Control"
_RUN_KEY_PATH: str = r"Software\Microsoft\Windows\CurrentVersion\Run"

_LAUNCH_AGENT_LABEL: Final = "com.groundcontrol.app"
_LAUNCHCTL: Final = "/bin/launchctl"
_PLIST_NAME: Final = f"{_LAUNCH_AGENT_LABEL}.plist"


def _is_windows() -> bool:
    """Return ``True`` when running on Windows."""
    return sys.platform == "win32"


def _is_macos() -> bool:
    """Return ``True`` when running on macOS."""
    return sys.platform == "darwin"


def _macos_bundle_executable(app_bundle: Path) -> Path | None:
    """Return the main executable inside *app_bundle*, or ``None`` when not found.

    Reads ``CFBundleExecutable`` from ``Contents/Info.plist`` first: the Tauri
    launcher's binary keeps the Cargo package name (``groundcontrol``), which is
    lowercase and differs from ``CFBundleName`` (``Ground Control``). Falls back to
    ``Contents/MacOS/Ground Control`` when the plist is missing or unreadable.
    """
    macos_dir = app_bundle / "Contents" / "MacOS"
    bundle_executable: object = None
    try:
        with (app_bundle / "Contents" / "Info.plist").open("rb") as handle:
            info = plistlib.load(handle)
        if isinstance(info, dict):
            bundle_executable = info.get("CFBundleExecutable")
    except (OSError, plistlib.InvalidFileException, ValueError) as exc:
        logger.debug("Could not read Info.plist for LaunchAgent path", error=str(exc))
    candidates: list[Path] = []
    if isinstance(bundle_executable, str) and bundle_executable.strip():
        candidates.append(macos_dir / bundle_executable.strip())
    candidates.append(macos_dir / _APP_NAME)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _get_app_executable() -> Path:
    """Return the path to the executable that should be registered for auto-start.

    Windows frozen: the Tauri launcher one directory up from the sidecar binary.
    macOS frozen: the main executable inside the enclosing ``Ground Control.app`` bundle
    (resolved via ``Contents/Info.plist`` ``CFBundleExecutable``), or
    ``sys.executable`` when not inside a bundle or the launcher cannot be found.
    Development: the Python interpreter path as a safe fallback.
    """
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable)
        if _is_macos():
            resolved = exe.resolve()
            for parent in resolved.parents:
                if parent.suffix == ".app":
                    bundle_binary = _macos_bundle_executable(parent)
                    return bundle_binary if bundle_binary is not None else exe
            return exe
        return exe.parent / f"{_APP_NAME}.exe"
    return Path(sys.executable)


def _launch_agent_plist_path() -> Path:
    """Return the per-user LaunchAgent plist path."""
    return Path.home() / "Library" / "LaunchAgents" / _PLIST_NAME


def _launch_agent_payload(executable: Path) -> dict[str, object]:
    """Return the LaunchAgent property-list payload for *executable*."""
    return {
        "Label": _LAUNCH_AGENT_LABEL,
        "ProgramArguments": [str(executable)],
        "RunAtLoad": True,
        "ProcessType": "Interactive",
    }


def _run_launchctl(arguments: list[str]) -> bool:
    """Run ``launchctl`` with *arguments*; return ``True`` on success."""
    try:
        result = subprocess.run(  # noqa: S603 - fixed system tool path, no user input
            [_LAUNCHCTL, *arguments],
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("launchctl failed", arguments=arguments, error=str(exc))
        return False
    if result.returncode != 0:
        logger.debug(
            "launchctl returned non-zero",
            arguments=arguments,
            returncode=result.returncode,
            stderr=result.stderr.strip(),
        )
        return False
    return True


def _set_macos_start_on_login(enabled: bool, exe_path: Path | None) -> None:
    """Create/remove the macOS LaunchAgent for launch-at-login."""
    plist_path = _launch_agent_plist_path()
    try:
        if enabled:
            resolved = exe_path or _get_app_executable()
            if exe_path is None and not getattr(sys, "frozen", False):
                logger.debug("startup_registration: skipped LaunchAgent in dev mode")
                return
            plist_path.parent.mkdir(parents=True, exist_ok=True)
            with plist_path.open("wb") as handle:
                plistlib.dump(_launch_agent_payload(resolved), handle)
            domain = f"gui/{os.getuid()}"
            _run_launchctl(["bootout", f"{domain}/{_LAUNCH_AGENT_LABEL}"])
            _run_launchctl(["bootstrap", domain, str(plist_path)])
            logger.info("Registered macOS LaunchAgent: {}", plist_path)
        else:
            domain = f"gui/{os.getuid()}"
            _run_launchctl(["bootout", f"{domain}/{_LAUNCH_AGENT_LABEL}"])
            if plist_path.exists():
                plist_path.unlink()
                logger.info("Unregistered macOS LaunchAgent: {}", plist_path)
    except OSError as exc:
        logger.error("Failed to update macOS LaunchAgent (enabled={})", enabled, error=str(exc))


def is_start_on_login_enabled() -> bool:
    """Return ``True`` if the auto-start registration exists for this user.

    Windows: the Registry Run value exists. macOS: the LaunchAgent plist exists.
    Always returns ``False`` on other platforms.
    """
    if not _is_windows():
        if _is_macos():
            try:
                return _launch_agent_plist_path().is_file()
            except OSError:
                return False
        return False

    winreg: Any = importlib.import_module("winreg")

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY_PATH) as key:
            winreg.QueryValueEx(key, _APP_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError:
        logger.warning("Failed to read startup registry key")
        return False


def set_start_on_login(enabled: bool, exe_path: Path | None = None) -> None:
    """Add or remove the per-user auto-start registration.

    Parameters
    ----------
    enabled:
        ``True`` to register; ``False`` to unregister.
    exe_path:
        Override the executable path written into the registration. Defaults to
        :func:`_get_app_executable`.

    Does nothing on unsupported platforms.
    """
    if not _is_windows():
        if _is_macos():
            _set_macos_start_on_login(enabled, exe_path)
        else:
            logger.debug("startup_registration: skipped (unsupported platform)")
        return

    winreg: Any = importlib.import_module("winreg")

    path = exe_path or _get_app_executable()

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            _RUN_KEY_PATH,
            access=winreg.KEY_SET_VALUE,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, _APP_NAME, 0, winreg.REG_SZ, str(path))
                logger.info("Registered auto-start: {}", path)
            else:
                try:
                    winreg.DeleteValue(key, _APP_NAME)
                    logger.info("Unregistered auto-start")
                except FileNotFoundError:
                    pass
    except OSError:
        logger.error("Failed to update startup registry key (enabled={})", enabled)
