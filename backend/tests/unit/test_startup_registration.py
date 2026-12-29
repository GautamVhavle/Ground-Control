"""Unit tests for Windows startup registration helpers."""

from __future__ import annotations

import plistlib
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import groundcontrol.system.startup_registration as _mod

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_winreg_mock() -> MagicMock:
    """Return a MagicMock shaped like the winreg module.

    MagicMock auto-supports the context manager protocol on nested mocks, so
    ``winreg.OpenKey.return_value.__enter__.return_value`` is the ``key`` handle
    inside the ``with`` block.
    """
    winreg = MagicMock()
    winreg.HKEY_CURRENT_USER = 0x80000001
    winreg.KEY_SET_VALUE = 0x0002
    winreg.REG_SZ = 1
    return winreg


# ---------------------------------------------------------------------------
# _is_windows
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_is_windows_true_on_win32() -> None:
    with patch.object(sys, "platform", "win32"):
        assert _mod._is_windows() is True


@pytest.mark.unit
def test_is_windows_false_on_linux() -> None:
    with patch.object(sys, "platform", "linux"):
        assert _mod._is_windows() is False


# ---------------------------------------------------------------------------
# _get_app_executable
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.skipif(sys.platform != "win32", reason="Windows path semantics")
def test_get_app_executable_frozen_returns_launcher() -> None:
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "executable", r"C:\Program Files\Ground Control\sidecar.exe"),
    ):
        result = _mod._get_app_executable()
    assert result == Path(r"C:\Program Files\Ground Control\Ground Control.exe")


@pytest.mark.unit
def test_get_app_executable_dev_returns_python() -> None:
    frozen_was = getattr(sys, "frozen", None)
    try:
        if hasattr(sys, "frozen"):
            del sys.frozen  # type: ignore[attr-defined]
        result = _mod._get_app_executable()
    finally:
        if frozen_was is not None:
            sys.frozen = frozen_was  # type: ignore[attr-defined]
    assert result == Path(sys.executable)


# ---------------------------------------------------------------------------
# is_start_on_login_enabled - non-Windows fast-path
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_is_enabled_returns_false_on_non_windows() -> None:
    with (
        patch.object(_mod, "_is_windows", return_value=False),
        patch.object(_mod, "_is_macos", return_value=False),
    ):
        assert _mod.is_start_on_login_enabled() is False


# ---------------------------------------------------------------------------
# is_start_on_login_enabled - Windows paths
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_is_enabled_true_when_key_exists() -> None:
    winreg = _make_winreg_mock()
    winreg.QueryValueEx.return_value = (r"C:\App\Ground Control.exe", 1)

    with patch.object(_mod, "_is_windows", return_value=True):
        with patch.dict("sys.modules", {"winreg": winreg}):
            result = _mod.is_start_on_login_enabled()

    assert result is True


@pytest.mark.unit
def test_is_enabled_false_when_key_missing() -> None:
    winreg = _make_winreg_mock()
    winreg.QueryValueEx.side_effect = FileNotFoundError

    with patch.object(_mod, "_is_windows", return_value=True):
        with patch.dict("sys.modules", {"winreg": winreg}):
            result = _mod.is_start_on_login_enabled()

    assert result is False


@pytest.mark.unit
def test_is_enabled_false_on_os_error() -> None:
    winreg = _make_winreg_mock()
    winreg.OpenKey.side_effect = OSError("access denied")

    with patch.object(_mod, "_is_windows", return_value=True):
        with patch.dict("sys.modules", {"winreg": winreg}):
            result = _mod.is_start_on_login_enabled()

    assert result is False


# ---------------------------------------------------------------------------
# set_start_on_login - non-Windows fast-path
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_set_skips_on_non_windows() -> None:
    with (
        patch.object(_mod, "_is_windows", return_value=False),
        patch.object(_mod, "_is_macos", return_value=False),
    ):
        _mod.set_start_on_login(True)  # must not raise or call winreg


# ---------------------------------------------------------------------------
# set_start_on_login - Windows enable path
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_set_enabled_writes_registry_value() -> None:
    winreg = _make_winreg_mock()
    exe = Path(r"C:\App\Ground Control.exe")

    with patch.object(_mod, "_is_windows", return_value=True):
        with patch.dict("sys.modules", {"winreg": winreg}):
            _mod.set_start_on_login(True, exe_path=exe)

    # key inside `with` block is OpenKey.return_value.__enter__.return_value
    key_handle = winreg.OpenKey.return_value.__enter__.return_value
    winreg.SetValueEx.assert_called_once_with(
        key_handle,
        _mod._APP_NAME,
        0,
        winreg.REG_SZ,
        str(exe),
    )


# ---------------------------------------------------------------------------
# set_start_on_login - Windows disable path
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_set_disabled_deletes_registry_value() -> None:
    winreg = _make_winreg_mock()

    with patch.object(_mod, "_is_windows", return_value=True):
        with patch.dict("sys.modules", {"winreg": winreg}):
            _mod.set_start_on_login(False)

    winreg.DeleteValue.assert_called_once()


@pytest.mark.unit
def test_set_disabled_ignores_missing_key() -> None:
    winreg = _make_winreg_mock()
    winreg.DeleteValue.side_effect = FileNotFoundError

    with patch.object(_mod, "_is_windows", return_value=True):
        with patch.dict("sys.modules", {"winreg": winreg}):
            _mod.set_start_on_login(False)  # must not raise


@pytest.mark.unit
def test_set_logs_on_os_error() -> None:
    winreg = _make_winreg_mock()
    winreg.OpenKey.side_effect = OSError("access denied")

    with patch.object(_mod, "_is_windows", return_value=True):
        with patch.dict("sys.modules", {"winreg": winreg}):
            _mod.set_start_on_login(True)  # must not raise


# ---------------------------------------------------------------------------
# set_start_on_login - custom exe_path defaults to _get_app_executable
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_set_uses_get_app_executable_when_no_path_given() -> None:
    winreg = _make_winreg_mock()
    custom_exe = Path(r"C:\Resolved\Ground Control.exe")

    with patch.object(_mod, "_is_windows", return_value=True):
        with patch.object(_mod, "_get_app_executable", return_value=custom_exe):
            with patch.dict("sys.modules", {"winreg": winreg}):
                _mod.set_start_on_login(True)

    winreg.SetValueEx.assert_called_once_with(
        winreg.OpenKey.return_value.__enter__.return_value,
        _mod._APP_NAME,
        0,
        winreg.REG_SZ,
        str(custom_exe),
    )


# ---------------------------------------------------------------------------
# macOS LaunchAgent
# ---------------------------------------------------------------------------


@pytest.fixture
def mac_plist_path(tmp_path: Path) -> Path:
    return tmp_path / "Library" / "LaunchAgents" / "com.groundcontrol.app.plist"


@pytest.fixture
def launchctl_calls(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    calls: list[list[str]] = []
    monkeypatch.setattr(_mod, "_run_launchctl", lambda args: calls.append(list(args)) or True)
    return calls


@pytest.mark.unit
def test_get_app_executable_frozen_macos_returns_app_bundle_binary(tmp_path: Path) -> None:
    macos_dir = tmp_path / "Ground Control.app" / "Contents" / "MacOS"
    macos_dir.mkdir(parents=True)
    app_binary = macos_dir / "Ground Control"
    app_binary.write_bytes(b"")
    sidecar = macos_dir / "ground-control-backend"
    sidecar.write_bytes(b"")
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(_mod, "_is_macos", return_value=True),
        patch.object(sys, "executable", str(sidecar)),
    ):
        result = _mod._get_app_executable()
    assert result.name == "Ground Control"
    assert result.parent.name == "MacOS"
    assert result.parent.parent.name == "Contents"


@pytest.mark.unit
def test_get_app_executable_frozen_macos_prefers_info_plist_bundle_executable(
    tmp_path: Path,
) -> None:
    contents = tmp_path / "Ground Control.app" / "Contents"
    macos_dir = contents / "MacOS"
    macos_dir.mkdir(parents=True)
    launcher = macos_dir / "groundcontrol"
    launcher.write_bytes(b"")
    sidecar = macos_dir / "ground-control-backend"
    sidecar.write_bytes(b"")
    with (contents / "Info.plist").open("wb") as handle:
        plistlib.dump(
            {"CFBundleExecutable": "groundcontrol", "CFBundleName": "Ground Control"}, handle
        )
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(_mod, "_is_macos", return_value=True),
        patch.object(sys, "executable", str(sidecar)),
    ):
        result = _mod._get_app_executable()
    assert result == launcher


@pytest.mark.unit
def test_get_app_executable_frozen_macos_falls_back_when_plist_unreadable(tmp_path: Path) -> None:
    macos_dir = tmp_path / "Ground Control.app" / "Contents" / "MacOS"
    macos_dir.mkdir(parents=True)
    launcher = macos_dir / "Ground Control"
    launcher.write_bytes(b"")
    sidecar = macos_dir / "ground-control-backend"
    sidecar.write_bytes(b"")
    (tmp_path / "Ground Control.app" / "Contents" / "Info.plist").write_bytes(b"not a plist")
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(_mod, "_is_macos", return_value=True),
        patch.object(sys, "executable", str(sidecar)),
    ):
        result = _mod._get_app_executable()
    assert result == launcher


@pytest.mark.unit
def test_get_app_executable_frozen_macos_returns_sidecar_when_no_launcher(tmp_path: Path) -> None:
    macos_dir = tmp_path / "Ground Control.app" / "Contents" / "MacOS"
    macos_dir.mkdir(parents=True)
    sidecar = macos_dir / "ground-control-backend"
    sidecar.write_bytes(b"")
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(_mod, "_is_macos", return_value=True),
        patch.object(sys, "executable", str(sidecar)),
    ):
        result = _mod._get_app_executable()
    assert result == sidecar


@pytest.mark.unit
def test_macos_set_enabled_writes_launch_agent_plist(
    mac_plist_path: Path,
    launchctl_calls: list[list[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_mod, "_is_macos", lambda: True)
    monkeypatch.setattr(_mod, "_is_windows", lambda: False)
    monkeypatch.setattr(_mod, "_launch_agent_plist_path", lambda: mac_plist_path)

    exe = Path("/Applications/Ground Control.app/Contents/MacOS/Ground Control")
    _mod.set_start_on_login(True, exe_path=exe)

    assert mac_plist_path.is_file()
    payload = plistlib.loads(mac_plist_path.read_bytes())
    assert payload["Label"] == "com.groundcontrol.app"
    assert payload["ProgramArguments"] == [str(exe)]
    assert payload["RunAtLoad"] is True
    assert any(call[0] == "bootstrap" for call in launchctl_calls)


@pytest.mark.unit
def test_macos_set_disabled_removes_plist_and_boots_out(
    mac_plist_path: Path,
    launchctl_calls: list[list[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mac_plist_path.parent.mkdir(parents=True)
    mac_plist_path.write_bytes(b"plist")
    monkeypatch.setattr(_mod, "_is_macos", lambda: True)
    monkeypatch.setattr(_mod, "_is_windows", lambda: False)
    monkeypatch.setattr(_mod, "_launch_agent_plist_path", lambda: mac_plist_path)

    _mod.set_start_on_login(False)

    assert not mac_plist_path.exists()
    assert any(
        call[:2] == ["bootout", f"gui/{_mod.os.getuid()}/com.groundcontrol.app"]
        for call in launchctl_calls
    )


@pytest.mark.unit
def test_macos_is_enabled_detects_launch_agent(
    mac_plist_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_mod, "_is_macos", lambda: True)
    monkeypatch.setattr(_mod, "_launch_agent_plist_path", lambda: mac_plist_path)
    assert _mod.is_start_on_login_enabled() is False

    mac_plist_path.parent.mkdir(parents=True)
    mac_plist_path.write_bytes(b"plist")
    assert _mod.is_start_on_login_enabled() is True


@pytest.mark.unit
def test_macos_dev_mode_skips_launch_agent(
    mac_plist_path: Path,
    launchctl_calls: list[list[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_mod, "_is_macos", lambda: True)
    monkeypatch.setattr(_mod, "_is_windows", lambda: False)
    monkeypatch.setattr(_mod, "_launch_agent_plist_path", lambda: mac_plist_path)
    monkeypatch.delattr(sys, "frozen", raising=False)

    _mod.set_start_on_login(True)

    assert not mac_plist_path.exists()
    assert launchctl_calls == []
