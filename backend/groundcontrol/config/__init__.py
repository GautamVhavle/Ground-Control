"""Configuration management via Pydantic Settings.

Exported symbols
----------------
Settings
    Pydantic Settings model with sections for every subsystem.
get_settings
    Returns (or creates) the process-wide Settings singleton.
override_settings
    Replaces the singleton - for test use only.
load_settings_from_db
    Populate Settings from the SQLite Settings table at bootstrap.
save_settings_to_db
    Persist all Settings sections to the SQLite Settings table.
get_settings_dep
    FastAPI dependency that returns the current Settings singleton.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from groundcontrol.config._service import load_settings_from_db, save_settings_to_db
from groundcontrol.config.settings import (
    ASK_AI_MODE_ID,
    CONTEXT_MODE_IDS,
    DEFAULT_VOICE_AGENT_PROMPT,
    SETTINGS_SECTIONS,
    VOICE_AGENT_MODE_ID,
    AdvancedSettings,
    AudioSettings,
    ClipboardSettings,
    CorrectionSettings,
    DownloadsSettings,
    GeneralSettings,
    HotkeySettings,
    LLMSettings,
    Settings,
    SpeechSettings,
    UpdateSettings,
    VoiceAgentSettings,
    get_settings,
    override_settings,
)

__all__ = [  # noqa: RUF022
    # Settings model and section models
    "Settings",
    "GeneralSettings",
    "SpeechSettings",
    "LLMSettings",
    "CorrectionSettings",
    "AudioSettings",
    "ClipboardSettings",
    "DownloadsSettings",
    "AdvancedSettings",
    "HotkeySettings",
    "UpdateSettings",
    "VoiceAgentSettings",
    "SETTINGS_SECTIONS",
    # Mode ids
    "ASK_AI_MODE_ID",
    "VOICE_AGENT_MODE_ID",
    "CONTEXT_MODE_IDS",
    "DEFAULT_VOICE_AGENT_PROMPT",
    # Singleton accessors
    "get_settings",
    "override_settings",
    # Persistence
    "load_settings_from_db",
    "save_settings_to_db",
    # FastAPI dependency
    "get_settings_dep",
    "SettingsDep",
]


def get_settings_dep() -> Settings:
    """FastAPI dependency that returns the process-wide Settings singleton."""
    return get_settings()


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
