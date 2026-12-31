"""Unit tests for non-blocking startup: lifespan, health and pipeline guards."""

from __future__ import annotations

import threading
from contextlib import ExitStack, contextmanager
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from groundcontrol.api.app import (
    _build_recording_controller,
    create_app,
    resolve_startup_model_id,
)
from groundcontrol.api.models import WebSocketMessage, WebSocketMessageType
from groundcontrol.config.settings import (
    VOICE_AGENT_MODE_ID,
    GeneralSettings,
    Settings,
    SpeechSettings,
    get_settings,
    override_settings,
)
from groundcontrol.models._types import ModelInfo, ModelType
from groundcontrol.service import DefaultServiceManager, set_service_manager
from groundcontrol.speech import ModelLoadState, ModelMetadata, SpeechError, set_speech_engine

if TYPE_CHECKING:
    from collections.abc import Generator, Iterator

_TIMEOUT = 5.0


class _BlockingEngine:
    """Speech engine double whose ``load`` blocks until released."""

    def __init__(self) -> None:
        self.gate = threading.Event()
        self.entered = threading.Event()
        self.loaded = False
        self.loading = False
        self.load_calls: list[str] = []
        self.unload_calls = 0
        self.fail_ids: set[str] = set()

    @property
    def is_loading(self) -> bool:
        return self.loading

    def is_loaded(self) -> bool:
        return self.loaded

    def load(self, model_id: str = "whisper-base", device: str = "auto") -> None:
        self.load_calls.append(model_id)
        self.loading = True
        self.entered.set()
        try:
            assert self.gate.wait(_TIMEOUT)
            if model_id in self.fail_ids:
                raise SpeechError(f"cannot load {model_id}")
            self.loaded = True
        finally:
            self.loading = False

    def unload(self) -> None:
        self.unload_calls += 1
        self.loaded = False

    def metadata(self) -> ModelMetadata:
        return ModelMetadata(model_size="small", device="cpu", compute_type="int8")


def _collect(app: FastAPI) -> list[WebSocketMessage]:
    """Replace the app's WS broadcaster with a list collector."""
    messages: list[WebSocketMessage] = []
    app.state.broadcast_ws_message = messages.append
    return messages


@pytest.fixture
def engine() -> Iterator[_BlockingEngine]:
    fake = _BlockingEngine()
    set_speech_engine(fake)  # type: ignore[arg-type]
    yield fake
    fake.gate.set()
    set_speech_engine(None)


@contextmanager
def _run_lifespan(
    param: str | tuple[str | None, bool] | None,
    *,
    installed: bool = True,
) -> Generator[tuple[TestClient, dict[str, MagicMock]]]:
    """Run the real lifespan with audio/hotkey/pipeline collaborators replaced by mocks."""
    persisted_model_id, onboarding_completed = param if isinstance(param, tuple) else (param, False)
    settings = Settings(
        host="127.0.0.1",
        port=8741,
        debug=True,
        version="0.1.0",
        allowed_origins=["http://testclient"],
        speech=SpeechSettings(active_model_id=persisted_model_id),
        general=GeneralSettings(onboarding_completed=onboarding_completed),
    )
    override_settings(settings)
    manager = DefaultServiceManager()
    set_service_manager(manager)
    app = create_app(settings, manager)

    mocks = {
        "vad": MagicMock(),
        "capture": MagicMock(),
        "pipeline": MagicMock(),
        "hotkeys": MagicMock(),
    }
    mocks["vad"].is_loaded.return_value = False
    mocks["capture"].drain.return_value = b""
    mocks["pipeline"].run.return_value = None
    registry = MagicMock()
    registry.get_model.side_effect = lambda model_id: ModelInfo(
        id=model_id,
        name=model_id,
        model_type=ModelType.WHISPER,
        path=f"/tmp/models/{model_id}",
        is_installed=installed,
    )
    with ExitStack() as stack:
        stack.enter_context(
            patch("groundcontrol.api.app.get_model_registry", return_value=registry)
        )
        stack.enter_context(
            patch("groundcontrol.audio.get_device_manager", return_value=MagicMock())
        )
        stack.enter_context(
            patch("groundcontrol.audio.get_capture_engine", return_value=mocks["capture"])
        )
        stack.enter_context(patch("groundcontrol.vad.get_vad", return_value=mocks["vad"]))
        stack.enter_context(
            patch("groundcontrol.pipeline.get_pipeline", return_value=mocks["pipeline"])
        )
        stack.enter_context(
            patch("groundcontrol.hotkeys.get_hotkey_manager", return_value=mocks["hotkeys"])
        )
        stack.enter_context(patch("groundcontrol.api.app._play_beep"))
        with TestClient(app) as client:
            yield client, mocks


@pytest.fixture
def running_app(
    request: pytest.FixtureRequest, engine: _BlockingEngine
) -> Iterator[tuple[TestClient, dict[str, MagicMock]]]:
    """Run the real lifespan (see ``_run_lifespan``) for the duration of a test.

    Parametrise indirectly with a persisted ``speech.active_model_id`` or an
    ``(active_model_id, onboarding_completed)`` pair (default: a fresh install).
    """
    with _run_lifespan(getattr(request, "param", None)) as running:
        yield running


@pytest.mark.unit
def test_shutdown_unloads_the_speech_engine(engine: _BlockingEngine) -> None:
    engine.gate.set()
    with _run_lifespan(None) as (client, _):
        assert client.app.state.model_coordinator.wait_until_ready(_TIMEOUT)  # type: ignore[attr-defined]
        assert engine.unload_calls == 0

    assert engine.unload_calls == 1
    assert engine.loaded is False


@pytest.mark.unit
def test_shutdown_unloads_the_speech_engine_while_a_load_is_in_flight(
    engine: _BlockingEngine,
) -> None:
    with _run_lifespan(None) as (client, _):
        coordinator = client.app.state.model_coordinator  # type: ignore[attr-defined]
        assert engine.entered.wait(_TIMEOUT)
        assert engine.loading is True

    assert engine.unload_calls >= 1
    engine.gate.set()
    assert coordinator.wait_until_ready(_TIMEOUT)


@pytest.mark.unit
def test_health_is_served_while_model_is_loading(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    client, _ = running_app
    assert engine.entered.wait(_TIMEOUT)

    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["speech_model"] == "loading"

    engine.gate.set()
    assert client.app.state.model_coordinator.wait_until_ready(_TIMEOUT)  # type: ignore[attr-defined]
    assert client.get("/api/health").json()["speech_model"] == "ready"


@pytest.mark.unit
@pytest.mark.parametrize("running_app", [(None, False)], indirect=True)
def test_startup_loads_phonon_2_on_a_fresh_install(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    assert engine.entered.wait(_TIMEOUT)
    engine.gate.set()

    assert engine.load_calls == ["phonon-2.5-en"]


@pytest.mark.unit
def test_startup_skips_model_load_when_model_is_not_downloaded(
    engine: _BlockingEngine,
) -> None:
    with _run_lifespan(None, installed=False) as (client, _):
        assert not engine.entered.wait(0.3)
        assert engine.load_calls == []
        assert client.get("/api/health").json()["speech_model"] == "idle"


@pytest.mark.unit
def test_startup_still_runs_after_skipping_missing_model(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    client, _ = running_app
    assert engine.entered.wait(_TIMEOUT)
    engine.gate.set()
    assert client.get("/api/health").json()["status"] == "ok"


@pytest.mark.unit
@pytest.mark.parametrize("running_app", [(None, True)], indirect=True)
def test_startup_uses_default_when_no_model_is_persisted(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    assert engine.entered.wait(_TIMEOUT)
    engine.gate.set()

    assert engine.load_calls == ["phonon-2.5-en"]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("active_model_id", "expected"),
    [
        ("whisper-base", "whisper-base"),
        ("phonon-2", "phonon-2"),
        (None, "phonon-2.5-en"),
        ("small", "whisper-small"),
        ("whisper-custom", "whisper-custom"),
    ],
)
def test_resolve_startup_model_id(active_model_id: str | None, expected: str) -> None:
    assert resolve_startup_model_id(active_model_id) == expected


def test_resolve_startup_model_id_preserves_registered_custom_id() -> None:
    registry = MagicMock()
    registry.get_model.side_effect = lambda model_id: (
        ModelInfo(
            id="my-phonon-one",
            name="My Phonon One",
            model_type=ModelType.PHONON,
            path="/tmp/my-phonon-one",
            is_installed=True,
            engine="phonon",
            tags=["imported", "phonon"],
        )
        if model_id == "my-phonon-one"
        else None
    )
    with patch("groundcontrol.api.app.get_model_registry", return_value=registry):
        assert resolve_startup_model_id("my-phonon-one") == "my-phonon-one"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("running_app", "expected"),
    [("small", "whisper-small"), ("whisper-tiny", "whisper-tiny")],
    indirect=["running_app"],
)
def test_startup_normalises_the_persisted_model_id(
    running_app: tuple[TestClient, dict[str, MagicMock]],
    engine: _BlockingEngine,
    expected: str,
) -> None:
    assert engine.entered.wait(_TIMEOUT)
    engine.gate.set()

    assert engine.load_calls == [expected]


@pytest.mark.unit
def test_startup_falls_back_to_whisper_small_when_the_model_fails(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    client, _ = running_app
    engine.fail_ids = {"phonon-2.5-en"}
    engine.gate.set()
    assert client.app.state.model_coordinator.wait_until_ready(_TIMEOUT)  # type: ignore[attr-defined]

    assert engine.load_calls == ["phonon-2.5-en", "whisper-small"]
    assert client.get("/api/health").json()["speech_model"] == "ready"


@pytest.mark.unit
def test_lifespan_preloads_vad_in_background(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    _, mocks = running_app
    engine.gate.set()

    deadline = threading.Event()
    for _ in range(int(_TIMEOUT * 100)):
        if mocks["vad"].load.called:
            break
        deadline.wait(0.01)

    mocks["vad"].load.assert_called_once()


@pytest.mark.unit
def test_hotkey_release_waits_for_model_then_runs_pipeline(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    client, mocks = running_app
    app: FastAPI = client.app  # type: ignore[assignment]
    assert engine.entered.wait(_TIMEOUT)
    messages = _collect(app)
    ran = threading.Event()
    mocks["pipeline"].run.side_effect = lambda *a, **k: ran.set()  # type: ignore[func-returns-value]

    app.state.hotkey_on_record_release()
    assert not ran.wait(0.2)

    engine.gate.set()
    assert ran.wait(_TIMEOUT)
    assert all(
        m.payload.get("reason") != "model_loading"
        for m in messages
        if m.type is WebSocketMessageType.PIPELINE_SKIPPED
    )


@pytest.mark.unit
def test_hotkey_release_skips_pipeline_when_model_load_times_out(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    client, mocks = running_app
    app: FastAPI = client.app  # type: ignore[assignment]
    assert engine.entered.wait(_TIMEOUT)
    messages = _collect(app)
    skipped = threading.Event()

    def _record(msg: WebSocketMessage) -> None:
        messages.append(msg)
        if msg.type is WebSocketMessageType.PIPELINE_SKIPPED:
            skipped.set()

    app.state.broadcast_ws_message = _record
    coordinator = MagicMock()
    coordinator.wait_until_ready.return_value = False
    app.state.model_coordinator = coordinator

    app.state.hotkey_on_record_release()
    assert skipped.wait(_TIMEOUT)

    coordinator.wait_until_ready.assert_called_once()
    mocks["pipeline"].run.assert_not_called()
    reasons = [
        m.payload["reason"] for m in messages if m.type is WebSocketMessageType.PIPELINE_SKIPPED
    ]
    assert reasons == ["model_loading"]


def _recording_app(coordinator: Any) -> tuple[TestClient, list[WebSocketMessage]]:
    from groundcontrol.api.routes.recording import router
    from groundcontrol.pipeline import PipelineSession
    from groundcontrol.speech import PIPELINE_READY_TIMEOUT_SECONDS

    app = FastAPI()
    capture = MagicMock()
    capture.is_recording.return_value = True
    capture.drain.return_value = b""
    app.state.capture_engine = capture
    app.state.model_coordinator = coordinator
    messages = _collect(app)

    def pipeline_factory() -> Any:
        from groundcontrol.pipeline import get_pipeline

        return get_pipeline()

    app.state.pipeline_session = PipelineSession(
        pipeline_factory,
        lambda event, payload: app.state.broadcast_ws_message(
            WebSocketMessage(type=WebSocketMessageType(event), payload=payload)
        ),
        MagicMock(),
        lambda: (
            "model_loading"
            if not coordinator.wait_until_ready(PIPELINE_READY_TIMEOUT_SECONDS)
            else "model_error"
            if coordinator.state is ModelLoadState.ERROR
            else None
        ),
    )
    app.state.recording_controller = _build_recording_controller(app, None)
    app.include_router(router, prefix="/api")
    return TestClient(app), messages


def _wait_for(messages: list[WebSocketMessage], msg_type: WebSocketMessageType) -> None:
    pause = threading.Event()
    for _ in range(int(_TIMEOUT * 100)):
        if any(m.type is msg_type for m in messages):
            return
        pause.wait(0.01)
    raise AssertionError(f"{msg_type} was never broadcast")


@pytest.mark.unit
def test_recording_stop_runs_pipeline_once_model_is_ready() -> None:
    coordinator = MagicMock()
    coordinator.wait_until_ready.return_value = True
    client, messages = _recording_app(coordinator)
    pipeline = MagicMock()
    pipeline.run.return_value = None

    with patch("groundcontrol.pipeline.get_pipeline", return_value=pipeline):
        assert client.post("/api/recording/stop").status_code == 200
        _wait_for(messages, WebSocketMessageType.PIPELINE_SKIPPED)

    coordinator.wait_until_ready.assert_called_once()
    pipeline.run.assert_called_once()
    assert messages[-1].payload == {"reason": "no_speech"}


@pytest.mark.unit
def test_recording_stop_skips_pipeline_when_model_still_loading() -> None:
    coordinator = MagicMock()
    coordinator.wait_until_ready.return_value = False
    client, messages = _recording_app(coordinator)
    pipeline = MagicMock()

    with patch("groundcontrol.pipeline.get_pipeline", return_value=pipeline):
        assert client.post("/api/recording/stop").status_code == 200
        _wait_for(messages, WebSocketMessageType.PIPELINE_SKIPPED)

    pipeline.run.assert_not_called()
    assert messages[-1].payload == {"reason": "model_loading"}


@pytest.mark.unit
def test_health_falls_back_to_engine_state_without_coordinator(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    client, _ = running_app
    engine.gate.set()
    assert client.app.state.model_coordinator.wait_until_ready(_TIMEOUT)  # type: ignore[attr-defined]
    client.app.state.model_coordinator = None  # type: ignore[attr-defined]

    assert client.get("/api/health").json()["speech_model"] == "ready"

    engine.loaded = False
    assert client.get("/api/health").json()["speech_model"] == "idle"


def _skip_reasons(messages: list[WebSocketMessage]) -> list[str]:
    return [
        m.payload["reason"] for m in messages if m.type is WebSocketMessageType.PIPELINE_SKIPPED
    ]


@pytest.mark.unit
def test_hotkey_release_skips_pipeline_when_model_load_failed(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    client, mocks = running_app
    app: FastAPI = client.app  # type: ignore[assignment]
    engine.gate.set()
    assert app.state.model_coordinator.wait_until_ready(_TIMEOUT)
    messages = _collect(app)
    coordinator = MagicMock()
    coordinator.wait_until_ready.return_value = True
    coordinator.state = ModelLoadState.ERROR
    app.state.model_coordinator = coordinator

    app.state.hotkey_on_record_release()
    _wait_for(messages, WebSocketMessageType.PIPELINE_SKIPPED)

    mocks["pipeline"].run.assert_not_called()
    assert _skip_reasons(messages) == ["model_error"]


@pytest.mark.unit
def test_hotkey_release_still_runs_pipeline_when_model_idle(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    client, mocks = running_app
    app: FastAPI = client.app  # type: ignore[assignment]
    engine.gate.set()
    assert app.state.model_coordinator.wait_until_ready(_TIMEOUT)
    messages = _collect(app)
    coordinator = MagicMock()
    coordinator.wait_until_ready.return_value = True
    coordinator.state = ModelLoadState.IDLE
    app.state.model_coordinator = coordinator
    mocks["pipeline"].run.side_effect = RuntimeError("Speech engine is not loaded")

    app.state.hotkey_on_record_release()
    _wait_for(messages, WebSocketMessageType.ERROR)

    mocks["pipeline"].run.assert_called_once()
    assert _skip_reasons(messages) == []


@pytest.mark.unit
def test_hotkey_streaming_publishes_progress_and_pastes_segments(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    from groundcontrol.config.settings import get_settings

    client, mocks = running_app
    app: FastAPI = client.app  # type: ignore[assignment]
    engine.gate.set()
    assert app.state.model_coordinator.wait_until_ready(_TIMEOUT)
    cfg = get_settings()
    cfg.speech.streaming_transcription = True
    cfg.clipboard.auto_paste = True
    cfg.clipboard.paste_delay_ms = 175
    messages = _collect(app)
    finished = threading.Event()

    def stream(*_args: object, **kwargs: Any) -> None:
        callback = kwargs["segment_callback"]
        callback("first")
        callback("second")
        finished.set()

    mocks["pipeline"].run.side_effect = stream
    with (
        patch("groundcontrol.system.clipboard.copy_text") as copy_text,
        patch("groundcontrol.system.clipboard.paste_text") as paste_text,
    ):
        app.state.hotkey_on_record_release()
        assert finished.wait(_TIMEOUT)
        _wait_for(messages, WebSocketMessageType.PIPELINE_SKIPPED)
        assert [
            m.payload for m in messages if m.type is WebSocketMessageType.TRANSCRIPTION_PROGRESS
        ] == [
            {"segment": "first", "accumulated": "first"},
            {"segment": "second", "accumulated": "first second"},
        ]
        assert copy_text.call_count == 2
        assert paste_text.call_count == 2
        paste_text.assert_any_call(delay_seconds=0.175)
        assert mocks["pipeline"].run.call_args.kwargs["suppress_paste"] is True


@pytest.mark.unit
def test_recording_stop_skips_pipeline_when_model_load_failed() -> None:
    coordinator = MagicMock()
    coordinator.wait_until_ready.return_value = True
    coordinator.state = ModelLoadState.ERROR
    client, messages = _recording_app(coordinator)
    pipeline = MagicMock()

    with patch("groundcontrol.pipeline.get_pipeline", return_value=pipeline):
        assert client.post("/api/recording/stop").status_code == 200
        _wait_for(messages, WebSocketMessageType.PIPELINE_SKIPPED)

    pipeline.run.assert_not_called()
    assert _skip_reasons(messages) == ["model_error"]


@pytest.mark.unit
def test_recording_stop_still_runs_pipeline_when_model_idle() -> None:
    coordinator = MagicMock()
    coordinator.wait_until_ready.return_value = True
    coordinator.state = ModelLoadState.IDLE
    client, messages = _recording_app(coordinator)
    pipeline = MagicMock()
    pipeline.run.side_effect = RuntimeError("Speech engine is not loaded")

    with patch("groundcontrol.pipeline.get_pipeline", return_value=pipeline):
        assert client.post("/api/recording/stop").status_code == 200
        _wait_for(messages, WebSocketMessageType.ERROR)

    pipeline.run.assert_called_once()
    assert _skip_reasons(messages) == []


@pytest.mark.unit
@pytest.mark.parametrize("running_app", ["phonon-2"], indirect=True)
def test_persisted_transcript_uses_the_model_that_ran_and_stt_latency(
    running_app: tuple[TestClient, dict[str, MagicMock]], engine: _BlockingEngine
) -> None:
    from groundcontrol.database import SQLiteTranscriptRepository
    from groundcontrol.pipeline import PipelineResult, PipelineStageLatency

    client, _ = running_app
    app: FastAPI = client.app  # type: ignore[assignment]
    engine.gate.set()
    assert app.state.model_coordinator.wait_until_ready(_TIMEOUT)
    result = PipelineResult(
        text="hi",
        raw_text="hi",
        language="en",
        audio_duration_seconds=1.5,
        speech_ratio=1.0,
        model_id="whisper-small",
        engine="whisper",
        latency=PipelineStageLatency(transcription_seconds=0.25, total_seconds=0.4),
    )

    with patch.object(SQLiteTranscriptRepository, "create") as create:
        app.state.pipeline_session._persist(result)

    data = create.call_args.args[0]
    assert data.speech_model == "whisper-small"
    assert data.stt_latency_ms == pytest.approx(250.0)
    assert data.latency_ms == pytest.approx(400.0)


class _FakeAgent:
    """Voice Agent double recording the controller hooks it receives."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def interrupt(self, reason: str) -> None:
        self.calls.append(f"interrupt:{reason}")

    def warm_up(self) -> None:
        self.calls.append("warm_up")


class _EmptyClipboard:
    """Clipboard reader double with nothing on the clipboard."""

    def sequence_number(self) -> int:
        return 0

    def read_text(self) -> str | None:
        return None

    def read_png(self) -> bytes | None:
        return None

    def read_dib(self) -> bytes | None:
        return None

    def read_file_paths(self) -> list[str]:
        return []


@pytest.mark.unit
def test_recording_controller_clears_the_clipboard_through_the_win32_helper() -> None:
    app = FastAPI()
    app.state.capture_engine = MagicMock()
    with (
        patch("groundcontrol.context.Win32ClipboardReader", _EmptyClipboard),
        patch("groundcontrol.recording.DefaultRecordingController"),
    ):
        _build_recording_controller(app, None)
    app.state.context_snapshot_store.shutdown()


def _hotkey_start(mode_id: str, *, interrupt_on_hotkey: bool) -> _FakeAgent:
    """Start a hotkey recording through the real controller wiring and return the agent."""
    base = Settings()
    settings = base.model_copy(
        update={
            "llm": base.llm.model_copy(update={"active_mode_id": mode_id}),
            "voice_agent": base.voice_agent.model_copy(
                update={"interrupt_on_hotkey": interrupt_on_hotkey}
            ),
        }
    )
    previous = get_settings()
    app = FastAPI()
    app.state.capture_engine = MagicMock(is_recording=MagicMock(return_value=False))
    agent = _FakeAgent()
    app.state.voice_agent = agent
    override_settings(settings)
    try:
        with (
            patch("groundcontrol.context.Win32ClipboardReader", _EmptyClipboard),
            patch("groundcontrol.api.app._play_beep"),
        ):
            controller = _build_recording_controller(app, None)
            assert controller is not None
            try:
                assert controller.start("hotkey") is True
            finally:
                app.state.context_snapshot_store.shutdown()
    finally:
        override_settings(previous)
    return agent


@pytest.mark.unit
@pytest.mark.parametrize(
    ("interrupt_on_hotkey", "expected"),
    [(True, ["interrupt:barge_in", "warm_up"]), (False, ["warm_up"])],
)
def test_hotkey_start_in_voice_agent_mode_interrupts_and_warms_agent(
    interrupt_on_hotkey: bool, expected: list[str]
) -> None:
    agent = _hotkey_start(VOICE_AGENT_MODE_ID, interrupt_on_hotkey=interrupt_on_hotkey)

    assert agent.calls == expected


@pytest.mark.unit
@pytest.mark.parametrize(
    ("interrupt_on_hotkey", "expected"), [(True, ["interrupt:barge_in"]), (False, [])]
)
def test_hotkey_start_in_other_mode_never_warms_agent(
    interrupt_on_hotkey: bool, expected: list[str]
) -> None:
    agent = _hotkey_start("dictation", interrupt_on_hotkey=interrupt_on_hotkey)

    assert agent.calls == expected
