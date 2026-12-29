"""Unit tests for groundcontrol.startup.bootstrap.configure_logging."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest

from groundcontrol.startup import bootstrap

if TYPE_CHECKING:
    from pytest_mock import MockerFixture


@pytest.fixture
def add_mock(mocker: MockerFixture) -> MagicMock:
    """Patch loguru so configure_logging touches no real sinks or directories."""
    mocker.patch.object(bootstrap.logger, "remove")
    mocker.patch("groundcontrol.system.paths.resolve_log_dir", return_value=MagicMock())
    return mocker.patch.object(bootstrap.logger, "add")  # type: ignore[no-any-return]


def _file_call(add_mock: MagicMock) -> Any:
    return add_mock.call_args_list[1]


@pytest.mark.unit
def test_registers_exactly_console_and_file_sinks(add_mock: MagicMock) -> None:
    bootstrap.configure_logging()

    assert add_mock.call_count == 2
    assert add_mock.call_args_list[0].args[0] is sys.stderr


@pytest.mark.unit
def test_file_sink_is_enqueued_with_level_from_argument(add_mock: MagicMock) -> None:
    bootstrap.configure_logging(file_level="WARNING")

    kwargs = _file_call(add_mock).kwargs
    assert kwargs["enqueue"] is True
    assert kwargs["level"] == "WARNING"


@pytest.mark.unit
def test_file_level_is_case_insensitive(add_mock: MagicMock) -> None:
    bootstrap.configure_logging(file_level="debug")

    assert _file_call(add_mock).kwargs["level"] == "DEBUG"


@pytest.mark.unit
def test_file_format_keeps_extra_fields(add_mock: MagicMock) -> None:
    bootstrap.configure_logging()

    assert _file_call(add_mock).kwargs["format"].endswith(" | {extra}")


@pytest.mark.unit
@pytest.mark.parametrize(("debug", "expected"), [(True, "DEBUG"), (False, "INFO")])
def test_console_level_follows_debug_flag(add_mock: MagicMock, debug: bool, expected: str) -> None:
    bootstrap.configure_logging(debug=debug, file_level="ERROR")

    console_kwargs = add_mock.call_args_list[0].kwargs
    assert console_kwargs["level"] == expected
    assert _file_call(add_mock).kwargs["level"] == "ERROR"


@pytest.mark.unit
@pytest.mark.parametrize("bad_level", ["", "verbose", "TRACE"])
def test_invalid_file_level_falls_back_to_info(
    mocker: MockerFixture, add_mock: MagicMock, bad_level: str
) -> None:
    warning = mocker.patch.object(bootstrap.logger, "warning")

    bootstrap.configure_logging(file_level=bad_level)

    assert _file_call(add_mock).kwargs["level"] == "INFO"
    warning.assert_called_once()


@pytest.mark.unit
def test_valid_file_level_does_not_warn(mocker: MockerFixture, add_mock: MagicMock) -> None:
    warning = mocker.patch.object(bootstrap.logger, "warning")

    bootstrap.configure_logging(file_level="INFO")

    warning.assert_not_called()


@pytest.mark.unit
def test_cuda_registration_failure_logs_traceback_and_continues(mocker: MockerFixture) -> None:
    """Optional CUDA setup must not prevent startup or hide the error."""
    register = mocker.patch(
        "groundcontrol.system._cuda_dll.register_cuda_dll_dirs", side_effect=OSError("DLL failed")
    )
    install_handler = mocker.patch("groundcontrol.system.crash_reporter.install_global_handler")
    stop = RuntimeError("stop after CUDA setup")
    mocker.patch("groundcontrol.system.paths.resolve_db_path", side_effect=stop)
    log = mocker.patch.object(bootstrap.logger, "opt")

    with pytest.raises(RuntimeError, match="stop after CUDA setup"):
        bootstrap.main()

    register.assert_called_once()
    install_handler.assert_called_once()
    log.assert_called_once_with(exception=True)
    log.return_value.warning.assert_called_once_with(
        "CUDA DLL registration failed; continuing startup"
    )


@pytest.mark.unit
def test_file_sink_disables_enqueue_in_frozen_macos_build(
    add_mock: MagicMock, mocker: MockerFixture
) -> None:
    """Frozen macOS builds must not start loguru's multiprocessing queue via the backend binary."""
    mocker.patch("groundcontrol.system.paths.is_frozen", return_value=True)
    mocker.patch.object(sys, "platform", "darwin")

    bootstrap.configure_logging()

    assert _file_call(add_mock).kwargs["enqueue"] is False


@pytest.mark.unit
def test_file_sink_keeps_enqueue_in_development_on_macos(
    add_mock: MagicMock, mocker: MockerFixture
) -> None:
    mocker.patch("groundcontrol.system.paths.is_frozen", return_value=False)
    mocker.patch.object(sys, "platform", "darwin")

    bootstrap.configure_logging()

    assert _file_call(add_mock).kwargs["enqueue"] is True


@pytest.mark.unit
def test_parent_watchdog_sends_sigterm_when_parent_changes(mocker: MockerFixture) -> None:
    mocker.patch.object(bootstrap.os, "getppid", side_effect=[4242, 4242, 1])
    mocker.patch.object(bootstrap.time, "sleep")
    kill = mocker.patch.object(bootstrap.os, "kill")
    warning = mocker.patch.object(bootstrap.logger, "warning")

    bootstrap._watch_parent_process(interval_s=0)

    kill.assert_called_once_with(bootstrap.os.getpid(), bootstrap.signal.SIGTERM)
    warning.assert_called_once()


@pytest.mark.unit
def test_parent_watchdog_exits_hard_when_sigterm_fails(mocker: MockerFixture) -> None:
    mocker.patch.object(bootstrap.os, "getppid", side_effect=[10, 1])
    mocker.patch.object(bootstrap.time, "sleep")
    mocker.patch.object(bootstrap.os, "kill", side_effect=OSError("gone"))
    exit_hard = mocker.patch.object(bootstrap.os, "_exit")
    mocker.patch.object(bootstrap.logger, "warning")

    bootstrap._watch_parent_process(interval_s=0)

    exit_hard.assert_called_once_with(0)


@pytest.mark.unit
def test_disable_tqdm_mp_lock_preseed_skips_process_lock() -> None:
    """A pre-seeded ``mp_lock = None`` stops tqdm from creating a multiprocessing RLock."""
    tqdm_std = pytest.importorskip("tqdm.std")
    lock_cls = tqdm_std.TqdmDefaultWriteLock
    had_attribute = "mp_lock" in lock_cls.__dict__
    original = lock_cls.__dict__.get("mp_lock")
    try:
        if had_attribute:
            delattr(lock_cls, "mp_lock")

        bootstrap._disable_tqdm_mp_lock()

        assert lock_cls.mp_lock is None
        lock = lock_cls()
        assert lock.locks == [lock_cls.th_lock]
    finally:
        if had_attribute:
            lock_cls.mp_lock = original
        elif "mp_lock" in lock_cls.__dict__:
            delattr(lock_cls, "mp_lock")


@pytest.mark.unit
def test_disable_tqdm_mp_lock_tolerates_missing_tqdm(mocker: MockerFixture) -> None:
    mocker.patch.dict(sys.modules, {"tqdm": None, "tqdm.std": None})

    bootstrap._disable_tqdm_mp_lock()  # must not raise


@pytest.mark.unit
def test_sidecar_server_does_not_reraise_shutdown_signal() -> None:
    """A SIGTERM-triggered shutdown must return so the lock can be released."""
    import signal

    import uvicorn

    async def _app(scope: object, receive: object, send: object) -> None:  # pragma: no cover
        return

    server_cls = bootstrap._make_sidecar_server_class()
    server = server_cls(uvicorn.Config(_app, log_level="critical"))
    previous = signal.getsignal(signal.SIGTERM)
    try:
        with server.capture_signals():
            server.handle_exit(signal.SIGTERM, None)
        assert server.should_exit is True
        assert signal.getsignal(signal.SIGTERM) is previous
    finally:
        signal.signal(signal.SIGTERM, previous)
