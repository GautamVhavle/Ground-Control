"""Unit tests for the speech model warm-up coordinator."""

from __future__ import annotations

import re
import threading
from typing import TYPE_CHECKING, Any

import pytest
from loguru import logger

from groundcontrol.api.models import WebSocketMessageType
from groundcontrol.speech import (
    EVENT_MODEL_ERROR,
    EVENT_MODEL_LOADED,
    EVENT_MODEL_LOADING,
    EVENT_MODEL_UNLOADED,
    ModelLoadBusyError,
    ModelLoadState,
    ModelMetadata,
    ModelWarmupCoordinator,
    SpeechError,
    StartupTask,
)
from groundcontrol.speech._types import PhononUnavailableError, WorkerCrashedError

if TYPE_CHECKING:
    from collections.abc import Iterator

_TIMEOUT = 5.0


class _FakeEngine:
    """Speech engine double whose ``load`` can block on an event or fail."""

    def __init__(self) -> None:
        self.loaded = False
        self.loading = False
        self.load_gate: threading.Event | None = None
        self.load_entered = threading.Event()
        self.load_error: Exception | None = None
        self.load_errors: dict[str, Exception] = {}
        self.load_calls: list[tuple[str, str]] = []
        self.unload_calls = 0
        self.unload_gate: threading.Event | None = None
        self.unload_entered = threading.Event()
        self.metadata_error: Exception | None = None
        self.loaded_id = ""

    @property
    def is_loading(self) -> bool:
        return self.loading

    def is_loaded(self) -> bool:
        return self.loaded

    def load(self, model_id: str = "whisper-base", device: str = "auto") -> None:
        self.load_calls.append((model_id, device))
        self.loading = True
        self.load_entered.set()
        try:
            if self.load_gate is not None:
                assert self.load_gate.wait(_TIMEOUT)
            if model_id in self.load_errors:
                raise self.load_errors[model_id]
            if self.load_error is not None:
                raise self.load_error
            self.loaded = True
            self.loaded_id = model_id
        finally:
            self.loading = False

    def unload(self) -> None:
        self.unload_calls += 1
        self.unload_entered.set()
        if self.unload_gate is not None:
            assert self.unload_gate.wait(_TIMEOUT)
        self.loaded = False

    def metadata(self) -> ModelMetadata:
        if self.metadata_error is not None:
            raise self.metadata_error
        return ModelMetadata(
            model_size="small",
            device="cpu",
            compute_type="int8",
            model_id=self.loaded_id,
            engine="whisper",
            display_name="Whisper Small",
            threads=8,
        )


class _Events:
    """Collects published events in order."""

    def __init__(self) -> None:
        self.items: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, event_type: str, payload: dict[str, Any]) -> None:
        self.items.append((event_type, payload))

    @property
    def types(self) -> list[str]:
        return [t for t, _ in self.items]


def _make(
    engine: _FakeEngine | None = None,
    tasks: list[StartupTask] | None = None,
) -> tuple[ModelWarmupCoordinator, _FakeEngine, _Events]:
    fake = engine or _FakeEngine()
    events = _Events()
    coordinator = ModelWarmupCoordinator(
        engine=fake,  # type: ignore[arg-type]
        publish=events,
        startup_tasks=tasks or [],
    )
    return coordinator, fake, events


@pytest.mark.unit
def test_event_constants_match_websocket_message_types() -> None:
    assert WebSocketMessageType(EVENT_MODEL_LOADING) is WebSocketMessageType.SPEECH_MODEL_LOADING
    assert WebSocketMessageType(EVENT_MODEL_LOADED) is WebSocketMessageType.SPEECH_MODEL_LOADED
    assert WebSocketMessageType(EVENT_MODEL_ERROR) is WebSocketMessageType.SPEECH_MODEL_ERROR
    assert WebSocketMessageType(EVENT_MODEL_UNLOADED) is WebSocketMessageType.SPEECH_MODEL_UNLOADED


@pytest.mark.unit
def test_initial_state_is_idle_and_wait_returns_immediately() -> None:
    coordinator, _, _ = _make()

    assert coordinator.state is ModelLoadState.IDLE
    assert coordinator.wait_until_ready(0) is True


@pytest.mark.unit
def test_start_returns_before_load_finishes_and_transitions_to_ready() -> None:
    engine = _FakeEngine()
    engine.load_gate = threading.Event()
    coordinator, _, events = _make(engine)

    coordinator.start("whisper-small")

    assert engine.load_entered.wait(_TIMEOUT)
    assert coordinator.state is ModelLoadState.LOADING
    assert coordinator.wait_until_ready(0.05) is False

    engine.load_gate.set()
    assert coordinator.wait_until_ready(_TIMEOUT) is True
    assert coordinator.state is ModelLoadState.READY
    assert engine.load_calls == [("whisper-small", "auto")]
    assert events.types == [EVENT_MODEL_LOADING, EVENT_MODEL_LOADED]
    payload = dict(events.items[1][1])
    assert isinstance(payload.pop("load_ms"), int)
    assert payload == {
        "model_id": "whisper-small",
        "engine": "whisper",
        "display_name": "Whisper Small",
        "device": "cpu",
        "compute_type": "int8",
        "fallback_from": None,
    }


@pytest.mark.unit
def test_start_is_loading_synchronously_before_thread_runs() -> None:
    engine = _FakeEngine()
    engine.load_gate = threading.Event()
    coordinator, _, _ = _make(engine)

    coordinator.start("whisper-small")

    assert coordinator.state is ModelLoadState.LOADING
    engine.load_gate.set()
    assert coordinator.wait_until_ready(_TIMEOUT)


@pytest.mark.unit
def test_start_transitions_to_error_and_publishes_error_event() -> None:
    engine = _FakeEngine()
    engine.load_error = SpeechError("boom")
    coordinator, _, events = _make(engine)

    coordinator.start("whisper-small")

    assert coordinator.wait_until_ready(_TIMEOUT) is True
    assert coordinator.state is ModelLoadState.ERROR
    assert events.types == [EVENT_MODEL_LOADING, EVENT_MODEL_ERROR]
    assert events.items[1][1] == {"model_id": "whisper-small", "error": "boom"}


@pytest.mark.unit
def test_start_skips_load_when_engine_already_loaded() -> None:
    engine = _FakeEngine()
    engine.loaded = True
    coordinator, _, events = _make(engine)

    coordinator.start("whisper-small")

    assert coordinator.state is ModelLoadState.READY
    assert engine.load_calls == []
    assert events.items == []


@pytest.mark.unit
def test_start_twice_only_loads_once() -> None:
    coordinator, engine, _ = _make()

    coordinator.start("whisper-small")
    coordinator.start("whisper-small")

    assert coordinator.wait_until_ready(_TIMEOUT)
    assert len(engine.load_calls) == 1


@pytest.mark.unit
def test_start_runs_optional_tasks_and_survives_their_failure() -> None:
    ran = threading.Event()

    def _fails() -> None:
        raise RuntimeError("vad broke")

    coordinator, _, _ = _make(
        tasks=[
            StartupTask("bad", _fails, "bad task failed"),
            StartupTask("good", ran.set, "good task failed"),
        ]
    )

    coordinator.start("whisper-tiny")

    assert ran.wait(_TIMEOUT)
    assert coordinator.wait_until_ready(_TIMEOUT)
    assert coordinator.state is ModelLoadState.READY


@pytest.mark.unit
def test_load_model_serialises_concurrent_loads() -> None:
    engine = _FakeEngine()
    engine.load_gate = threading.Event()
    coordinator, _, _ = _make(engine)
    result: list[bool] = []
    worker = threading.Thread(target=lambda: result.append(coordinator.load_model("whisper-tiny")))
    worker.start()
    assert engine.load_entered.wait(_TIMEOUT)

    with pytest.raises(ModelLoadBusyError):
        coordinator.load_model("whisper-base")

    engine.load_gate.set()
    worker.join(_TIMEOUT)
    assert result == [True]
    assert len(engine.load_calls) == 1


@pytest.mark.unit
def test_load_model_busy_when_engine_reports_loading() -> None:
    engine = _FakeEngine()
    engine.loading = True
    coordinator, _, _ = _make(engine)

    with pytest.raises(ModelLoadBusyError):
        coordinator.load_model("whisper-tiny")

    assert coordinator.state is ModelLoadState.IDLE


@pytest.mark.unit
def test_load_model_unloads_existing_model_and_calls_on_loaded_before_event() -> None:
    engine = _FakeEngine()
    engine.loaded = True
    coordinator, _, events = _make(engine)
    seen: list[list[str]] = []

    ok = coordinator.load_model(
        "whisper-tiny", "cpu", on_loaded=lambda: seen.append(list(events.types))
    )

    assert ok is True
    assert engine.unload_calls == 1
    assert engine.load_calls == [("whisper-tiny", "cpu")]
    assert seen == [[EVENT_MODEL_LOADING]]
    assert events.types == [EVENT_MODEL_LOADING, EVENT_MODEL_LOADED]


@pytest.mark.unit
def test_load_model_failure_returns_false_and_skips_on_loaded() -> None:
    engine = _FakeEngine()
    engine.load_error = SpeechError("no files")
    coordinator, _, _ = _make(engine)
    called: list[bool] = []

    ok = coordinator.load_model("whisper-tiny", on_loaded=lambda: called.append(True))

    assert ok is False
    assert called == []
    assert coordinator.state is ModelLoadState.ERROR


@pytest.mark.unit
def test_load_after_error_recovers_to_ready() -> None:
    engine = _FakeEngine()
    engine.load_error = SpeechError("no files")
    coordinator, _, _ = _make(engine)
    coordinator.load_model("whisper-tiny")

    engine.load_error = None
    assert coordinator.load_model("whisper-tiny") is True

    assert coordinator.state is ModelLoadState.READY


@pytest.mark.unit
def test_unload_returns_state_to_idle() -> None:
    coordinator, engine, _ = _make()
    coordinator.load_model("whisper-tiny")

    engine.unload()

    assert coordinator.state is ModelLoadState.IDLE


@pytest.mark.unit
def test_publish_failure_does_not_break_loading() -> None:
    engine = _FakeEngine()

    def _boom(_type: str, _payload: dict[str, Any]) -> None:
        raise RuntimeError("ws down")

    coordinator = ModelWarmupCoordinator(engine=engine, publish=_boom)  # type: ignore[arg-type]

    assert coordinator.load_model("whisper-tiny") is True
    assert coordinator.state is ModelLoadState.READY


@pytest.mark.unit
def test_waiter_on_pipeline_thread_proceeds_once_load_finishes() -> None:
    engine = _FakeEngine()
    engine.load_gate = threading.Event()
    coordinator, _, _ = _make(engine)
    coordinator.start("whisper-small")
    assert engine.load_entered.wait(_TIMEOUT)
    outcome: list[bool] = []
    waiter = threading.Thread(target=lambda: outcome.append(coordinator.wait_until_ready(_TIMEOUT)))
    waiter.start()

    engine.load_gate.set()
    waiter.join(_TIMEOUT)

    assert outcome == [True]
    assert coordinator.state is ModelLoadState.READY


@pytest.mark.unit
def test_unload_model_unloads_persists_then_publishes_unloaded() -> None:
    engine = _FakeEngine()
    engine.loaded = True
    coordinator, _, events = _make(engine)
    seen: list[list[str]] = []

    unloaded = coordinator.unload_model(on_unloaded=lambda: seen.append(list(events.types)))

    assert unloaded is True
    assert engine.unload_calls == 1
    assert seen == [[]]
    assert events.items == [(EVENT_MODEL_UNLOADED, {})]
    assert coordinator.state is ModelLoadState.IDLE


@pytest.mark.unit
def test_unload_model_when_nothing_loaded_is_a_noop() -> None:
    coordinator, engine, events = _make()
    called: list[bool] = []

    assert coordinator.unload_model(on_unloaded=lambda: called.append(True)) is False

    assert engine.unload_calls == 0
    assert called == []
    assert events.items == []


@pytest.mark.unit
def test_unload_model_noop_keeps_recorded_load_error() -> None:
    engine = _FakeEngine()
    engine.load_error = SpeechError("boom")
    coordinator, _, _ = _make(engine)
    coordinator.load_model("whisper-tiny")

    assert coordinator.unload_model() is False

    assert coordinator.state is ModelLoadState.ERROR


@pytest.mark.unit
def test_unload_model_is_busy_while_a_load_is_in_flight() -> None:
    engine = _FakeEngine()
    engine.load_gate = threading.Event()
    coordinator, _, _ = _make(engine)
    coordinator.start("whisper-small")
    assert engine.load_entered.wait(_TIMEOUT)

    with pytest.raises(ModelLoadBusyError):
        coordinator.unload_model()

    engine.load_gate.set()
    assert coordinator.wait_until_ready(_TIMEOUT)


@pytest.mark.unit
def test_load_model_is_busy_while_an_unload_is_in_flight() -> None:
    engine = _FakeEngine()
    engine.loaded = True
    engine.unload_gate = threading.Event()
    coordinator, _, _ = _make(engine)
    result: list[bool] = []
    worker = threading.Thread(target=lambda: result.append(coordinator.unload_model()))
    worker.start()
    assert engine.unload_entered.wait(_TIMEOUT)

    with pytest.raises(ModelLoadBusyError):
        coordinator.load_model("whisper-tiny")
    assert coordinator.state is ModelLoadState.LOADING

    engine.unload_gate.set()
    worker.join(_TIMEOUT)
    assert result == [True]
    assert engine.load_calls == []
    assert coordinator.state is ModelLoadState.IDLE


@pytest.mark.unit
def test_unload_model_releases_slot_when_on_unloaded_fails() -> None:
    engine = _FakeEngine()
    engine.loaded = True
    coordinator, _, _ = _make(engine)

    def _boom() -> None:
        raise OSError("db locked")

    with pytest.raises(OSError, match="db locked"):
        coordinator.unload_model(on_unloaded=_boom)

    assert coordinator.wait_until_ready(0) is True
    assert coordinator.load_model("whisper-tiny") is True


@pytest.mark.unit
def test_loaded_event_is_published_when_metadata_raises() -> None:
    engine = _FakeEngine()
    engine.metadata_error = SpeechError("meta gone")
    coordinator, _, events = _make(engine)

    assert coordinator.load_model("whisper-small") is True

    assert events.types == [EVENT_MODEL_LOADING, EVENT_MODEL_LOADED]
    payload = dict(events.items[1][1])
    assert isinstance(payload.pop("load_ms"), int)
    assert payload == {
        "model_id": "whisper-small",
        "engine": None,
        "display_name": None,
        "device": None,
        "compute_type": None,
        "fallback_from": None,
    }
    assert coordinator.state is ModelLoadState.READY
    assert coordinator.wait_until_ready(0) is True


@pytest.mark.unit
def test_start_publishes_loaded_event_when_metadata_raises_on_loader_thread() -> None:
    engine = _FakeEngine()
    engine.metadata_error = RuntimeError("meta gone")
    coordinator, _, events = _make(engine)

    coordinator.start("whisper-small")

    assert coordinator.wait_until_ready(_TIMEOUT)
    assert events.types == [EVENT_MODEL_LOADING, EVENT_MODEL_LOADED]


@pytest.fixture
def log_messages() -> Iterator[list[str]]:
    """Collect formatted loguru messages without touching the existing handlers."""
    messages: list[str] = []
    handler_id = logger.add(lambda message: messages.append(message.record["message"]))
    yield messages
    logger.remove(handler_id)


@pytest.mark.unit
@pytest.mark.parametrize(
    "error",
    [PhononUnavailableError("no worker"), WorkerCrashedError("died"), SpeechError("bad")],
)
def test_start_falls_back_when_the_model_fails(error: Exception, log_messages: list[str]) -> None:
    engine = _FakeEngine()
    engine.load_errors["phonon-2"] = error
    coordinator, _, events = _make(engine)

    coordinator.start("phonon-2", fallback_id="whisper-small")

    assert coordinator.wait_until_ready(_TIMEOUT)
    assert coordinator.state is ModelLoadState.READY
    assert [call[0] for call in engine.load_calls] == ["phonon-2", "whisper-small"]
    assert events.types == [EVENT_MODEL_LOADING, EVENT_MODEL_LOADING, EVENT_MODEL_LOADED]
    assert events.items[0][1] == {"model_id": "phonon-2"}
    assert events.items[1][1] == {"model_id": "whisper-small"}
    payload = events.items[2][1]
    assert payload["model_id"] == "whisper-small"
    assert payload["fallback_from"] == "phonon-2"
    reason = str(error)
    assert any(
        message == f"Speech model fallback: phonon-2 failed ({reason}) \u2192 whisper-small"
        for message in log_messages
    )


@pytest.mark.unit
def test_start_falls_back_when_the_persisted_model_id_is_no_longer_in_the_catalog() -> None:
    engine = _FakeEngine()
    engine.load_errors["whisper-medium"] = SpeechError("Unknown speech model 'whisper-medium'")
    coordinator, _, events = _make(engine)

    coordinator.start("whisper-medium", fallback_id="whisper-small")

    assert coordinator.wait_until_ready(_TIMEOUT)
    assert coordinator.state is ModelLoadState.READY
    assert [call[0] for call in engine.load_calls] == ["whisper-medium", "whisper-small"]
    assert events.items[-1][1]["fallback_from"] == "whisper-medium"


@pytest.mark.unit
def test_start_without_failure_never_uses_the_fallback() -> None:
    coordinator, engine, events = _make()

    coordinator.start("phonon-2", fallback_id="whisper-small")

    assert coordinator.wait_until_ready(_TIMEOUT)
    assert [call[0] for call in engine.load_calls] == ["phonon-2"]
    assert events.items[-1][1]["fallback_from"] is None


@pytest.mark.unit
def test_start_does_not_fall_back_when_the_fallback_is_the_requested_model() -> None:
    engine = _FakeEngine()
    engine.load_errors["whisper-small"] = SpeechError("broken")
    coordinator, _, events = _make(engine)

    coordinator.start("whisper-small", fallback_id="whisper-small")

    assert coordinator.wait_until_ready(_TIMEOUT)
    assert coordinator.state is ModelLoadState.ERROR
    assert [call[0] for call in engine.load_calls] == ["whisper-small"]
    assert events.types == [EVENT_MODEL_LOADING, EVENT_MODEL_ERROR]


@pytest.mark.unit
def test_failing_fallback_ends_in_error_without_a_second_fallback() -> None:
    engine = _FakeEngine()
    engine.load_errors["phonon-2"] = PhononUnavailableError("no worker")
    engine.load_errors["whisper-small"] = SpeechError("also broken")
    coordinator, _, events = _make(engine)

    coordinator.start("phonon-2", fallback_id="whisper-small")

    assert coordinator.wait_until_ready(_TIMEOUT)
    assert coordinator.state is ModelLoadState.ERROR
    assert [call[0] for call in engine.load_calls] == ["phonon-2", "whisper-small"]
    assert events.types == [EVENT_MODEL_LOADING, EVENT_MODEL_LOADING, EVENT_MODEL_ERROR]
    assert events.items[-1][1] == {"model_id": "whisper-small", "error": "also broken"}


@pytest.mark.unit
def test_load_model_failure_does_not_fall_back() -> None:
    engine = _FakeEngine()
    engine.load_errors["phonon-2"] = SpeechError("bad")
    coordinator, _, events = _make(engine)

    assert coordinator.load_model("phonon-2") is False

    assert [call[0] for call in engine.load_calls] == ["phonon-2"]
    assert events.types == [EVENT_MODEL_LOADING, EVENT_MODEL_ERROR]


@pytest.mark.unit
def test_ready_log_line_names_model_engine_device_and_load_time(
    log_messages: list[str],
) -> None:
    coordinator, _, _ = _make()

    assert coordinator.load_model("whisper-small") is True

    assert any(
        re.fullmatch(
            r"Speech model ready: whisper-small \(whisper, cpu/int8, 8 threads\) in \d+ ms",
            message,
        )
        for message in log_messages
    )


@pytest.mark.unit
def test_ready_log_line_without_metadata_still_reports_load_time(
    log_messages: list[str],
) -> None:
    engine = _FakeEngine()
    engine.metadata_error = SpeechError("meta gone")
    coordinator, _, _ = _make(engine)

    assert coordinator.load_model("whisper-small") is True

    assert any(
        re.fullmatch(r"Speech model ready: whisper-small in \d+ ms", message)
        for message in log_messages
    )
