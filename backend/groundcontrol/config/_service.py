"""Settings persistence service - bridges Pydantic Settings and SQLite storage."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Any

from loguru import logger
from pydantic import BaseModel, ValidationError

from groundcontrol.config._repository import SettingsRepository
from groundcontrol.config.settings import (
    DEFAULT_VOICE_AGENT_PROMPT,
    SETTINGS_SECTIONS,
    Settings,
    _default_modes,
)

if TYPE_CHECKING:
    from pathlib import Path


def _build_section_models() -> dict[str, type[BaseModel]]:
    """Build a mapping of section name → Pydantic model class from Settings.model_fields.

    ``field.annotation`` is typed as ``type[Any] | None`` in pydantic v2's FieldInfo;
    we filter out ``None`` values and assert each annotation is a BaseModel subclass.
    """
    result: dict[str, type[BaseModel]] = {}
    for name, field in Settings.model_fields.items():
        if name not in SETTINGS_SECTIONS:
            continue
        annotation = field.annotation
        if annotation is None:
            continue  # pragma: no cover - all section fields have explicit annotations
        if not issubclass(annotation, BaseModel):  # type: ignore[arg-type]
            continue  # pragma: no cover - section fields are always BaseModel subclasses
        result[name] = annotation
    return result


# Derived once at import time; safe because Settings.model_fields is immutable.
_SECTION_MODELS: dict[str, type[BaseModel]] = _build_section_models()


def _sync_registry_with_db(db_path: Path, settings: Settings) -> None:
    """Synchronize the database's start_on_login setting with the OS login item.

    On app startup, check if the platform auto-start registration (Windows Registry Run
    value or macOS LaunchAgent) matches the database state. If they differ, update the
    database to reflect the true OS state. This handles cases where the registration was
    modified externally or the database was restored from a backup without syncing.

    Parameters
    ----------
    db_path:
        Path to the SQLite database file.
    settings:
        The Settings instance to update if needed.
    """
    if sys.platform not in ("win32", "darwin"):
        return  # No OS login-item sync needed on other platforms

    from loguru import logger

    try:
        # Lazy import so mocks work correctly in tests.
        from groundcontrol.system import startup_registration

        registry_enabled = startup_registration.is_start_on_login_enabled()
        db_enabled = settings.general.start_on_login

        if registry_enabled != db_enabled:
            logger.info(
                "Syncing start_on_login: registry={}, db={} → updating db",
                registry=registry_enabled,
                db=db_enabled,
            )
            # Update the general settings with corrected registry state.
            # Use model_copy to handle potential model config frozen fields.
            settings.general = settings.general.model_copy(
                update={"start_on_login": registry_enabled}
            )

            # Persist the correction to the database.
            repo = SettingsRepository(db_path)
            current = repo.get_all()
            if "general" not in current:
                current["general"] = {}
            current["general"]["start_on_login"] = registry_enabled
            repo.set_all(current)
    except Exception as exc:
        # Log but do not fail startup; registry sync is best-effort.
        logger.warning(
            "Registry sync for start_on_login failed",
            error=str(exc),
            exc_type=type(exc).__name__,
        )


def _sync_builtin_modes(settings: Settings) -> None:
    """Synchronize built-in LLM modes with their factory defaults.

    Ensures all built-in modes have the correct attributes (name, emoji, prompt_template,
    is_pinned, sort_order) even if they were previously stored with different values.
    This allows shipping updates to built-in mode metadata without requiring migrations.

    Also ensures that any built-in modes missing from the stored list are re-inserted
    (e.g. after a fresh prod install where the DB had no LLM section, or if a built-in
    was accidentally absent from a previous serialisation).
    """
    defaults = {m.id: m for m in _default_modes()}
    existing_ids = {mode.id for mode in settings.llm.modes}

    # Update attributes on existing built-in modes.
    for i, mode in enumerate(settings.llm.modes):
        if mode.is_builtin and mode.id in defaults:
            default = defaults[mode.id]
            # Update immutable fields from defaults; preserve user-edited custom fields.
            settings.llm.modes[i] = mode.model_copy(
                update={
                    "name": default.name,
                    "emoji": default.emoji,
                    "prompt_template": default.prompt_template,
                    "is_pinned": default.is_pinned,
                    "sort_order": default.sort_order,
                }
            )

    # Re-insert any built-in modes that are completely absent from the stored list.
    # This handles: fresh prod installs, databases that never persisted modes,
    # or any case where built-in modes were lost from the serialised settings.
    for default_mode in _default_modes():
        if default_mode.id not in existing_ids:
            settings.llm.modes.append(default_mode)


def _validate_stored_section(section: str, raw: Any) -> BaseModel:
    """Validate one stored section; an invalid ``updates.dismissed_version`` becomes ``None``.

    Only the DB load path is lenient so a hand-edited or legacy value cannot discard
    every stored setting. The PATCH path still rejects such values.
    """
    model_cls = _SECTION_MODELS[section]
    try:
        return model_cls.model_validate(raw)
    except ValidationError as exc:
        only_dismissed = all(err["loc"] == ("dismissed_version",) for err in exc.errors())
        if section != "updates" or not isinstance(raw, dict) or not only_dismissed:
            raise
        logger.warning(
            "Ignoring invalid stored dismissed_version",
            value=repr(raw.get("dismissed_version"))[:32],
        )
        return model_cls.model_validate({**raw, "dismissed_version": None})


def load_settings_from_db(db_path: Path, base: Settings | None = None) -> Settings:
    """Return a :class:`Settings` instance populated from SQLite.

    Values stored in the database override Pydantic defaults but are themselves
    overridden by environment variables (because :class:`Settings` is a
    ``BaseSettings`` subclass and env vars take top priority).

    Synchronizes the database state with the OS login item (Windows registry or macOS
    LaunchAgent) so the app's understanding of "start on login" matches reality.

    Parameters
    ----------
    db_path:
        Path to the SQLite database file.  Created if absent.
    base:
        Optional base settings to overlay database values onto.  When ``None``
        a fresh ``Settings()`` instance is used (env vars still apply).
    """
    repo = SettingsRepository(db_path)
    stored = repo.get_all()

    # Build keyword arguments for each section found in the database.
    section_kwargs: dict[str, BaseModel] = {}
    for section in SETTINGS_SECTIONS:
        if section in stored:
            section_kwargs[section] = _validate_stored_section(section, stored[section])

    if base is None:
        result = Settings(**section_kwargs)  # type: ignore[arg-type]
    else:
        # Overlay stored sections onto the provided base instance.
        merged: dict[str, Any] = base.model_dump()
        for section, value in section_kwargs.items():
            merged[section] = value.model_dump()
        result = Settings(**merged)  # type: ignore[arg-type]

    # Sync the database's start_on_login setting with the OS login item.
    # On first run or after external changes, this keeps the database aligned.
    _sync_registry_with_db(db_path, result)

    # Sync built-in modes with their factory defaults (ensures new attributes ship correctly).
    _sync_builtin_modes(result)

    # Migrate the previous macOS default (Option+Space) to the new bare-Option hold-to-talk
    # default. Users who want a different shortcut can still record one in Settings.
    if sys.platform == "darwin" and result.hotkeys.record_combination == "alt+space":
        result.hotkeys = result.hotkeys.model_copy(update={"record_combination": "alt"})

    # Apple's native Foundation Models are the preferred zero-download polish engine
    # on eligible Macs. Older automatic settings migrate in memory; ineligible Macs fall
    # back to the installed Qwen model at runtime.
    if sys.platform == "darwin" and result.corrections.provider == "auto":
        result.corrections = result.corrections.model_copy(update={"provider": "apple"})

    # The original 16 kHz Mac default forced CoreAudio to convert the built-in
    # 48 kHz microphone before capture. Use the device's native rate directly so
    # CoreAudio does not stall while stopping a resampled stream.
    if sys.platform == "darwin" and result.audio.sample_rate == 16000:
        result.audio = result.audio.model_copy(update={"sample_rate": 48000})

    # Replace the pre-rename factory prompt while leaving user-authored prompts alone.
    if result.voice_agent.system_prompt.lstrip().startswith("You are BLIMITLESS Voice Agent"):
        result.voice_agent = result.voice_agent.model_copy(
            update={"system_prompt": DEFAULT_VOICE_AGENT_PROMPT}
        )

    return result


def save_settings_to_db(settings: Settings, db_path: Path) -> None:
    """Persist all settings sections to the SQLite Settings table.

    Server-level fields (host, port, debug, allowed_origins, version) are not
    persisted - they are controlled via environment variables and the .env file.
    """
    repo = SettingsRepository(db_path)
    data: dict[str, dict[str, Any]] = {}
    for section in SETTINGS_SECTIONS:
        value = getattr(settings, section)
        if hasattr(value, "model_dump"):
            data[section] = value.model_dump()
    repo.set_all(data)
