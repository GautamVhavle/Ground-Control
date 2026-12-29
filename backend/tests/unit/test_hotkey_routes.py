"""Unit tests for hotkey API routes (Task 5.1)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from groundcontrol.hotkeys._types import HotkeyAction, HotkeyError, KeyCombination

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client() -> TestClient:
    """Build a minimal FastAPI app with only the hotkeys router."""
    from fastapi import FastAPI

    from groundcontrol.api.routes.hotkeys import router

    app = FastAPI()
    app.include_router(router, prefix="/api")
    return TestClient(app)


def _make_mock_manager(
    registrations: dict[HotkeyAction, KeyCombination] | None = None,
) -> MagicMock:
    mgr = MagicMock()
    mgr.list_registrations.return_value = registrations or {}
    return mgr


# ---------------------------------------------------------------------------
# GET /api/hotkeys
# ---------------------------------------------------------------------------


class TestListHotkeys:
    def test_returns_200(self) -> None:
        mock_mgr = _make_mock_manager()
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            response = client.get("/api/hotkeys")

        assert response.status_code == 200

    def test_all_actions_present_even_when_unbound(self) -> None:
        mock_mgr = _make_mock_manager(registrations={})
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            response = client.get("/api/hotkeys")

        body = response.json()
        action_names = {r["action"] for r in body["registrations"]}
        for action in HotkeyAction:
            assert action.value in action_names

    def test_bound_action_has_combination_string(self) -> None:
        combo = KeyCombination.parse("ctrl+shift+space")
        registrations = {HotkeyAction.RECORD: combo}
        mock_mgr = _make_mock_manager(registrations=registrations)
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            response = client.get("/api/hotkeys")

        body = response.json()
        record_entry = next(r for r in body["registrations"] if r["action"] == "record")
        assert record_entry["combination"] == "ctrl+shift+space"

    def test_unbound_action_has_null_combination(self) -> None:
        mock_mgr = _make_mock_manager(registrations={})
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            response = client.get("/api/hotkeys")

        body = response.json()
        cancel_entry = next(r for r in body["registrations"] if r["action"] == "cancel")
        assert cancel_entry["combination"] is None


# ---------------------------------------------------------------------------
# POST /api/hotkeys/reload
# ---------------------------------------------------------------------------


class TestReloadHotkeys:
    def test_restarts_listener_and_returns_reloaded(self) -> None:
        mock_mgr = _make_mock_manager()
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            response = client.post("/api/hotkeys/reload")

        assert response.status_code == 200
        assert response.json() == {"reloaded": True}
        mock_mgr.reload.assert_called_once_with()

    def test_returns_500_when_listener_cannot_start(self) -> None:
        mock_mgr = _make_mock_manager()
        mock_mgr.reload.side_effect = HotkeyError("pynput is not installed")
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            response = client.post("/api/hotkeys/reload")

        assert response.status_code == 500
        assert "pynput" in response.json()["detail"]


# ---------------------------------------------------------------------------
# PUT /api/hotkeys/{action}
# ---------------------------------------------------------------------------


class TestUpdateHotkey:
    def test_valid_action_and_combination_returns_200(self) -> None:
        mock_mgr = _make_mock_manager()
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            response = client.put("/api/hotkeys/record", json={"combination": "ctrl+shift+r"})

        assert response.status_code == 200
        body = response.json()
        assert body["action"] == "record"
        assert body["combination"] == "ctrl+r+shift" or body["combination"] == "ctrl+shift+r"

    def test_unknown_action_returns_422(self) -> None:
        mock_mgr = _make_mock_manager()
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            response = client.put("/api/hotkeys/nonexistent", json={"combination": "ctrl+r"})

        assert response.status_code == 422

    def test_invalid_combination_returns_422(self) -> None:
        mock_mgr = _make_mock_manager()
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            # Only modifiers, no primary key
            response = client.put("/api/hotkeys/record", json={"combination": "ctrl+shift"})

        assert response.status_code == 422

    def test_conflicting_combination_returns_409(self) -> None:
        mock_mgr = _make_mock_manager()
        mock_mgr.register.side_effect = HotkeyError("conflicts with existing registration")
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            response = client.put("/api/hotkeys/record", json={"combination": "ctrl+shift+r"})

        assert response.status_code == 409

    def test_update_keeps_existing_binding_until_registration_succeeds(self) -> None:
        mock_mgr = _make_mock_manager()
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            client.put("/api/hotkeys/record", json={"combination": "ctrl+shift+r"})

        mock_mgr.unregister.assert_not_called()


# ---------------------------------------------------------------------------
# DELETE /api/hotkeys/{action}
# ---------------------------------------------------------------------------


class TestRemoveHotkey:
    def test_valid_action_returns_200(self) -> None:
        mock_mgr = _make_mock_manager()
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            response = client.delete("/api/hotkeys/record")

        assert response.status_code == 200
        body = response.json()
        assert body["action"] == "record"
        assert body["combination"] is None

    def test_unknown_action_returns_422(self) -> None:
        mock_mgr = _make_mock_manager()
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            response = client.delete("/api/hotkeys/bogus")

        assert response.status_code == 422

    def test_unregister_called_with_correct_action(self) -> None:
        mock_mgr = _make_mock_manager()
        client = _make_client()

        with patch("groundcontrol.api.routes.hotkeys.get_hotkey_manager", return_value=mock_mgr):
            client.delete("/api/hotkeys/cancel")

        mock_mgr.unregister.assert_called_once_with(HotkeyAction.CANCEL)
