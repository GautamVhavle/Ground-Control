"""Unit tests for groundcontrol.config._service."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from groundcontrol.config._repository import SettingsRepository
from groundcontrol.config._service import load_settings_from_db, save_settings_to_db
from groundcontrol.config.settings import (
    DEFAULT_VOICE_AGENT_PROMPT,
    AudioSettings,
    ClipboardSettings,
    GeneralSettings,
    LLMSettings,
    Settings,
    SpeechSettings,
    UpdateSettings,
)

if TYPE_CHECKING:
    from pathlib import Path

# ---------------------------------------------------------------------------
# load_settings_from_db
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_load_from_empty_db_returns_defaults(tmp_db_path: Path) -> None:
    s = load_settings_from_db(tmp_db_path)
    assert isinstance(s, Settings)
    assert s.llm.enabled is False
    assert s.general.start_on_login is False


@pytest.mark.unit
def test_load_migrates_previous_option_space_default(tmp_db_path: Path) -> None:
    import sys
    from unittest.mock import patch

    repo = SettingsRepository(tmp_db_path)
    repo.set("hotkeys", {"record_combination": "alt+space", "cancel_combination": None})

    with patch.object(sys, "platform", "darwin"):
        s = load_settings_from_db(tmp_db_path)
    assert s.hotkeys.record_combination == "alt"


@pytest.mark.unit
def test_load_applies_stored_section(tmp_db_path: Path) -> None:
    repo = SettingsRepository(tmp_db_path)
    repo.set("general", {"start_on_login": True, "start_minimized": False})

    s = load_settings_from_db(tmp_db_path)
    assert s.general.start_on_login is True


@pytest.mark.unit
def test_load_partial_section_fill(tmp_db_path: Path) -> None:
    repo = SettingsRepository(tmp_db_path)
    # Only store llm section.
    repo.set(
        "llm",
        {
            "enabled": True,
            "provider": "llama_cpp",
            "active_model_id": None,
            "prompt_template": "fix: {text}",
            "temperature": 0.5,
            "max_tokens": 512,
        },
    )

    s = load_settings_from_db(tmp_db_path)
    assert s.llm.enabled is True
    assert s.llm.temperature == 0.5
    # Sections not in DB keep their defaults.
    assert s.general.start_on_login is False


@pytest.mark.unit
def test_load_with_base_overlays_db_values(tmp_db_path: Path) -> None:
    base = Settings(debug=True, version="9.9.9")
    repo = SettingsRepository(tmp_db_path)
    repo.set(
        "speech",
        {
            "active_model_id": "whisper-base",
            "language": "fr",
            "vad_enabled": True,
            "vad_sensitivity": 0.7,
        },
    )

    s = load_settings_from_db(tmp_db_path, base=base)
    # DB overrides base section.
    assert s.speech.language == "fr"
    # Server-level fields from base are preserved.
    assert s.debug is True


@pytest.mark.unit
def test_load_with_base_no_db_sections_preserves_base(tmp_db_path: Path) -> None:
    base = Settings(general=GeneralSettings(start_on_login=True))
    s = load_settings_from_db(tmp_db_path, base=base)
    # Empty DB → base values are kept.
    assert s.general.start_on_login is True


# ---------------------------------------------------------------------------
# save_settings_to_db
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_save_persists_all_sections(tmp_db_path: Path) -> None:
    s = Settings(
        general=GeneralSettings(start_on_login=True),
        llm=LLMSettings(enabled=True),
    )
    save_settings_to_db(s, tmp_db_path)

    repo = SettingsRepository(tmp_db_path)
    stored = repo.get_all()
    assert "general" in stored
    assert stored["general"]["start_on_login"] is True
    assert "llm" in stored
    assert stored["llm"]["enabled"] is True


@pytest.mark.unit
def test_save_does_not_persist_server_fields(tmp_db_path: Path) -> None:
    s = Settings(host="0.0.0.0", port=9000, debug=True, version="2.0.0")
    save_settings_to_db(s, tmp_db_path)

    repo = SettingsRepository(tmp_db_path)
    stored = repo.get_all()
    # Server-level keys must not appear in the Settings table.
    assert "host" not in stored
    assert "port" not in stored
    assert "debug" not in stored
    assert "version" not in stored
    assert "allowed_origins" not in stored


# ---------------------------------------------------------------------------
# Full roundtrip
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_save_load_roundtrip(tmp_db_path: Path) -> None:
    original = Settings(
        audio=AudioSettings(sample_rate=44100, gain=2.0, noise_suppression=True),
        clipboard=ClipboardSettings(auto_paste=True, paste_delay_ms=200),
        speech=SpeechSettings(language="de", vad_sensitivity=0.8),
    )
    save_settings_to_db(original, tmp_db_path)
    restored = load_settings_from_db(tmp_db_path)

    assert restored.audio.sample_rate == 44100
    assert restored.audio.gain == 2.0
    assert restored.audio.noise_suppression is True
    assert restored.clipboard.auto_paste is True
    assert restored.clipboard.paste_delay_ms == 200
    assert restored.speech.language == "de"
    assert restored.speech.vad_sensitivity == 0.8


@pytest.mark.unit
def test_beam_size_roundtrips_through_repository(tmp_db_path: Path) -> None:
    save_settings_to_db(Settings(speech=SpeechSettings(beam_size=4)), tmp_db_path)
    assert load_settings_from_db(tmp_db_path).speech.beam_size == 4

    save_settings_to_db(Settings(speech=SpeechSettings(beam_size=None)), tmp_db_path)
    assert load_settings_from_db(tmp_db_path).speech.beam_size is None


@pytest.mark.unit
def test_load_speech_section_without_beam_size_defaults_to_auto(tmp_db_path: Path) -> None:
    SettingsRepository(tmp_db_path).set("speech", {"language": "fr"})
    assert load_settings_from_db(tmp_db_path).speech.beam_size is None


@pytest.mark.unit
def test_load_legacy_db_without_updates_section_uses_defaults(tmp_db_path: Path) -> None:
    SettingsRepository(tmp_db_path).set("general", {"start_minimized": True})
    s = load_settings_from_db(tmp_db_path)
    assert s.updates.auto_check is True
    assert s.updates.dismissed_version is None


@pytest.mark.unit
def test_load_invalid_dismissed_version_is_dropped_without_losing_other_settings(
    tmp_db_path: Path,
) -> None:
    repo = SettingsRepository(tmp_db_path)
    repo.set("general", {"start_minimized": True})
    repo.set("updates", {"auto_check": False, "dismissed_version": "v1/../bad"})

    s = load_settings_from_db(tmp_db_path)

    assert s.general.start_minimized is True
    assert s.updates.auto_check is False
    assert s.updates.dismissed_version is None


@pytest.mark.unit
def test_macos_migrates_legacy_16khz_capture_to_48khz(tmp_db_path: Path) -> None:
    SettingsRepository(tmp_db_path).set("audio", {"sample_rate": 16000})
    restored = load_settings_from_db(tmp_db_path)
    expected = 48000 if sys.platform == "darwin" else 16000
    assert restored.audio.sample_rate == expected


@pytest.mark.unit
def test_load_keeps_failing_for_other_invalid_updates_values(tmp_db_path: Path) -> None:
    SettingsRepository(tmp_db_path).set("updates", {"auto_check": "maybe"})
    with pytest.raises(ValidationError):
        load_settings_from_db(tmp_db_path)


@pytest.mark.unit
def test_updates_section_roundtrips_through_repository(tmp_db_path: Path) -> None:
    save_settings_to_db(
        Settings(updates=UpdateSettings(auto_check=False, dismissed_version="1.2.3")),
        tmp_db_path,
    )
    restored = load_settings_from_db(tmp_db_path)
    assert restored.updates.auto_check is False
    assert restored.updates.dismissed_version == "1.2.3"


# ---------------------------------------------------------------------------
# _sync_builtin_modes re-insertion tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_load_restores_missing_builtin_modes_when_llm_section_has_empty_modes(
    tmp_db_path: Path,
) -> None:
    """Prod regression: DB llm section with modes:[] must still yield all 6 built-in modes."""
    repo = SettingsRepository(tmp_db_path)
    repo.set(
        "llm",
        {
            "enabled": False,
            "provider": "llama_cpp",
            "active_model_id": None,
            "active_mode_id": "default",
            "modes": [],  # <- the broken prod state
            "prompt_template": "{text}",
            "temperature": 0.3,
            "max_tokens": 1024,
        },
    )

    s = load_settings_from_db(tmp_db_path)
    mode_ids = {m.id for m in s.llm.modes}
    assert {
        "default",
        "professional",
        "friendly",
        "casual",
        "technical",
        "ask_ai",
        "voice_agent",
    } == mode_ids


@pytest.mark.unit
def test_load_restores_partially_missing_builtin_modes(tmp_db_path: Path) -> None:
    """Only modes absent from the DB are re-inserted; existing ones are preserved."""

    repo = SettingsRepository(tmp_db_path)
    repo.set(
        "llm",
        {
            "enabled": False,
            "provider": "llama_cpp",
            "active_model_id": None,
            "active_mode_id": "default",
            "modes": [
                {
                    "id": "default",
                    "name": "Default",
                    "emoji": "📝",
                    "prompt_template": "{text}",
                    "is_builtin": True,
                    "is_favourite": True,  # user-set favourite - must be preserved
                    "is_pinned": True,
                    "sort_order": 0,
                }
            ],
            "prompt_template": "{text}",
            "temperature": 0.3,
            "max_tokens": 1024,
        },
    )

    s = load_settings_from_db(tmp_db_path)
    mode_ids = {m.id for m in s.llm.modes}
    assert {
        "default",
        "professional",
        "friendly",
        "casual",
        "technical",
        "ask_ai",
        "voice_agent",
    } == mode_ids

    # User-set favourite on "default" is preserved.
    default_mode = next(m for m in s.llm.modes if m.id == "default")
    assert default_mode.is_favourite is True


@pytest.mark.unit
def test_load_migrates_pre_rename_voice_agent_prompt(tmp_db_path: Path) -> None:
    settings = Settings()
    legacy_prompt = (
        "You are BLIMITLESS Voice Agent, a friendly and helpful assistant. Answer directly."
    )
    settings.voice_agent = settings.voice_agent.model_copy(update={"system_prompt": legacy_prompt})
    save_settings_to_db(settings, tmp_db_path)

    loaded = load_settings_from_db(tmp_db_path)

    assert loaded.voice_agent.system_prompt == DEFAULT_VOICE_AGENT_PROMPT


@pytest.mark.unit
def test_load_preserves_custom_voice_agent_prompt(tmp_db_path: Path) -> None:
    settings = Settings()
    custom = "You are Ground Control. Always answer in one short sentence."
    settings.voice_agent = settings.voice_agent.model_copy(update={"system_prompt": custom})
    save_settings_to_db(settings, tmp_db_path)

    loaded = load_settings_from_db(tmp_db_path)

    assert loaded.voice_agent.system_prompt == custom


# ---------------------------------------------------------------------------
# Registry sync tests
# ---------------------------------------------------------------------------
# Registry sync is best-effort and tested via integration tests.
# Unit tests are limited because they require mocking system calls that
# are imported dynamically at runtime. The implementation is straightforward:
# check registry state, compare with DB, and sync if needed. See the
# integration tests for real-world validation.
