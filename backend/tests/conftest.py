"""Shared test fixtures."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Generator

# Tests must never touch the developer's real database, settings or models. Without an override
# the dev data root is <repo>/cache, which a PATCH /api/settings test would overwrite (this wiped
# a developer's LLM credentials). Set before any test module imports groundcontrol.
_TEST_DATA_ROOT = Path(tempfile.mkdtemp(prefix="ground-control-tests-"))
os.environ["GROUNDCONTROL_LOCAL_APPDATA_DIR"] = str(_TEST_DATA_ROOT / "local")
os.environ["GROUNDCONTROL_ROAMING_APPDATA_DIR"] = str(_TEST_DATA_ROOT / "roaming")


@pytest.fixture(autouse=True)
def reset_settings_singleton() -> Generator[None, None, None]:
    """Restore the settings singleton to its pre-test value after every test."""
    import groundcontrol.config.settings as _mod

    original = _mod._settings
    yield
    _mod._settings = original


@pytest.fixture(autouse=True)
def reset_service_manager_singleton() -> Generator[None, None, None]:
    """Restore the service manager singleton to its pre-test value after every test."""
    import groundcontrol.service as _mod

    original = _mod._service_manager
    yield
    _mod._service_manager = original


@pytest.fixture(autouse=True)
def reset_audio_singletons() -> Generator[None, None, None]:
    """Restore audio device manager and capture engine singletons after every test."""
    import groundcontrol.audio as _mod

    original_manager = _mod._device_manager
    original_engine = _mod._capture_engine
    yield
    _mod._device_manager = original_manager
    _mod._capture_engine = original_engine


@pytest.fixture(autouse=True)
def reset_vad_singleton() -> Generator[None, None, None]:
    """Restore the VAD singleton to its pre-test value after every test."""
    import groundcontrol.vad as _mod

    original = _mod._vad
    yield
    _mod._vad = original


@pytest.fixture(autouse=True)
def reset_speech_singleton() -> Generator[None, None, None]:
    """Restore the speech engine singleton to its pre-test value after every test."""
    import groundcontrol.speech as _mod

    original = _mod._speech_engine
    yield
    _mod._speech_engine = original


@pytest.fixture(autouse=True)
def reset_pipeline_singleton() -> Generator[None, None, None]:
    """Restore the pipeline singleton to its pre-test value after every test."""
    import groundcontrol.pipeline as _mod

    original = _mod._pipeline
    yield
    _mod._pipeline = original


@pytest.fixture(autouse=True)
def reset_download_manager_singleton() -> Generator[None, None, None]:
    """Restore the download manager singleton to its pre-test value after every test."""
    import groundcontrol.downloads as _mod

    original = _mod._download_manager
    yield
    _mod._download_manager = original


@pytest.fixture(autouse=True)
def reset_hotkey_singleton() -> Generator[None, None, None]:
    """Restore the hotkey manager singleton to its pre-test value after every test."""
    import groundcontrol.hotkeys as _mod

    original = _mod._hotkey_manager
    yield
    _mod._hotkey_manager = original


@pytest.fixture(autouse=True)
def reset_model_registry_singleton() -> Generator[None, None, None]:
    """Restore the model registry singleton to its pre-test value after every test."""
    import groundcontrol.models as _mod

    original = _mod._model_registry
    yield
    _mod._model_registry = original


@pytest.fixture(autouse=True)
def reset_llm_provider_singleton() -> Generator[None, None, None]:
    """Restore the LLM provider singleton to its pre-test value after every test."""
    import groundcontrol.llm as _mod

    original = _mod._llm_provider
    yield
    _mod._llm_provider = original


@pytest.fixture(autouse=True)
def reset_database_manager_singleton() -> Generator[None, None, None]:
    """Restore the database manager singleton to its pre-test value after every test."""
    import groundcontrol.database as _mod

    original = _mod._database_manager
    yield
    _mod._database_manager = original


@pytest.fixture
def tmp_db_path(tmp_path: Path) -> Path:
    """Return a path to a temporary SQLite database that does not yet exist."""
    return tmp_path / "test.db"
