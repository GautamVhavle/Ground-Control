"""Unit tests for groundcontrol.system.paths."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from groundcontrol.system import paths


@pytest.fixture(autouse=True)
def _no_data_dir_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    """The suite-wide data-dir overrides (tests/conftest.py) would hide the default paths."""
    monkeypatch.delenv(paths.LOCAL_APPDATA_OVERRIDE_ENV, raising=False)
    monkeypatch.delenv(paths.ROAMING_APPDATA_OVERRIDE_ENV, raising=False)


# ---------------------------------------------------------------------------
# is_frozen
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_is_frozen_false_in_dev() -> None:
    assert not paths.is_frozen()


@pytest.mark.unit
def test_is_frozen_true_when_frozen_attr_set() -> None:
    with patch.object(sys, "frozen", True, create=True):
        assert paths.is_frozen()


# ---------------------------------------------------------------------------
# Dev mode paths
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_resolve_local_appdata_dir_dev_is_cache() -> None:
    result = paths.resolve_local_appdata_dir()
    assert result.name == "cache"
    # Must be derived from the repository root, not the CWD.
    assert (result.parent / "backend").exists()


@pytest.mark.unit
def test_resolve_roaming_appdata_dir_dev_is_config() -> None:
    result = paths.resolve_roaming_appdata_dir()
    assert result.name == "config"
    assert (result.parent / "backend").exists()


@pytest.mark.unit
def test_resolve_log_dir_dev_is_logs() -> None:
    result = paths.resolve_log_dir()
    assert result.name == "logs"
    assert (result.parent / "backend").exists()


@pytest.mark.unit
def test_resolve_db_path_dev_is_in_cache() -> None:
    result = paths.resolve_db_path()
    assert result.name == "groundcontrol.db"
    assert result.parent.name == "cache"


# ---------------------------------------------------------------------------
# Frozen (production) mode paths
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_resolve_local_appdata_dir_frozen_uses_env(tmp_path: Path) -> None:
    fake_local = str(tmp_path / "LocalAppData")
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "win32"),
        patch.dict("os.environ", {"LOCALAPPDATA": fake_local}),
    ):
        result = paths.resolve_local_appdata_dir()
    assert result == Path(fake_local) / paths.APP_NAME


@pytest.mark.unit
def test_resolve_roaming_appdata_dir_frozen_uses_env(tmp_path: Path) -> None:
    fake_roaming = str(tmp_path / "Roaming")
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "win32"),
        patch.dict("os.environ", {"APPDATA": fake_roaming}),
    ):
        result = paths.resolve_roaming_appdata_dir()
    assert result == Path(fake_roaming) / paths.APP_NAME


@pytest.mark.unit
def test_resolve_log_dir_frozen_is_under_local_appdata(tmp_path: Path) -> None:
    fake_local = str(tmp_path / "LocalAppData")
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "win32"),
        patch.dict("os.environ", {"LOCALAPPDATA": fake_local}),
    ):
        result = paths.resolve_log_dir()
    expected = Path(fake_local) / paths.APP_NAME / "logs"
    assert result == expected


@pytest.mark.unit
def test_resolve_db_path_frozen_is_under_roaming(tmp_path: Path) -> None:
    fake_roaming = str(tmp_path / "Roaming")
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "win32"),
        patch.dict("os.environ", {"APPDATA": fake_roaming}),
    ):
        result = paths.resolve_db_path()
    expected = Path(fake_roaming) / paths.APP_NAME / "groundcontrol.db"
    assert result == expected


# ---------------------------------------------------------------------------
# Data directory overrides
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("frozen", [True, False])
def test_local_override_replaces_the_local_root_and_derived_paths(
    tmp_path: Path, frozen: bool
) -> None:
    override = tmp_path / "local-root"
    with (
        patch.object(sys, "frozen", frozen, create=True),
        patch.dict("os.environ", {paths.LOCAL_APPDATA_OVERRIDE_ENV: str(override)}),
    ):
        assert paths.resolve_local_appdata_dir() == override
        assert paths.resolve_cache_dir() == override / "cache"
        assert paths.resolve_speech_models_dir() == override / "models" / "speech"
        if frozen:
            assert paths.resolve_log_dir() == override / "logs"


@pytest.mark.unit
def test_roaming_override_replaces_the_roaming_root_and_derived_paths(tmp_path: Path) -> None:
    override = tmp_path / "roaming-root"
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.dict("os.environ", {paths.ROAMING_APPDATA_OVERRIDE_ENV: str(override)}),
    ):
        assert paths.resolve_roaming_appdata_dir() == override
        assert paths.resolve_db_path() == override / "groundcontrol.db"
        assert paths.resolve_config_dir() == override / "config"


@pytest.mark.unit
def test_overrides_are_independent_of_each_other(tmp_path: Path) -> None:
    fake_local = str(tmp_path / "LocalAppData")
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "win32"),
        patch.dict(
            "os.environ",
            {
                "LOCALAPPDATA": fake_local,
                paths.ROAMING_APPDATA_OVERRIDE_ENV: str(tmp_path / "roaming-root"),
            },
        ),
    ):
        assert paths.resolve_local_appdata_dir() == Path(fake_local) / paths.APP_NAME


@pytest.mark.unit
@pytest.mark.parametrize("value", ["", "   "])
def test_unset_or_blank_overrides_fall_back_to_the_default(tmp_path: Path, value: str) -> None:
    fake_local = str(tmp_path / "LocalAppData")
    fake_roaming = str(tmp_path / "Roaming")
    env = {
        "LOCALAPPDATA": fake_local,
        "APPDATA": fake_roaming,
        paths.LOCAL_APPDATA_OVERRIDE_ENV: value,
        paths.ROAMING_APPDATA_OVERRIDE_ENV: value,
    }
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "win32"),
        patch.dict("os.environ", env),
    ):
        assert paths.resolve_local_appdata_dir() == Path(fake_local) / paths.APP_NAME
        assert paths.resolve_roaming_appdata_dir() == Path(fake_roaming) / paths.APP_NAME


@pytest.mark.unit
def test_relative_overrides_are_ignored_and_the_default_is_used(tmp_path: Path) -> None:
    fake_local = str(tmp_path / "LocalAppData")
    fake_roaming = str(tmp_path / "Roaming")
    env = {
        "LOCALAPPDATA": fake_local,
        "APPDATA": fake_roaming,
        paths.LOCAL_APPDATA_OVERRIDE_ENV: "relative\\local",
        paths.ROAMING_APPDATA_OVERRIDE_ENV: "..\\roaming",
    }
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "win32"),
        patch.dict("os.environ", env),
    ):
        assert paths.resolve_local_appdata_dir() == Path(fake_local) / paths.APP_NAME
        assert paths.resolve_roaming_appdata_dir() == Path(fake_roaming) / paths.APP_NAME


# ---------------------------------------------------------------------------
# Bundled model roots
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_bundled_model_roots_dev_adds_the_source_tree_after_the_cache(tmp_path: Path) -> None:
    cache_speech = tmp_path / "cache" / "models" / "speech"
    (cache_speech / "base").mkdir(parents=True)
    (cache_speech / "base" / "model.bin").write_bytes(b"")
    with patch.object(paths, "_repo_root", return_value=tmp_path):
        roots = paths.resolve_bundled_model_roots()
    assert roots == [cache_speech, tmp_path / "backend" / "_bundled_models"]


@pytest.mark.unit
def test_bundled_model_roots_dev_deduplicates_the_source_tree(tmp_path: Path) -> None:
    source_tree = tmp_path / "backend" / "_bundled_models"
    source_tree.mkdir(parents=True)
    with patch.object(paths, "_repo_root", return_value=tmp_path):
        roots = paths.resolve_bundled_model_roots()
    assert roots == [source_tree]


@pytest.mark.unit
def test_bundled_model_roots_frozen_is_only_the_install_dir(tmp_path: Path) -> None:
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "_MEIPASS", str(tmp_path / "_internal"), create=True),
    ):
        roots = paths.resolve_bundled_model_roots()
    assert roots == [tmp_path / "_internal" / "models" / "speech"]


# ---------------------------------------------------------------------------
# Phonon worker command
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_phonon_worker_command_frozen_uses_bundled_exe(tmp_path: Path) -> None:
    worker_exe = tmp_path / paths.PHONON_WORKER_DIR_NAME / paths.PHONON_WORKER_EXE_NAME
    worker_exe.parent.mkdir()
    worker_exe.write_bytes(b"")
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "executable", str(tmp_path / "ground-control-backend.exe")),
    ):
        assert paths.resolve_phonon_worker_command() == [str(worker_exe)]


@pytest.mark.unit
def test_phonon_worker_command_frozen_missing_exe_is_none(tmp_path: Path) -> None:
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "executable", str(tmp_path / "ground-control-backend.exe")),
    ):
        assert paths.resolve_phonon_worker_command() is None


@pytest.mark.unit
def test_phonon_worker_command_dev_uses_phonon_venv(tmp_path: Path) -> None:
    venv_python = paths._venv_python(tmp_path / paths.PHONON_DEV_VENV_NAME)
    venv_python.parent.mkdir(parents=True)
    venv_python.write_bytes(b"")
    with patch.object(paths, "_repo_root", return_value=tmp_path):
        command = paths.resolve_phonon_worker_command()
    assert command == [str(venv_python), "-m", paths.PHONON_WORKER_MODULE]


@pytest.mark.unit
def test_phonon_worker_command_dev_missing_venv_is_none(tmp_path: Path) -> None:
    with patch.object(paths, "_repo_root", return_value=tmp_path):
        assert paths.resolve_phonon_worker_command() is None


# ---------------------------------------------------------------------------
# Voice (Kokoro) model files and worker command
# ---------------------------------------------------------------------------


def _make_voice_model(root: Path, *, model: bool = True, voices: bool = True) -> Path:
    model_dir = root / paths.VOICE_MODEL_DIR_NAME
    model_dir.mkdir(parents=True)
    if model:
        (model_dir / paths.VOICE_MODEL_FILE).write_bytes(b"onnx")
    if voices:
        (model_dir / paths.VOICE_VOICES_FILE).write_bytes(b"npz")
    return model_dir


@pytest.mark.unit
def test_voice_model_files_found_in_first_complete_root(tmp_path: Path) -> None:
    incomplete = tmp_path / "primary"
    _make_voice_model(incomplete, voices=False)
    complete_dir = _make_voice_model(tmp_path / "source")
    with patch.object(
        paths, "resolve_bundled_model_roots", return_value=[incomplete, tmp_path / "source"]
    ):
        result = paths.resolve_voice_model_files()
    assert result == (
        complete_dir / paths.VOICE_MODEL_FILE,
        complete_dir / paths.VOICE_VOICES_FILE,
    )


@pytest.mark.unit
def test_voice_model_files_prefers_highest_priority_root(tmp_path: Path) -> None:
    first = _make_voice_model(tmp_path / "a")
    _make_voice_model(tmp_path / "b")
    with patch.object(
        paths, "resolve_bundled_model_roots", return_value=[tmp_path / "a", tmp_path / "b"]
    ):
        result = paths.resolve_voice_model_files()
    assert result is not None
    assert result[0] == first / paths.VOICE_MODEL_FILE


@pytest.mark.unit
def test_voice_model_files_missing_is_none(tmp_path: Path) -> None:
    _make_voice_model(tmp_path / "a", model=False)
    with patch.object(
        paths, "resolve_bundled_model_roots", return_value=[tmp_path / "a", tmp_path / "empty"]
    ):
        assert paths.resolve_voice_model_files() is None


@pytest.mark.unit
def test_voice_worker_command_frozen_uses_bundled_exe(tmp_path: Path) -> None:
    worker_exe = tmp_path / paths.VOICE_WORKER_DIR_NAME / paths.VOICE_WORKER_EXE_NAME
    worker_exe.parent.mkdir()
    worker_exe.write_bytes(b"")
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "executable", str(tmp_path / "ground-control-backend.exe")),
    ):
        assert paths.resolve_voice_worker_command() == [str(worker_exe)]


@pytest.mark.unit
def test_voice_worker_command_frozen_missing_exe_is_none(tmp_path: Path) -> None:
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "executable", str(tmp_path / "ground-control-backend.exe")),
    ):
        assert paths.resolve_voice_worker_command() is None


@pytest.mark.unit
def test_voice_worker_command_dev_uses_main_venv(tmp_path: Path) -> None:
    venv_python = paths._venv_python(tmp_path / paths.DEV_VENV_NAME)
    venv_python.parent.mkdir(parents=True)
    venv_python.write_bytes(b"")
    with patch.object(paths, "_repo_root", return_value=tmp_path):
        command = paths.resolve_voice_worker_command()
    assert command == [str(venv_python), "-m", paths.VOICE_WORKER_MODULE]


@pytest.mark.unit
def test_voice_worker_command_dev_missing_venv_is_none(tmp_path: Path) -> None:
    with patch.object(paths, "_repo_root", return_value=tmp_path):
        assert paths.resolve_voice_worker_command() is None


# ---------------------------------------------------------------------------
# macOS paths (Library layout, resource lookup, venv/worker names)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_resolve_local_appdata_dir_frozen_macos_uses_library_caches(tmp_path: Path) -> None:
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "darwin"),
        patch.object(paths, "_macos_home_library_dir", lambda name: tmp_path / name),
    ):
        result = paths.resolve_local_appdata_dir()
    assert result == tmp_path / "Caches" / paths.APP_NAME


@pytest.mark.unit
def test_resolve_roaming_appdata_dir_frozen_macos_uses_application_support(
    tmp_path: Path,
) -> None:
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "darwin"),
        patch.object(paths, "_macos_home_library_dir", lambda name: tmp_path / name),
    ):
        result = paths.resolve_roaming_appdata_dir()
    assert result == tmp_path / "Application Support" / paths.APP_NAME


@pytest.mark.unit
def test_resolve_log_dir_frozen_macos_uses_library_logs(tmp_path: Path) -> None:
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "darwin"),
        patch.object(paths, "_macos_home_library_dir", lambda name: tmp_path / name),
    ):
        result = paths.resolve_log_dir()
    assert result == tmp_path / "Logs" / paths.APP_NAME


@pytest.mark.unit
def test_resolve_db_path_frozen_macos_uses_application_support(tmp_path: Path) -> None:
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "darwin"),
        patch.object(paths, "_macos_home_library_dir", lambda name: tmp_path / name),
    ):
        result = paths.resolve_db_path()
    assert result == tmp_path / "Application Support" / paths.APP_NAME / "groundcontrol.db"


@pytest.mark.unit
def test_local_override_still_wins_on_frozen_macos(tmp_path: Path) -> None:
    override = tmp_path / "local-root"
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "darwin"),
        patch.dict("os.environ", {paths.LOCAL_APPDATA_OVERRIDE_ENV: str(override)}),
    ):
        assert paths.resolve_local_appdata_dir() == override
        assert paths.resolve_log_dir() == override / "logs"


@pytest.mark.unit
def test_macos_home_library_dir_appends_to_home(tmp_path: Path) -> None:
    with (
        patch.object(sys, "platform", "darwin"),
        patch.object(paths.Path, "home", return_value=tmp_path),
    ):
        result = paths._macos_home_library_dir("Caches")
    assert result == tmp_path / "Library" / "Caches"


@pytest.mark.unit
def test_venv_python_uses_bin_on_macos_and_posix() -> None:
    with patch.object(sys, "platform", "darwin"):
        assert paths._venv_python(Path("/repo/.venv")) == Path("/repo/.venv/bin/python")
    with patch.object(sys, "platform", "win32"):
        assert paths._venv_python(Path("C:/repo/.venv")) == Path("C:/repo/.venv/Scripts/python.exe")


@pytest.mark.unit
def test_worker_executable_names_match_platform(tmp_path: Path) -> None:
    mac_worker = tmp_path / paths.PHONON_WORKER_DIR_NAME / "ground-control-phonon-worker"
    mac_worker.parent.mkdir()
    mac_worker.write_bytes(b"")
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "darwin"),
        patch.object(sys, "executable", str(tmp_path / "ground-control-backend")),
        patch.object(paths, "PHONON_WORKER_EXE_NAME", "ground-control-phonon-worker"),
    ):
        assert paths.resolve_phonon_worker_command() == [str(mac_worker)]


@pytest.mark.unit
def test_frozen_worker_lookup_finds_tauri_resources_on_macos(tmp_path: Path) -> None:
    app = tmp_path / "Ground Control.app" / "Contents"
    exe_dir = app / "MacOS"
    exe_dir.mkdir(parents=True)
    worker = app / "Resources" / paths.VOICE_WORKER_DIR_NAME / "ground-control-voice-worker"
    worker.parent.mkdir(parents=True)
    worker.write_bytes(b"")
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "darwin"),
        patch.object(sys, "executable", str(exe_dir / "ground-control-backend")),
        patch.object(paths, "VOICE_WORKER_EXE_NAME", "ground-control-voice-worker"),
    ):
        assert paths.resolve_voice_worker_command() == [str(worker)]


@pytest.mark.unit
def test_frozen_bundled_models_dir_prefers_existing_macos_resource_dir(
    tmp_path: Path,
) -> None:
    app = tmp_path / "Ground Control.app" / "Contents"
    exe_dir = app / "MacOS"
    exe_dir.mkdir(parents=True)
    models_dir = app / "Resources" / "models" / "speech"
    models_dir.mkdir(parents=True)
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "platform", "darwin"),
        patch.object(sys, "executable", str(exe_dir / "ground-control-backend")),
    ):
        assert paths.resolve_bundled_models_dir() == models_dir
