"""Unit tests for groundcontrol.config.settings."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

import groundcontrol
from groundcontrol.config.settings import (
    SETTINGS_SECTIONS,
    AdvancedSettings,
    AudioSettings,
    ClipboardSettings,
    DownloadsSettings,
    GeneralSettings,
    LLMSettings,
    Settings,
    SpeechSettings,
    UpdateSettings,
    VoiceAgentSettings,
    get_settings,
    override_settings,
)

# ---------------------------------------------------------------------------
# Section model defaults
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_voice_agent_does_not_remember_the_last_image_by_default() -> None:
    assert VoiceAgentSettings().remember_last_image is False
    assert Settings().voice_agent.remember_last_image is False


@pytest.mark.unit
def test_general_settings_defaults() -> None:
    s = GeneralSettings()
    assert s.start_on_login is False
    assert s.start_minimized is False


@pytest.mark.unit
def test_speech_settings_defaults() -> None:
    s = SpeechSettings()
    assert s.active_model_id is None
    assert s.language == "en"
    assert s.vad_enabled is True
    assert s.vad_sensitivity == 0.5
    assert s.beam_size is None


@pytest.mark.unit
def test_llm_settings_defaults() -> None:
    s = LLMSettings()
    assert s.enabled is False
    assert s.provider == "llama_cpp"
    assert s.active_model_id is None
    assert s.temperature == 0.3
    assert s.max_tokens == 1024


@pytest.mark.unit
def test_audio_settings_defaults() -> None:
    s = AudioSettings()
    assert s.device_id is None
    assert s.sample_rate == 48000
    assert s.gain == 1.0
    assert s.noise_suppression is False


@pytest.mark.unit
def test_clipboard_settings_defaults() -> None:
    s = ClipboardSettings()
    assert s.auto_copy is True
    assert s.auto_paste is True
    assert s.paste_delay_ms == 50


@pytest.mark.unit
def test_downloads_settings_defaults() -> None:
    s = DownloadsSettings()
    assert s.custom_model_dir is None
    assert s.max_concurrent_downloads == 2


@pytest.mark.unit
def test_advanced_settings_defaults() -> None:
    s = AdvancedSettings()
    assert s.gpu_enabled is True
    assert s.cpu_threads == 4
    assert s.log_level == "INFO"


@pytest.mark.unit
def test_update_settings_defaults() -> None:
    s = UpdateSettings()
    assert s.auto_check is True
    assert s.dismissed_version is None
    assert Settings().updates == s


# ---------------------------------------------------------------------------
# Section model validators
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_speech_vad_sensitivity_bounds() -> None:
    with pytest.raises(ValidationError):
        SpeechSettings(vad_sensitivity=1.1)
    with pytest.raises(ValidationError):
        SpeechSettings(vad_sensitivity=-0.1)


@pytest.mark.unit
def test_speech_beam_size_bounds() -> None:
    assert SpeechSettings(beam_size=None).beam_size is None
    assert SpeechSettings(beam_size=1).beam_size == 1
    assert SpeechSettings(beam_size=10).beam_size == 10
    with pytest.raises(ValidationError):
        SpeechSettings(beam_size=0)
    with pytest.raises(ValidationError):
        SpeechSettings(beam_size=11)


@pytest.mark.unit
def test_audio_sample_rate_bounds() -> None:
    with pytest.raises(ValidationError):
        AudioSettings(sample_rate=7999)
    with pytest.raises(ValidationError):
        AudioSettings(sample_rate=48001)


@pytest.mark.unit
def test_advanced_log_level_uppercased() -> None:
    s = AdvancedSettings(log_level="debug")
    assert s.log_level == "DEBUG"


@pytest.mark.unit
def test_advanced_log_level_invalid() -> None:
    with pytest.raises(ValidationError):
        AdvancedSettings(log_level="VERBOSE")


@pytest.mark.unit
@pytest.mark.parametrize(
    "version", ["1.2.3", "1.4.0", "2.0.0-rc.1", "1.0.0-rc.1+build.5", "1" + "a" * 63]
)
def test_update_dismissed_version_accepts_valid(version: str) -> None:
    assert UpdateSettings(dismissed_version=version).dismissed_version == version


@pytest.mark.unit
@pytest.mark.parametrize(
    "version",
    [
        "",
        ".1",
        "v1.0",
        "1" + "a" * 64,
        "1.0 0",
        "../1.0",
        "1.0/x",
        "1.0\n",
        "v1.0;rm",
        "1.0\u00e9",
    ],
)
def test_update_dismissed_version_rejects_invalid(version: str) -> None:
    with pytest.raises(ValidationError):
        UpdateSettings(dismissed_version=version)


@pytest.mark.unit
def test_llm_temperature_bounds() -> None:
    with pytest.raises(ValidationError):
        LLMSettings(temperature=2.1)
    with pytest.raises(ValidationError):
        LLMSettings(temperature=-0.1)


@pytest.mark.unit
def test_llm_max_tokens_bounds() -> None:
    with pytest.raises(ValidationError):
        LLMSettings(max_tokens=0)
    with pytest.raises(ValidationError):
        LLMSettings(max_tokens=16385)


# ---------------------------------------------------------------------------
# Top-level Settings defaults
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_settings_defaults() -> None:
    s = Settings()
    assert s.host == "127.0.0.1"
    assert s.port == 8741
    assert s.debug is False
    assert s.version == groundcontrol.__version__
    assert "http://localhost:1420" in s.allowed_origins
    assert "tauri://localhost" in s.allowed_origins


@pytest.mark.unit
def test_settings_llm_disabled_by_default() -> None:
    s = Settings()
    assert s.llm.enabled is False


@pytest.mark.unit
def test_settings_port_validation() -> None:
    with pytest.raises(ValidationError):
        Settings(port=80)


@pytest.mark.unit
def test_settings_port_upper_bound() -> None:
    with pytest.raises(ValidationError):
        Settings(port=65536)


@pytest.mark.unit
def test_settings_sections_tuple_contents() -> None:
    assert "general" in SETTINGS_SECTIONS
    assert "speech" in SETTINGS_SECTIONS
    assert "llm" in SETTINGS_SECTIONS
    assert "audio" in SETTINGS_SECTIONS
    assert "clipboard" in SETTINGS_SECTIONS
    assert "downloads" in SETTINGS_SECTIONS
    assert "advanced" in SETTINGS_SECTIONS
    assert "updates" in SETTINGS_SECTIONS


# ---------------------------------------------------------------------------
# Singleton behaviour
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_get_settings_returns_singleton() -> None:
    s1 = get_settings()
    s2 = get_settings()
    assert s1 is s2


@pytest.mark.unit
def test_override_settings_replaces_singleton() -> None:
    custom = Settings(debug=True)
    override_settings(custom)
    assert get_settings() is custom


@pytest.mark.unit
def test_get_settings_creates_instance_if_none() -> None:
    import groundcontrol.config.settings as _mod

    _mod._settings = None
    s = get_settings()
    assert isinstance(s, Settings)
