"""Unit tests for the hotkey subsystem (Task 5.1)."""

from __future__ import annotations

import sys
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from groundcontrol.hotkeys._types import HotkeyAction, HotkeyError, KeyCombination

# ---------------------------------------------------------------------------
# KeyCombination - parse
# ---------------------------------------------------------------------------


class TestKeyCombinationParse:
    def test_single_key_no_modifiers(self) -> None:
        with pytest.raises(HotkeyError, match="requires at least one modifier"):
            KeyCombination.parse("f4")

    def test_ctrl_shift_space(self) -> None:
        combo = KeyCombination.parse("ctrl+shift+space")
        assert combo.key == "space"
        assert combo.modifiers == frozenset({"ctrl", "shift"})

    def test_alt_single_key(self) -> None:
        combo = KeyCombination.parse("alt+f4")
        assert combo.key == "f4"
        assert combo.modifiers == frozenset({"alt"})

    def test_all_four_modifiers(self) -> None:
        combo = KeyCombination.parse("ctrl+shift+alt+win+r")
        assert combo.key == "r"
        assert combo.modifiers == frozenset({"ctrl", "shift", "alt", "win"})

    def test_cmd_is_alias_for_meta_modifier(self) -> None:
        combo = KeyCombination.parse("cmd+shift+space")
        assert combo.key == "space"
        assert combo.modifiers == frozenset({"win", "shift"})
        assert combo.to_string() == "shift+win+space"

    def test_case_normalised_to_lowercase(self) -> None:
        combo = KeyCombination.parse("CTRL+SHIFT+Space")
        assert combo.key == "space"
        assert "ctrl" in combo.modifiers
        assert "shift" in combo.modifiers

    def test_whitespace_around_tokens_stripped(self) -> None:
        combo = KeyCombination.parse(" ctrl + shift + r ")
        assert combo.key == "r"

    def test_raises_on_empty_string(self) -> None:
        with pytest.raises(HotkeyError, match="Empty"):
            KeyCombination.parse("")

    def test_raises_on_only_modifiers(self) -> None:
        with pytest.raises(HotkeyError, match="no primary"):
            KeyCombination.parse("ctrl+shift")

    def test_last_non_modifier_token_wins(self) -> None:
        # If multiple non-modifier tokens appear the last one should become the key
        combo = KeyCombination.parse("ctrl+a+b")
        assert combo.key == "b"


# ---------------------------------------------------------------------------
# KeyCombination - to_string
# ---------------------------------------------------------------------------


class TestKeyCombinationToString:
    def test_modifiers_sorted_alphabetically(self) -> None:
        combo = KeyCombination.parse("shift+ctrl+space")
        assert combo.to_string() == "ctrl+shift+space"

    def test_no_modifiers(self) -> None:
        with pytest.raises(HotkeyError, match="requires at least one modifier"):
            KeyCombination.parse("f5")

    def test_roundtrip(self) -> None:
        original = "alt+ctrl+r"
        combo = KeyCombination.parse(original)
        assert combo.to_string() == original


# ---------------------------------------------------------------------------
# KeyCombination - equality and hashing
# ---------------------------------------------------------------------------


class TestKeyCombinationEquality:
    def test_equal_combinations(self) -> None:
        a = KeyCombination.parse("ctrl+shift+space")
        b = KeyCombination.parse("shift+ctrl+space")
        assert a == b

    def test_different_keys_not_equal(self) -> None:
        a = KeyCombination.parse("ctrl+a")
        b = KeyCombination.parse("ctrl+b")
        assert a != b

    def test_different_modifiers_not_equal(self) -> None:
        a = KeyCombination.parse("ctrl+space")
        b = KeyCombination.parse("alt+space")
        assert a != b

    def test_hashable_usable_in_set(self) -> None:
        a = KeyCombination.parse("ctrl+shift+space")
        b = KeyCombination.parse("ctrl+shift+space")
        assert len({a, b}) == 1

    def test_not_equal_to_string(self) -> None:
        combo = KeyCombination.parse("ctrl+shift+space")
        assert combo != "ctrl+shift+space"


# ---------------------------------------------------------------------------
# KeyCombination - conflicts_with
# ---------------------------------------------------------------------------


class TestKeyCombinationConflicts:
    def test_identical_combinations_conflict(self) -> None:
        a = KeyCombination.parse("ctrl+shift+space")
        b = KeyCombination.parse("ctrl+shift+space")
        assert a.conflicts_with(b)

    def test_different_key_no_conflict(self) -> None:
        a = KeyCombination.parse("ctrl+shift+space")
        b = KeyCombination.parse("ctrl+shift+r")
        assert not a.conflicts_with(b)

    def test_different_modifiers_no_conflict(self) -> None:
        a = KeyCombination.parse("ctrl+space")
        b = KeyCombination.parse("shift+space")
        assert not a.conflicts_with(b)


# ---------------------------------------------------------------------------
# PynputHotkeyManager - register / unregister / list_registrations
# ---------------------------------------------------------------------------


class TestPynputHotkeyManagerRegister:
    def _make_manager(self) -> Any:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        return PynputHotkeyManager()

    def test_register_stores_combination(self) -> None:
        mgr = self._make_manager()
        combo = KeyCombination.parse("ctrl+shift+space")
        mgr.register(HotkeyAction.RECORD, combo, lambda: None, lambda: None)
        regs = mgr.list_registrations()
        assert HotkeyAction.RECORD in regs
        assert regs[HotkeyAction.RECORD] == combo

    def test_register_conflict_raises(self) -> None:
        mgr = self._make_manager()
        combo = KeyCombination.parse("ctrl+shift+space")
        mgr.register(HotkeyAction.RECORD, combo, lambda: None, lambda: None)
        with pytest.raises(HotkeyError, match="conflicts"):
            mgr.register(HotkeyAction.CANCEL, combo, lambda: None, lambda: None)

    def test_register_same_action_overwrites(self) -> None:
        mgr = self._make_manager()
        combo1 = KeyCombination.parse("ctrl+shift+r")
        combo2 = KeyCombination.parse("ctrl+shift+space")
        mgr.register(HotkeyAction.RECORD, combo1, lambda: None, lambda: None)
        # Re-registering the same action should overwrite without conflict error
        mgr.register(HotkeyAction.RECORD, combo2, lambda: None, lambda: None)
        assert mgr.list_registrations()[HotkeyAction.RECORD] == combo2

    def test_unregister_removes_entry(self) -> None:
        mgr = self._make_manager()
        combo = KeyCombination.parse("ctrl+shift+space")
        mgr.register(HotkeyAction.RECORD, combo, lambda: None, lambda: None)
        mgr.unregister(HotkeyAction.RECORD)
        assert HotkeyAction.RECORD not in mgr.list_registrations()

    def test_unregister_unknown_action_is_noop(self) -> None:
        mgr = self._make_manager()
        mgr.unregister(HotkeyAction.RECORD)  # must not raise

    def test_list_registrations_returns_snapshot(self) -> None:
        mgr = self._make_manager()
        combo = KeyCombination.parse("alt+r")
        mgr.register(HotkeyAction.RECORD, combo, lambda: None, lambda: None)
        snapshot = mgr.list_registrations()
        # Mutating the snapshot should not affect the manager's internal state
        snapshot.pop(HotkeyAction.RECORD)
        assert HotkeyAction.RECORD in mgr.list_registrations()


# ---------------------------------------------------------------------------
# PynputHotkeyManager - start / stop
# ---------------------------------------------------------------------------


class TestPynputHotkeyManagerStartStop:
    def _make_listener_cls(self) -> Any:
        listener = MagicMock()
        listener_cls = MagicMock(return_value=listener)
        return listener_cls, listener

    def test_start_creates_listener(self) -> None:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        listener_cls, listener = self._make_listener_cls()
        kbd_mock = MagicMock()
        kbd_mock.Listener = listener_cls

        with patch.dict("sys.modules", {"pynput": MagicMock(), "pynput.keyboard": kbd_mock}):
            mgr = PynputHotkeyManager()
            mgr.start()

        listener_cls.assert_called_once()
        listener.start.assert_called_once()

    def test_start_twice_does_not_duplicate_listener(self) -> None:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        listener_cls, _listener = self._make_listener_cls()
        kbd_mock = MagicMock()
        kbd_mock.Listener = listener_cls

        with patch.dict("sys.modules", {"pynput": MagicMock(), "pynput.keyboard": kbd_mock}):
            mgr = PynputHotkeyManager()
            mgr.start()
            mgr.start()  # second call - must be a no-op

        assert listener_cls.call_count == 1

    def test_stop_before_start_is_noop(self) -> None:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        mgr = PynputHotkeyManager()
        mgr.stop()  # must not raise

    def test_stop_calls_listener_stop(self) -> None:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        listener_cls, listener = self._make_listener_cls()
        kbd_mock = MagicMock()
        kbd_mock.Listener = listener_cls

        with patch.dict("sys.modules", {"pynput": MagicMock(), "pynput.keyboard": kbd_mock}):
            mgr = PynputHotkeyManager()
            mgr.start()
            mgr.stop()

        listener.stop.assert_called_once()

    def test_start_raises_when_pynput_missing(self) -> None:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        with patch.dict("sys.modules", {"pynput": None, "pynput.keyboard": None}):
            mgr = PynputHotkeyManager()
            with pytest.raises(HotkeyError, match="pynput is not installed"):
                mgr.start()


# ---------------------------------------------------------------------------
# PynputHotkeyManager - key press / release event handling
# ---------------------------------------------------------------------------


class TestPynputHotkeyManagerEvents:
    def _make_manager_with_pynput_key(self) -> Any:
        """Return a manager and a factory for fake pynput Key enums."""
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        class FakeKey:
            def __init__(self, name: str) -> None:
                self.name = name

            def __eq__(self, other: object) -> bool:
                return isinstance(other, FakeKey) and self.name == other.name

            def __hash__(self) -> int:
                return hash(self.name)

        class FakeCharKey:
            def __init__(self, char: str) -> None:
                self.char = char

        return PynputHotkeyManager(), FakeKey, FakeCharKey

    def test_press_callback_fires_when_combination_complete(self) -> None:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        mgr = PynputHotkeyManager()
        press_calls: list[None] = []

        combo = KeyCombination.parse("ctrl+r")
        mgr.register(HotkeyAction.RECORD, combo, lambda: press_calls.append(None), lambda: None)

        # Simulate: ctrl pressed, then r pressed
        class FakeModKey:
            name = "ctrl_l"

        class FakeCharKey:
            char = "r"

        with patch(
            "groundcontrol.hotkeys._pynput._pynput_key_to_token",
            side_effect=lambda k: "ctrl" if isinstance(k, FakeModKey) else "r",
        ):
            mgr._on_key_press(FakeModKey())
            mgr._on_key_press(FakeCharKey())

        assert len(press_calls) == 1

    def test_press_callback_not_fired_on_partial_combination(self) -> None:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        mgr = PynputHotkeyManager()
        press_calls: list[None] = []

        combo = KeyCombination.parse("ctrl+shift+r")
        mgr.register(HotkeyAction.RECORD, combo, lambda: press_calls.append(None), lambda: None)

        class FakeModKey:
            name = "ctrl_l"

        class FakeCharKey:
            char = "r"

        with patch(
            "groundcontrol.hotkeys._pynput._pynput_key_to_token",
            side_effect=lambda k: "ctrl" if isinstance(k, FakeModKey) else "r",
        ):
            mgr._on_key_press(FakeModKey())
            mgr._on_key_press(FakeCharKey())  # shift is missing

        assert len(press_calls) == 0

    def test_release_callback_fires_when_key_released(self) -> None:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        mgr = PynputHotkeyManager()
        release_calls: list[None] = []

        combo = KeyCombination.parse("ctrl+r")
        mgr.register(
            HotkeyAction.RECORD,
            combo,
            lambda: None,
            lambda: release_calls.append(None),
        )

        class FakeCtrl:
            name = "ctrl_l"

        class FakeR:
            char = "r"

        with patch(
            "groundcontrol.hotkeys._pynput._pynput_key_to_token",
            side_effect=lambda k: "ctrl" if isinstance(k, FakeCtrl) else "r",
        ):
            mgr._on_key_press(FakeCtrl())
            mgr._on_key_press(FakeR())
            mgr._on_key_release(FakeR())

        assert len(release_calls) == 1

    def test_unknown_key_token_does_not_crash(self) -> None:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        mgr = PynputHotkeyManager()

        with patch("groundcontrol.hotkeys._pynput._pynput_key_to_token", return_value=None):
            mgr._on_key_press(object())  # must not raise
            mgr._on_key_release(object())


# ---------------------------------------------------------------------------
# PynputHotkeyManager - callbacks run on the hotkey worker, not the hook thread
# ---------------------------------------------------------------------------


class TestPynputHotkeyWorker:
    """Keys are plain strings: the token mapper is patched to the identity function."""

    @pytest.fixture
    def manager(self) -> Any:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        kbd_mock = MagicMock()
        kbd_mock.Listener = MagicMock(return_value=MagicMock())
        with (
            patch.dict("sys.modules", {"pynput": MagicMock(), "pynput.keyboard": kbd_mock}),
            patch("groundcontrol.hotkeys._pynput._pynput_key_to_token", side_effect=lambda k: k),
        ):
            mgr = PynputHotkeyManager()
            mgr.start()
            yield mgr
            mgr.stop()

    @staticmethod
    def _register(
        mgr: Any,
        on_press: Any,
        on_release: Any,
        action: HotkeyAction = HotkeyAction.RECORD,
        combo: str = "ctrl+r",
    ) -> None:
        mgr.register(action, KeyCombination.parse(combo), on_press, on_release)

    def test_press_returns_immediately_when_callback_is_slow(self, manager: Any) -> None:
        import threading
        import time

        gate = threading.Event()
        started = threading.Event()

        def slow_press() -> None:
            started.set()
            gate.wait(timeout=5)

        self._register(manager, slow_press, lambda: None)

        manager._on_key_press("ctrl")
        t0 = time.perf_counter()
        manager._on_key_press("r")
        elapsed = time.perf_counter() - t0

        try:
            # The callback is gated for five seconds. Allow generous scheduler jitter on
            # shared CI runners while still proving the dispatch call is non-blocking.
            assert elapsed < 0.25
            assert started.wait(timeout=2)
        finally:
            gate.set()

    def test_callbacks_run_in_order_when_press_is_slow(self, manager: Any) -> None:
        import threading
        import time

        events: list[str] = []
        done = threading.Event()

        def slow_press() -> None:
            time.sleep(0.1)
            events.append("press")

        def release() -> None:
            events.append("release")
            done.set()

        self._register(manager, slow_press, release)

        manager._on_key_press("ctrl")
        manager._on_key_press("r")
        manager._on_key_release("r")

        assert done.wait(timeout=2)
        assert events == ["press", "release"]

    def test_quick_tap_keeps_press_before_release(self, manager: Any) -> None:
        import threading

        events: list[str] = []
        done = threading.Event()

        self._register(
            manager,
            lambda: events.append("press"),
            lambda: (events.append("release"), done.set()),
        )

        manager._on_key_press("ctrl")
        manager._on_key_press("r")
        manager._on_key_release("r")

        assert done.wait(timeout=2)
        assert events == ["press", "release"]

    def test_all_actions_run_on_named_worker_thread(self, manager: Any) -> None:
        import threading

        names: dict[str, str] = {}
        done = threading.Event()

        def record(label: str) -> Any:
            def _cb() -> None:
                names[label] = threading.current_thread().name
                if label == "cancel_press":
                    done.set()

            return _cb

        self._register(manager, record("press"), record("release"))
        self._register(
            manager,
            record("cancel_press"),
            record("cancel_release"),
            action=HotkeyAction.CANCEL,
            combo="ctrl+x",
        )

        manager._on_key_press("ctrl")
        manager._on_key_press("r")
        manager._on_key_release("r")
        manager._on_key_press("x")

        assert done.wait(timeout=2)
        assert set(names) >= {"press", "release", "cancel_press"}
        assert all(n.startswith("hotkey-worker") for n in names.values())
        assert threading.current_thread().name not in names.values()

    def test_callback_exception_is_logged_and_worker_survives(self, manager: Any) -> None:
        import threading

        from groundcontrol.hotkeys import _pynput

        done = threading.Event()

        def boom() -> None:
            raise RuntimeError("boom")

        self._register(manager, boom, done.set)

        with patch.object(_pynput, "logger") as mock_logger:
            manager._on_key_press("ctrl")
            manager._on_key_press("r")
            manager._on_key_release("r")
            assert done.wait(timeout=2)

        mock_logger.exception.assert_called_once()

    def test_stop_shuts_executor_down(self, manager: Any) -> None:
        executor = manager._executor
        assert executor is not None

        manager.stop()

        assert manager._executor is None
        with pytest.raises(RuntimeError):
            executor.submit(lambda: None)

    def test_stop_from_worker_does_not_deadlock(self, manager: Any) -> None:
        import threading

        stopped = threading.Event()

        def stop_self() -> None:
            manager.stop()
            stopped.set()

        self._register(manager, stop_self, lambda: None)

        manager._on_key_press("ctrl")
        manager._on_key_press("r")

        assert stopped.wait(timeout=2)
        assert manager._executor is None

    def test_restart_creates_fresh_executor(self, manager: Any) -> None:
        import threading

        first = manager._executor
        manager.stop()
        manager.start()

        assert manager._executor is not None
        assert manager._executor is not first

        ran = threading.Event()
        self._register(manager, ran.set, lambda: None)
        manager._on_key_press("ctrl")
        manager._on_key_press("r")
        assert ran.wait(timeout=2)

    def test_callback_runs_inline_when_not_started(self) -> None:
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        mgr = PynputHotkeyManager()
        calls: list[str] = []
        self._register(mgr, lambda: calls.append("press"), lambda: None)

        with patch("groundcontrol.hotkeys._pynput._pynput_key_to_token", side_effect=lambda k: k):
            mgr._on_key_press("ctrl")
            mgr._on_key_press("r")

        assert calls == ["press"]


# ---------------------------------------------------------------------------
# _pynput_key_to_token
# ---------------------------------------------------------------------------


class TestPynputKeyToToken:
    @pytest.fixture(autouse=True)
    def _reset_modifier_cache(self) -> Any:
        from groundcontrol.hotkeys import _pynput

        _pynput._modifier_map.cache_clear()
        _pynput._token_failure_logged = False
        yield
        _pynput._modifier_map.cache_clear()
        _pynput._token_failure_logged = False

    def _make_kbd_mock(self) -> MagicMock:
        """Build a fake pynput.keyboard module with a real (non-MagicMock) Key class."""

        class MockKey:
            ctrl = object()
            ctrl_l = object()
            ctrl_r = object()
            shift = object()
            shift_l = object()
            shift_r = object()
            alt = object()
            alt_l = object()
            alt_r = object()
            alt_gr = object()
            cmd = object()
            cmd_l = object()
            cmd_r = object()

        kbd = MagicMock()
        kbd.Key = MockKey
        return kbd

    def test_ctrl_l_maps_to_ctrl(self) -> None:
        try:
            from pynput.keyboard import Key  # type: ignore[import-untyped]
        except ImportError:
            pytest.skip("pynput not installed")

        from groundcontrol.hotkeys._pynput import _pynput_key_to_token

        assert _pynput_key_to_token(Key.ctrl_l) == "ctrl"

    def test_ctrl_r_maps_to_ctrl(self) -> None:
        try:
            from pynput.keyboard import Key  # type: ignore[import-untyped]
        except ImportError:
            pytest.skip("pynput not installed")

        from groundcontrol.hotkeys._pynput import _pynput_key_to_token

        assert _pynput_key_to_token(Key.ctrl_r) == "ctrl"

    def test_char_key_maps_to_lowercase_char(self) -> None:
        from groundcontrol.hotkeys._pynput import _pynput_key_to_token

        class FakeKey:
            char = "R"

        kbd_mock = self._make_kbd_mock()
        with patch.dict("sys.modules", {"pynput": MagicMock(), "pynput.keyboard": kbd_mock}):
            assert _pynput_key_to_token(FakeKey()) == "r"

    def test_none_char_returns_none(self) -> None:
        from groundcontrol.hotkeys._pynput import _pynput_key_to_token

        class FakeKey:
            char = None

        kbd_mock = self._make_kbd_mock()
        with patch.dict("sys.modules", {"pynput": MagicMock(), "pynput.keyboard": kbd_mock}):
            assert _pynput_key_to_token(FakeKey()) is None

    def test_modifier_map_built_once_across_many_calls(self) -> None:
        from groundcontrol.hotkeys import _pynput

        kbd_mock = self._make_kbd_mock()
        with patch.dict("sys.modules", {"pynput": MagicMock(), "pynput.keyboard": kbd_mock}):
            for _ in range(50):
                assert _pynput._pynput_key_to_token(kbd_mock.Key.ctrl_l) == "ctrl"

        info = _pynput._modifier_map.cache_info()
        assert info.misses == 1
        assert info.hits == 49

    def test_returns_none_and_logs_once_when_pynput_missing(self) -> None:
        from groundcontrol.hotkeys import _pynput

        with (
            patch.dict("sys.modules", {"pynput": None, "pynput.keyboard": None}),
            patch.object(_pynput, "logger") as mock_logger,
        ):
            assert _pynput._pynput_key_to_token(object()) is None
            assert _pynput._pynput_key_to_token(object()) is None

        mock_logger.opt.return_value.debug.assert_called_once()


# ---------------------------------------------------------------------------
# Singleton accessors
# ---------------------------------------------------------------------------


class TestHotkeySingleton:
    def test_get_hotkey_manager_returns_instance(self) -> None:
        import groundcontrol.hotkeys as _mod
        from groundcontrol.hotkeys import get_hotkey_manager
        from groundcontrol.hotkeys._pynput import PynputHotkeyManager

        _mod._hotkey_manager = None
        mgr = get_hotkey_manager()
        assert isinstance(mgr, PynputHotkeyManager)

    def test_get_hotkey_manager_returns_same_instance(self) -> None:
        import groundcontrol.hotkeys as _mod
        from groundcontrol.hotkeys import get_hotkey_manager

        _mod._hotkey_manager = None
        a = get_hotkey_manager()
        b = get_hotkey_manager()
        assert a is b

    def test_set_hotkey_manager_replaces_singleton(self) -> None:
        import groundcontrol.hotkeys as _mod
        from groundcontrol.hotkeys import get_hotkey_manager, set_hotkey_manager

        mock_mgr = MagicMock()
        set_hotkey_manager(mock_mgr)
        assert get_hotkey_manager() is mock_mgr
        _mod._hotkey_manager = None

    def test_set_hotkey_manager_none_resets(self) -> None:
        import groundcontrol.hotkeys as _mod
        from groundcontrol.hotkeys import set_hotkey_manager

        set_hotkey_manager(None)
        assert _mod._hotkey_manager is None


# ---------------------------------------------------------------------------
# Platform default hotkey
# ---------------------------------------------------------------------------


class TestDefaultHotkey:
    def test_default_is_bare_option_on_macos(self) -> None:
        from groundcontrol.config.settings import HotkeySettings

        with patch.object(sys, "platform", "darwin"):
            assert HotkeySettings().record_combination == "alt"

    def test_default_is_ctrl_space_on_windows(self) -> None:
        from groundcontrol.config.settings import HotkeySettings

        with patch.object(sys, "platform", "win32"):
            assert HotkeySettings().record_combination == "ctrl+space"
