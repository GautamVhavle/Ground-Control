"""System utilities - path resolution, GPU detection, disk management, crash reporting.

Exported symbols
----------------
is_frozen
    True when running inside a PyInstaller bundle.
resolve_local_appdata_dir
    Root ``%LOCALAPPDATA%\\Ground Control\\`` directory.
resolve_roaming_appdata_dir
    Root ``%APPDATA%\\Ground Control\\`` directory.
resolve_log_dir
    Directory for rotating log files.
resolve_db_path
    Path to the SQLite database file.
resolve_speech_models_dir
    Directory for speech (Whisper) model files.
resolve_llm_models_dir
    Directory for LLM (GGUF) model files.
resolve_cache_dir
    Directory for temporary / cache files.
resolve_config_dir
    Directory for user configuration files.
resolve_crashes_dir
    Directory for crash report JSON files.
PathResolver
    Unified path resolver exposing all AppData paths.
ensure_all_dirs
    Create all standard application directories in one call.
is_start_on_login_enabled
    Return True if the Windows auto-start registry entry exists.
set_start_on_login
    Add or remove the Windows auto-start registry entry.
copy_text
    Copy a string to the Windows clipboard.
paste_text
    Simulate Ctrl+V to paste into the active window.
ClipboardError
    Exception raised by clipboard operations.
"""

from __future__ import annotations

from groundcontrol.system.clipboard import ClipboardError, copy_text, paste_text
from groundcontrol.system.paths import (
    PathResolver,
    ensure_all_dirs,
    is_frozen,
    resolve_cache_dir,
    resolve_config_dir,
    resolve_crashes_dir,
    resolve_db_path,
    resolve_llm_models_dir,
    resolve_local_appdata_dir,
    resolve_log_dir,
    resolve_roaming_appdata_dir,
    resolve_speech_models_dir,
)
from groundcontrol.system.startup_registration import (
    is_start_on_login_enabled,
    set_start_on_login,
)

__all__ = [
    "ClipboardError",
    "PathResolver",
    "copy_text",
    "ensure_all_dirs",
    "is_frozen",
    "is_start_on_login_enabled",
    "paste_text",
    "resolve_cache_dir",
    "resolve_config_dir",
    "resolve_crashes_dir",
    "resolve_db_path",
    "resolve_llm_models_dir",
    "resolve_local_appdata_dir",
    "resolve_log_dir",
    "resolve_roaming_appdata_dir",
    "resolve_speech_models_dir",
    "set_start_on_login",
]
