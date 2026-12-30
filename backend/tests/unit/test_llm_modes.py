"""Unit tests for LLM mode management (Task 9.x - LLM Modes feature).

Covers:
- ``_default_modes()`` factory (7 modes, correct IDs, required fields)
- ``_sorted_modes()`` ordering (favourites first, then sort_order, then name)
- ``_mode_to_response()`` helper (is_active flag)
- API endpoints via TestClient: list, create, update, delete, set-active,
  toggle-favourite, toggle-pin
- Pipeline uses active mode prompt (not the legacy prompt_template)
- Ask AI mode is not processed by the pipeline (pipeline skips LLM)
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from groundcontrol.config.settings import (
    MAX_CUSTOM_MODES,
    VOICE_AGENT_MODE_ID,
    LLMMode,
    _default_modes,
    get_settings,
    override_settings,
)
from groundcontrol.context import CapturedContext

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client() -> TestClient:
    """Return a TestClient with just the LLM router mounted."""
    from groundcontrol.api.routes.llm import router

    app = FastAPI()
    app.include_router(router, prefix="/api")
    return TestClient(app)


def _settings_with_modes(
    modes: list[LLMMode] | None = None,
    active_mode_id: str = "default",
) -> None:
    """Override the global settings singleton with the given mode list."""
    cfg = get_settings()
    updated_llm = cfg.llm.model_copy(
        update={
            "modes": modes if modes is not None else _default_modes(),
            "active_mode_id": active_mode_id,
        }
    )
    override_settings(cfg.model_copy(update={"llm": updated_llm}))


# ---------------------------------------------------------------------------
# _default_modes()
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestDefaultModes:
    def test_returns_seven_modes(self) -> None:
        modes = _default_modes()
        assert len(modes) == 7

    def test_expected_ids(self) -> None:
        ids = {m.id for m in _default_modes()}
        assert ids == {
            "default",
            "professional",
            "friendly",
            "casual",
            "technical",
            "ask_ai",
            "voice_agent",
        }

    def test_all_builtin(self) -> None:
        assert all(m.is_builtin for m in _default_modes())

    def test_all_have_text_placeholder(self) -> None:
        for mode in _default_modes():
            assert "{text}" in mode.prompt_template, (
                f"Mode {mode.id!r} missing {{text}} placeholder"
            )

    def test_voice_agent_mode_is_first_and_passes_text_through(self) -> None:
        agent = next(m for m in _default_modes() if m.id == VOICE_AGENT_MODE_ID)
        assert agent.sort_order == -1
        assert agent.prompt_template == "{text}"
        assert agent.sort_order < min(m.sort_order for m in _default_modes() if m.id != agent.id)

    def test_ask_ai_has_instruction_placeholder(self) -> None:
        ask_ai = next(m for m in _default_modes() if m.id == "ask_ai")
        assert "{instruction}" in ask_ai.prompt_template

    def test_text_modes_are_pinned_and_ai_features_are_separate(self) -> None:
        pinned = {mode.id for mode in _default_modes() if mode.is_pinned}
        assert pinned == {"default", "professional", "friendly", "casual", "technical"}
        unpinned = {mode.id for mode in _default_modes() if not mode.is_pinned}
        assert unpinned == {"voice_agent", "ask_ai"}

    def test_max_custom_modes_constant(self) -> None:
        assert MAX_CUSTOM_MODES == 10


# ---------------------------------------------------------------------------
# _sorted_modes()
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestSortedModes:
    def _make_mode(
        self, *, id: str, is_favourite: bool = False, sort_order: int = 0, name: str = "Z"
    ) -> LLMMode:
        return LLMMode(
            id=id,
            name=name,
            prompt_template="{text}",
            is_favourite=is_favourite,
            sort_order=sort_order,
        )

    def test_favourites_come_first(self) -> None:
        from groundcontrol.api.routes.llm import _sorted_modes

        a = self._make_mode(id="a", is_favourite=False, sort_order=0)
        b = self._make_mode(id="b", is_favourite=True, sort_order=99)
        result = _sorted_modes([a, b])
        assert result[0].id == "b"
        assert result[1].id == "a"

    def test_then_sort_order(self) -> None:
        from groundcontrol.api.routes.llm import _sorted_modes

        a = self._make_mode(id="a", sort_order=2)
        b = self._make_mode(id="b", sort_order=1)
        result = _sorted_modes([a, b])
        assert result[0].id == "b"

    def test_then_name_alphabetical(self) -> None:
        from groundcontrol.api.routes.llm import _sorted_modes

        a = self._make_mode(id="a", sort_order=0, name="Zebra")
        b = self._make_mode(id="b", sort_order=0, name="Apple")
        result = _sorted_modes([a, b])
        assert result[0].id == "b"


# ---------------------------------------------------------------------------
# _mode_to_response()
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestModeToResponse:
    def test_is_active_true_when_id_matches(self) -> None:
        from groundcontrol.api.routes.llm import _mode_to_response

        mode = LLMMode(id="default", name="Default", prompt_template="{text}", is_builtin=True)
        resp = _mode_to_response(mode, active_mode_id="default")
        assert resp.is_active is True

    def test_is_active_false_when_id_differs(self) -> None:
        from groundcontrol.api.routes.llm import _mode_to_response

        mode = LLMMode(
            id="professional", name="Professional", prompt_template="{text}", is_builtin=True
        )
        resp = _mode_to_response(mode, active_mode_id="default")
        assert resp.is_active is False

    def test_response_fields_mapped(self) -> None:
        from groundcontrol.api.routes.llm import _mode_to_response

        mode = LLMMode(
            id="custom_abc",
            name="My Mode",
            emoji="🔥",
            prompt_template="Do this: {text}",
            is_builtin=False,
            is_favourite=True,
            is_pinned=True,
            sort_order=7,
        )
        resp = _mode_to_response(mode, active_mode_id="default")
        assert resp.id == "custom_abc"
        assert resp.emoji == "🔥"
        assert resp.is_favourite is True
        assert resp.is_pinned is True
        assert resp.sort_order == 7
        assert resp.is_active is False


# ---------------------------------------------------------------------------
# GET /api/llm/modes
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestListModes:
    def test_returns_all_default_modes(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.get("/api/llm/modes")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["modes"]) == 7
        assert data["active_mode_id"] == "default"

    def test_active_mode_is_flagged(self) -> None:
        _settings_with_modes(active_mode_id="professional")
        client = _make_client()
        data = client.get("/api/llm/modes").json()
        active = next(m for m in data["modes"] if m["id"] == "professional")
        assert active["is_active"] is True
        others = [m for m in data["modes"] if m["id"] != "professional"]
        assert all(not m["is_active"] for m in others)

    def test_favourites_appear_first(self) -> None:
        modes = _default_modes()
        # Mark 'technical' as favourite
        modes = [
            m.model_copy(update={"is_favourite": True}) if m.id == "technical" else m for m in modes
        ]
        _settings_with_modes(modes=modes)
        client = _make_client()
        data = client.get("/api/llm/modes").json()
        assert data["modes"][0]["id"] == "technical"


# ---------------------------------------------------------------------------
# POST /api/llm/modes
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestCreateMode:
    def test_creates_custom_mode(self) -> None:
        _settings_with_modes()
        client = _make_client()
        payload = {"name": "Test Mode", "emoji": "🚀", "prompt_template": "Do: {text}"}
        resp = client.post("/api/llm/modes", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Test Mode"
        assert data["emoji"] == "🚀"
        assert data["is_builtin"] is False
        assert data["id"].startswith("custom_")

    def test_rejects_missing_text_placeholder(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.post(
            "/api/llm/modes",
            json={"name": "Bad", "emoji": "❌", "prompt_template": "No placeholder here"},
        )
        assert resp.status_code == 422

    def test_rejects_when_max_custom_modes_reached(self) -> None:
        # Fill up to MAX_CUSTOM_MODES custom modes
        defaults = _default_modes()
        custom = [
            LLMMode(
                id=f"custom_{i:04d}",
                name=f"Mode {i}",
                prompt_template="{text}",
                is_builtin=False,
                sort_order=i + 10,
            )
            for i in range(MAX_CUSTOM_MODES)
        ]
        _settings_with_modes(modes=defaults + custom)
        client = _make_client()
        resp = client.post(
            "/api/llm/modes",
            json={"name": "Over limit", "emoji": "X", "prompt_template": "Process this: {text}"},
        )
        assert resp.status_code == 409

    def test_persists_to_settings(self) -> None:
        _settings_with_modes()
        client = _make_client()
        client.post(
            "/api/llm/modes",
            json={"name": "Persist Test", "emoji": "💾", "prompt_template": "{text} - done"},
        )
        cfg = get_settings()
        names = [m.name for m in cfg.llm.modes]
        assert "Persist Test" in names


# ---------------------------------------------------------------------------
# PATCH /api/llm/modes/{mode_id}
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestUpdateMode:
    def test_update_name(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.patch("/api/llm/modes/professional", json={"name": "Pro Mode"})
        assert resp.status_code == 200
        assert resp.json()["name"] == "Pro Mode"

    def test_update_emoji(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.patch("/api/llm/modes/default", json={"emoji": "🌟"})
        assert resp.status_code == 200
        assert resp.json()["emoji"] == "🌟"

    def test_update_prompt_template(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.patch("/api/llm/modes/default", json={"prompt_template": "New: {text}"})
        assert resp.status_code == 200
        assert resp.json()["prompt_template"] == "New: {text}"

    def test_update_rejects_prompt_without_text_placeholder(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.patch("/api/llm/modes/default", json={"prompt_template": "No placeholder"})
        assert resp.status_code == 422

    def test_update_favourite_flag(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.patch("/api/llm/modes/casual", json={"is_favourite": True})
        assert resp.status_code == 200
        assert resp.json()["is_favourite"] is True

    def test_returns_404_for_unknown_mode(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.patch("/api/llm/modes/does_not_exist", json={"name": "X"})
        assert resp.status_code == 404

    def test_rejects_voice_agent_prompt_edit(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.patch(
            f"/api/llm/modes/{VOICE_AGENT_MODE_ID}", json={"prompt_template": "New: {text}"}
        )
        assert resp.status_code == 422
        agent = next(m for m in get_settings().llm.modes if m.id == VOICE_AGENT_MODE_ID)
        assert agent.prompt_template == "{text}"

    def test_voice_agent_name_can_still_be_edited(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.patch(f"/api/llm/modes/{VOICE_AGENT_MODE_ID}", json={"name": "Buddy"})
        assert resp.status_code == 200
        assert resp.json()["name"] == "Buddy"


# ---------------------------------------------------------------------------
# DELETE /api/llm/modes/{mode_id}
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestDeleteMode:
    def test_deletes_custom_mode(self) -> None:
        custom = LLMMode(
            id="custom_del", name="To delete", prompt_template="{text}", is_builtin=False
        )
        _settings_with_modes(modes=[*_default_modes(), custom])
        client = _make_client()
        resp = client.delete("/api/llm/modes/custom_del")
        assert resp.status_code == 204
        cfg = get_settings()
        assert not any(m.id == "custom_del" for m in cfg.llm.modes)

    def test_cannot_delete_builtin_mode(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.delete("/api/llm/modes/default")
        assert resp.status_code == 403

    def test_returns_404_for_unknown_mode(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.delete("/api/llm/modes/no_such_mode")
        assert resp.status_code == 404

    def test_active_mode_falls_back_to_default_on_delete(self) -> None:
        custom = LLMMode(id="custom_act", name="Active", prompt_template="{text}", is_builtin=False)
        _settings_with_modes(modes=[*_default_modes(), custom], active_mode_id="custom_act")
        client = _make_client()
        client.delete("/api/llm/modes/custom_act")
        cfg = get_settings()
        assert cfg.llm.active_mode_id == "default"


# ---------------------------------------------------------------------------
# POST /api/llm/modes/active
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestSetActiveMode:
    def test_sets_active_mode(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.post("/api/llm/modes/active", json={"mode_id": "professional"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["active_mode_id"] == "professional"
        active_modes = [m for m in data["modes"] if m["is_active"]]
        assert len(active_modes) == 1
        assert active_modes[0]["id"] == "professional"

    def test_returns_404_for_unknown_mode_id(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.post("/api/llm/modes/active", json={"mode_id": "not_a_mode"})
        assert resp.status_code == 404

    def test_persists_to_settings(self) -> None:
        _settings_with_modes()
        client = _make_client()
        client.post("/api/llm/modes/active", json={"mode_id": "friendly"})
        assert get_settings().llm.active_mode_id == "friendly"

    def test_activating_voice_agent_warms_up_agent(self) -> None:
        _settings_with_modes()
        cfg = get_settings()
        override_settings(
            cfg.model_copy(update={"llm": cfg.llm.model_copy(update={"enabled": True})})
        )
        client = _make_client()
        agent = MagicMock()
        client.app.state.voice_agent = agent  # type: ignore[attr-defined]
        with patch("groundcontrol.voice.kokoro_model_available", return_value=True):
            resp = client.post("/api/llm/modes/active", json={"mode_id": VOICE_AGENT_MODE_ID})
        assert resp.status_code == 200
        agent.warm_up.assert_called_once_with()

    def test_voice_agent_requires_kokoro_model(self) -> None:
        _settings_with_modes()
        cfg = get_settings()
        override_settings(
            cfg.model_copy(update={"llm": cfg.llm.model_copy(update={"enabled": True})})
        )
        client = _make_client()
        with patch("groundcontrol.voice.kokoro_model_available", return_value=False):
            resp = client.post("/api/llm/modes/active", json={"mode_id": VOICE_AGENT_MODE_ID})
        assert resp.status_code == 409
        assert "Kokoro-82M" in resp.json()["detail"]
        assert get_settings().llm.active_mode_id == "default"

    def test_voice_agent_requires_enabled_llm(self) -> None:
        _settings_with_modes()
        cfg = get_settings()
        override_settings(
            cfg.model_copy(update={"llm": cfg.llm.model_copy(update={"enabled": False})})
        )
        client = _make_client()
        resp = client.post("/api/llm/modes/active", json={"mode_id": VOICE_AGENT_MODE_ID})
        assert resp.status_code == 409
        assert "Enable an LLM" in resp.json()["detail"]

    def test_activating_other_mode_does_not_warm_up_agent(self) -> None:
        _settings_with_modes()
        client = _make_client()
        agent = MagicMock()
        client.app.state.voice_agent = agent  # type: ignore[attr-defined]
        client.post("/api/llm/modes/active", json={"mode_id": "friendly"})
        agent.warm_up.assert_not_called()

    def test_leaving_voice_agent_interrupts_an_active_answer(self) -> None:
        _settings_with_modes(active_mode_id=VOICE_AGENT_MODE_ID)
        client = _make_client()
        agent = MagicMock()
        client.app.state.voice_agent = agent  # type: ignore[attr-defined]
        resp = client.post("/api/llm/modes/active", json={"mode_id": "default"})
        assert resp.status_code == 200
        agent.interrupt.assert_called_once_with("mode_changed")

    def test_hotkey_mode_change_can_skip_cold_polish_warmup(self) -> None:
        _settings_with_modes(active_mode_id="voice_agent")
        client = _make_client()
        with patch("groundcontrol.api.routes.llm._sync_polish_runtime_for_mode") as sync:
            resp = client.post("/api/llm/modes/active?warm=false", json={"mode_id": "default"})
        assert resp.status_code == 200
        sync.assert_called_once_with("default", warm=False)


# ---------------------------------------------------------------------------
# POST /api/llm/modes/{mode_id}/favourite
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestToggleFavourite:
    def test_toggle_on(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.post("/api/llm/modes/casual/favourite")
        assert resp.status_code == 200
        assert resp.json()["is_favourite"] is True

    def test_toggle_off(self) -> None:
        modes = [
            m.model_copy(update={"is_favourite": True}) if m.id == "casual" else m
            for m in _default_modes()
        ]
        _settings_with_modes(modes=modes)
        client = _make_client()
        resp = client.post("/api/llm/modes/casual/favourite")
        assert resp.status_code == 200
        assert resp.json()["is_favourite"] is False

    def test_returns_404_for_unknown_mode(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.post("/api/llm/modes/ghost/favourite")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /api/llm/modes/{mode_id}/pin
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTogglePin:
    def test_toggle_pin_off(self) -> None:
        # All built-in modes start pinned; toggling turns it off.
        _settings_with_modes()
        client = _make_client()
        resp = client.post("/api/llm/modes/professional/pin")
        assert resp.status_code == 200
        assert resp.json()["is_pinned"] is False

    def test_toggle_pin_on(self) -> None:
        # Toggle twice: first off (was on), then back on.
        _settings_with_modes()
        client = _make_client()
        client.post("/api/llm/modes/default/pin")  # off
        resp = client.post("/api/llm/modes/default/pin")  # on
        assert resp.status_code == 200
        assert resp.json()["is_pinned"] is True

    def test_returns_404_for_unknown_mode(self) -> None:
        _settings_with_modes()
        client = _make_client()
        resp = client.post("/api/llm/modes/nope/pin")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Pipeline integration: active mode prompt resolution
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestPipelineActiveModePrompt:
    def test_pipeline_uses_active_mode_prompt(self) -> None:
        """Active mode's prompt_template is accessible from settings for pipeline construction."""
        _settings_with_modes(active_mode_id="professional")
        cfg = get_settings()
        active = next(m for m in cfg.llm.modes if m.id == "professional")
        # The pipeline __init__.py resolves active mode's prompt from cfg.llm.modes.
        # Verify the resolution logic directly: look up active_mode_id in modes list.
        resolved = next(
            (m.prompt_template for m in cfg.llm.modes if m.id == cfg.llm.active_mode_id),
            cfg.llm.prompt_template,
        )
        assert resolved == active.prompt_template
        assert "{text}" in resolved

    def test_ask_ai_mode_sends_question_and_context_to_llm(self) -> None:
        """DefaultTranscriptionPipeline with ask_ai uses transcribed audio as question."""
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        mock_vad = MagicMock()
        mock_speech = MagicMock()
        mock_llm_provider = MagicMock()

        import numpy as np

        from groundcontrol.audio._types import AudioBuffer

        audio_data = np.full(16000, 0.01, dtype=np.float32)
        audio_buffer = AudioBuffer(data=audio_data, sample_rate=16000, duration_seconds=1.0)

        mock_vad.is_loaded.return_value = True
        mock_vad.filter_speech.return_value = audio_data

        stt_result = MagicMock()
        stt_result.text = "what does this function do"
        stt_result.language = "en"
        stt_result.latency_seconds = 0.1
        mock_speech.is_loaded.return_value = True
        mock_speech.transcribe.return_value = stt_result

        mock_llm_provider.generate.return_value = "This function calculates the sum."

        pipeline = DefaultTranscriptionPipeline(
            vad=mock_vad,
            speech_engine=mock_speech,
            llm_provider=mock_llm_provider,
            llm_enabled=True,
            prompt_template="Context:\n{text}\n\nQuestion:\n{instruction}",
            active_mode_id="ask_ai",
        )

        with (
            patch("groundcontrol.system.clipboard.copy_text", return_value=None),
            patch("groundcontrol.system.clipboard.paste_text", return_value=None),
        ):
            result = pipeline.run(
                audio_buffer,
                context=CapturedContext(text="def add(a, b): return a + b"),
            )

        # LLM must be called with clipboard context as {text} and
        # transcribed audio as {instruction}.
        mock_llm_provider.generate.assert_called_once()
        prompt = mock_llm_provider.generate.call_args[0][0]
        assert prompt == (
            "Context:\ndef add(a, b): return a + b\n\nQuestion:\nwhat does this function do"
        )

        assert result is not None
        assert result.text == "This function calculates the sum."

    def test_ask_ai_mode_works_without_context(self) -> None:
        """Ask AI mode handles missing clipboard context gracefully."""
        from groundcontrol.pipeline._runner import DefaultTranscriptionPipeline

        mock_vad = MagicMock()
        mock_speech = MagicMock()
        mock_llm_provider = MagicMock()

        import numpy as np

        from groundcontrol.audio._types import AudioBuffer

        audio_data = np.full(16000, 0.01, dtype=np.float32)
        audio_buffer = AudioBuffer(data=audio_data, sample_rate=16000, duration_seconds=1.0)

        mock_vad.is_loaded.return_value = True
        mock_vad.filter_speech.return_value = audio_data

        stt_result = MagicMock()
        stt_result.text = "what is the capital of France"
        stt_result.language = "en"
        stt_result.latency_seconds = 0.1
        mock_speech.is_loaded.return_value = True
        mock_speech.transcribe.return_value = stt_result

        mock_llm_provider.generate.return_value = "Paris"

        pipeline = DefaultTranscriptionPipeline(
            vad=mock_vad,
            speech_engine=mock_speech,
            llm_provider=mock_llm_provider,
            llm_enabled=True,
            prompt_template="Context:\n{text}\n\nQuestion:\n{instruction}",
            active_mode_id="ask_ai",
        )

        with (
            patch("groundcontrol.system.clipboard.copy_text", return_value=None),
            patch("groundcontrol.system.clipboard.paste_text", return_value=None),
        ):
            result = pipeline.run(audio_buffer, context=None)

        # LLM called with empty context and transcribed question.
        mock_llm_provider.generate.assert_called_once()
        prompt = mock_llm_provider.generate.call_args[0][0]
        assert prompt == "Context:\n\n\nQuestion:\nwhat is the capital of France"

        assert result is not None
        assert result.text == "Paris"
