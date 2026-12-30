"""Application bootstrap and entry point."""

from __future__ import annotations

import contextlib
import os
import signal
import sys
import threading
import time
from typing import TYPE_CHECKING, Any, Final

from loguru import logger

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

# Lock file path used by the single-instance guard in production.
_LOCK_FILE_NAME: str = "groundcontrol.lock"

_DEFAULT_FILE_LOG_LEVEL: Final[str] = "INFO"
_VALID_LOG_LEVELS: Final[frozenset[str]] = frozenset(
    {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
)


def configure_logging(debug: bool = False, file_level: str = _DEFAULT_FILE_LOG_LEVEL) -> None:
    """Set up loguru sinks: stderr console + rotating, asynchronous file.

    The log directory is resolved via :mod:`groundcontrol.system.paths` so no
    paths are hardcoded here.

    Parameters
    ----------
    debug:
        When ``True`` the console sink emits ``DEBUG``-level records; otherwise
        only ``INFO`` and above are shown on the console.
    file_level:
        Minimum level written to the log file (``settings.advanced.log_level``).
        An unrecognised value falls back to ``INFO`` with a warning.
    """
    # Import here to avoid circular import at module level.
    from groundcontrol.system.paths import resolve_log_dir

    log_dir = resolve_log_dir()
    log_dir.mkdir(parents=True, exist_ok=True)

    resolved_file_level = file_level.upper()
    invalid_file_level = resolved_file_level not in _VALID_LOG_LEVELS
    if invalid_file_level:
        resolved_file_level = _DEFAULT_FILE_LOG_LEVEL

    console_level = "DEBUG" if debug else "INFO"
    fmt_console = (
        "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>"
    )
    fmt_file = (
        "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | "
        "{name}:{function}:{line} - {message} | {extra}"
    )

    logger.remove()

    # Console sink - respects debug flag.
    logger.add(sys.stderr, level=console_level, format=fmt_console, colorize=True)

    # enqueue=True moves disk writes to loguru's worker thread so callers never block on I/O.
    # In a frozen macOS build loguru's enqueue mode would start a multiprocessing resource
    # tracker through sys.executable - which is the frozen backend itself and would re-run
    # the whole service - so the file sink stays synchronous there.
    from groundcontrol.system.paths import is_frozen

    enqueue_logs = not (is_frozen() and sys.platform == "darwin")
    logger.add(
        log_dir / "groundcontrol_{time:YYYY-MM-DD}.log",
        rotation="1 day",
        retention="30 days",
        level=resolved_file_level,
        format=fmt_file,
        encoding="utf-8",
        enqueue=enqueue_logs,
    )

    if invalid_file_level:
        logger.warning(
            "Invalid file log level - falling back to {}",
            _DEFAULT_FILE_LOG_LEVEL,
            requested=repr(file_level),
        )


def _acquire_instance_lock() -> Path | None:
    """Write a PID lock file in production mode to prevent duplicate instances.

    Returns the lock file path when the lock was acquired, or ``None`` if
    another instance is already running.  Only active when frozen (production).
    """
    from groundcontrol.system.paths import is_frozen, resolve_local_appdata_dir

    if not is_frozen():
        return None  # Dev mode: no lock enforcement

    lock_path = resolve_local_appdata_dir() / _LOCK_FILE_NAME

    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)

        # Check whether an existing lock belongs to a live Ground Control process.
        if lock_path.exists():
            try:
                existing_pid = int(lock_path.read_text(encoding="utf-8").strip())
                pid_is_groundcontrol = False
                try:
                    import psutil  # type: ignore[import-untyped]

                    if psutil.pid_exists(existing_pid):
                        try:
                            proc = psutil.Process(existing_pid)
                            # Verify the process is actually groundcontrol, not a recycled PID
                            # from an unrelated process (Windows reuses PIDs aggressively).
                            proc_name = proc.name().lower()
                            pid_is_groundcontrol = "groundcontrol" in proc_name
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pid_is_groundcontrol = False
                except ImportError:
                    # psutil unavailable - fall back to os.kill probe. This is inherently
                    # susceptible to PID reuse but is the best we can do without psutil.
                    import os

                    try:
                        os.kill(existing_pid, 0)
                        pid_is_groundcontrol = True
                    except (ProcessLookupError, PermissionError):
                        pid_is_groundcontrol = False
                if pid_is_groundcontrol:
                    logger.warning(
                        "Another Ground Control instance is already running - exiting",
                        pid=existing_pid,
                    )
                    return None
                # Lock file exists but PID is stale or belongs to another process - overwrite.
                logger.debug(
                    "Stale lock file found (PID not a Ground Control process) - overwriting",
                    stale_pid=existing_pid,
                )
            except (ValueError, OSError):
                # Stale / corrupt lock file - overwrite it.
                pass

        import os

        lock_path.write_text(str(os.getpid()), encoding="utf-8")
        return lock_path

    except OSError as exc:
        logger.warning("Could not acquire instance lock", error=str(exc))
        return None


def _release_instance_lock(lock_path: Path | None) -> None:
    """Remove the PID lock file on clean shutdown."""
    if lock_path is None:
        return
    with contextlib.suppress(OSError):
        lock_path.unlink(missing_ok=True)


def _make_sidecar_server_class() -> type[Any]:
    """Return a ``uvicorn.Server`` subclass that exits normally after a signal shutdown.

    uvicorn >= 0.58 re-raises the captured shutdown signal once the server has stopped,
    which terminates the process before :func:`main` can release the instance lock. The
    sidecar overrides signal capture so the graceful shutdown finishes, cleanup runs and
    the process exits with status 0. Older uvicorn versions without ``capture_signals``
    are used unchanged.
    """
    import uvicorn

    base: type[Any] = uvicorn.Server
    if not hasattr(base, "capture_signals"):
        return base

    import uvicorn.server

    handled = getattr(uvicorn.server, "HANDLED_SIGNALS", (signal.SIGINT, signal.SIGTERM))

    class _SidecarServer(base):  # type: ignore[misc, valid-type]
        @contextlib.contextmanager
        def capture_signals(self) -> Generator[None, None, None]:
            if threading.current_thread() is not threading.main_thread():
                yield
                return
            original_handlers = {sig: signal.signal(sig, self.handle_exit) for sig in handled}
            try:
                yield
            finally:
                for sig, handler in original_handlers.items():
                    signal.signal(sig, handler)

    return _SidecarServer


def _disable_tqdm_mp_lock() -> None:
    """Keep tqdm from starting a multiprocessing resource tracker in frozen POSIX builds.

    tqdm (used by faster-whisper progress bars and download helpers) lazily creates a
    process-shared ``multiprocessing.RLock``. On POSIX that spawns a resource tracker by
    re-executing ``sys.executable`` - which in a PyInstaller build is the sidecar binary
    itself, so the tracker would start a second copy of the backend. Pre-seeding the class
    attribute skips the process lock; tqdm's thread lock is still used.
    """
    import importlib

    try:
        tqdm_std = importlib.import_module("tqdm.std")
    except ImportError:
        logger.debug("tqdm is not installed; skipping multiprocessing lock guard")
        return
    lock_cls: Any = getattr(tqdm_std, "TqdmDefaultWriteLock", None)
    if lock_cls is not None and not hasattr(lock_cls, "mp_lock"):
        lock_cls.mp_lock = None
        logger.debug("Disabled tqdm's multiprocessing lock for the frozen sidecar")


def _watch_parent_process(interval_s: float = 2.0) -> None:
    """Shut the backend down cleanly once its parent process has gone away.

    The Tauri shell owns the frozen sidecar and stops it through its exit hook. When the
    shell is killed or crashes without running that hook, the sidecar is reparented; sending
    ourselves SIGTERM lets uvicorn shut down gracefully (stopping workers, releasing the
    instance lock) instead of leaving an orphaned backend behind.
    """
    original_ppid = os.getppid()
    while True:
        time.sleep(interval_s)
        current_ppid = os.getppid()
        if current_ppid == original_ppid:
            continue
        logger.warning(
            "Parent process exited - shutting down the sidecar",
            original_ppid=original_ppid,
            current_ppid=current_ppid,
        )
        try:
            os.kill(os.getpid(), signal.SIGTERM)
        except OSError:
            os._exit(0)
        return


def repair_invalid_voice_agent_mode(settings: Any, db_path: Path) -> Any:
    """Fall back to dictation when Voice Agent lacks its LLM or Kokoro model."""
    from groundcontrol.config.settings import VOICE_AGENT_MODE_ID
    from groundcontrol.voice import kokoro_model_available

    if settings.llm.active_mode_id != VOICE_AGENT_MODE_ID:
        return settings
    if settings.llm.enabled and kokoro_model_available():
        return settings

    reason = "the LLM is disabled" if not settings.llm.enabled else "Kokoro-82M is not installed"
    updated = settings.model_copy(
        update={
            "llm": settings.llm.model_copy(update={"active_mode_id": "default"}),
        }
    )
    from groundcontrol.config import save_settings_to_db

    try:
        save_settings_to_db(updated, db_path)
    except Exception as exc:
        logger.warning("Could not persist Voice Agent mode repair", error=str(exc))
    logger.warning(
        "Voice Agent was active without its requirements - reverting to Default dictation",
        reason=reason,
    )
    return updated


def main() -> None:
    """Start the Ground Control backend service."""
    import uvicorn

    from groundcontrol.api import create_app
    from groundcontrol.config import get_settings, load_settings_from_db, override_settings
    from groundcontrol.system.paths import resolve_db_path

    # Register NVIDIA CUDA DLL directories before any CUDA-capable library
    # (ctranslate2, faster-whisper) is imported.  On Windows, CUDA runtime DLLs
    # from nvidia-*-cu12 packages are not on PATH by default; registering them
    # early ensures the native extension finds cublas64_12.dll at load time.
    try:
        from groundcontrol.system._cuda_dll import register_cuda_dll_dirs

        register_cuda_dll_dirs()
    except Exception:
        logger.opt(exception=True).warning("CUDA DLL registration failed; continuing startup")

    # Install global crash reporter before any other work.
    try:
        from groundcontrol.system.crash_reporter import install_global_handler

        install_global_handler(app_version="unknown")  # Version overridden below.
    except Exception:  # noqa: S110
        pass  # Never let crash reporter setup prevent startup.

    # Run database migrations before any module reads or writes the database.
    db_path = resolve_db_path()
    try:
        from groundcontrol.database import DatabaseManager, MigrationRunner

        _db_manager = DatabaseManager(db_path)
        MigrationRunner(_db_manager).run()
    except Exception as exc:
        # Log but do not abort - settings load below will fail open if needed.
        logger.warning("Database migration failed", error=str(exc))

    # Load settings: Pydantic defaults ← SQLite overrides ← env var overrides.
    try:
        settings = load_settings_from_db(db_path)
    except Exception as exc:
        # Fail open: use Pydantic defaults if database is unavailable.
        logger.warning("Could not load persisted settings - using defaults", error=str(exc))
        settings = get_settings()
    settings = repair_invalid_voice_agent_mode(settings, db_path)
    override_settings(settings)

    # Re-install crash reporter with the actual version now that settings are loaded.
    try:
        from groundcontrol.system.crash_reporter import install_global_handler

        install_global_handler(app_version=settings.version)
    except Exception:  # noqa: S110
        pass

    configure_logging(debug=settings.debug, file_level=settings.advanced.log_level)

    # Frozen POSIX builds must not let tqdm spawn a multiprocessing resource tracker: it
    # re-executes sys.executable (the sidecar itself) and would start a second instance.
    from groundcontrol.system.paths import is_frozen

    if is_frozen() and os.name == "posix":
        _disable_tqdm_mp_lock()

    # Ensure all application directories exist before any module writes to them.
    try:
        from groundcontrol.system.paths import ensure_all_dirs

        ensure_all_dirs(custom_model_dir=settings.downloads.custom_model_dir)
    except Exception as exc:
        logger.warning("Failed to create application directories", error=str(exc))

    # Disk space check - warn if AppData drive is critically low.
    try:
        from groundcontrol.system.disk import check_startup_space

        check_startup_space()
    except Exception as exc:
        logger.warning("Disk space check failed", error=str(exc))

    # Suppress noisy Windows asyncio ConnectionResetError on WebSocket teardown.
    # This is a known Python/Windows bug (BPO-39010) where closing a socket
    # during an async callback triggers an unraisable exception that floods
    # stderr. It does not indicate any real error.
    import asyncio

    def _suppress_connection_reset(loop: asyncio.AbstractEventLoop, context: dict) -> None:  # type: ignore[type-arg]
        exc = context.get("exception")
        if isinstance(exc, ConnectionResetError):
            return
        loop.default_exception_handler(context)

    try:
        loop = asyncio.get_event_loop()
        loop.set_exception_handler(_suppress_connection_reset)
    except RuntimeError:
        pass  # No running loop yet - uvicorn will create one; handler set below.

    logger.info("Ground Control backend starting - version {}", settings.version)
    logger.info(
        "Listening on {}:{} (debug={})",
        settings.host,
        settings.port,
        settings.debug,
    )

    # Acquire single-instance lock (production only - _acquire_instance_lock
    # is a no-op in dev mode and returns None).  A None return from a frozen
    # binary means another instance is already running; exit immediately so
    # there is never more than one backend bound to the configured port.
    lock_path = _acquire_instance_lock()
    if lock_path is None and is_frozen():
        logger.error("Another Ground Control instance is already running - exiting")
        return

    # Announce the chosen port to stdout so Tauri can read it and connect
    # the frontend to the correct address.  Must be printed before uvicorn
    # starts so the Tauri shell can parse it from CommandEvent::Stdout.
    print(f"GROUNDCONTROL_PORT={settings.port}", flush=True)

    from groundcontrol.service import get_service_manager

    service_manager = get_service_manager()
    app = create_app(settings, service_manager)

    # A frozen macOS sidecar is owned by the Tauri shell; exit if that parent disappears.
    if is_frozen() and sys.platform == "darwin":
        threading.Thread(target=_watch_parent_process, name="parent-watchdog", daemon=True).start()

    try:
        server_config = uvicorn.Config(
            app,
            host=settings.host,
            port=settings.port,
            log_level="debug" if settings.debug else "warning",
            access_log=False,
        )
        _make_sidecar_server_class()(server_config).run()
    finally:
        _release_instance_lock(lock_path)
        # Flush records still queued for the file sink before the process exits.
        logger.complete()
