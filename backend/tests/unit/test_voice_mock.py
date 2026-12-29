"""Unit tests for :class:`groundcontrol.voice._mock.MockVoiceEngine`."""

from __future__ import annotations

import pytest

from groundcontrol.voice import VoiceEngine
from groundcontrol.voice._mock import MockVoiceEngine, SpokenChunk
from groundcontrol.voice._types import VoiceEngineError, VoiceEvent

pytestmark = pytest.mark.unit


def _collect(engine: MockVoiceEngine) -> list[VoiceEvent]:
    events: list[VoiceEvent] = []
    engine.subscribe(events.append)
    return events


def test_satisfies_protocol() -> None:
    """The mock is a structural VoiceEngine."""
    assert isinstance(MockVoiceEngine(), VoiceEngine)


def test_defaults() -> None:
    """A fresh mock is ready with nothing recorded."""
    engine = MockVoiceEngine()
    assert engine.state == "ready"
    assert engine.last_error is None
    assert engine.wait_until_ready(0.0) is True
    assert engine.spoken == []


def test_speak_records_and_auto_finishes() -> None:
    """The first chunk starts the utterance; the final chunk finishes it."""
    engine = MockVoiceEngine()
    events = _collect(engine)
    engine.speak("u1", 0, "Hello.", voice="af_heart", speed=1.0, final=False)
    engine.speak("u1", 1, "World.", voice="af_heart", speed=1.0, final=True)
    assert engine.spoken == [
        SpokenChunk("u1", 0, "Hello.", "af_heart", 1.0, False),
        SpokenChunk("u1", 1, "World.", "af_heart", 1.0, True),
    ]
    assert [e.kind for e in events] == ["utterance_started", "utterance_finished"]
    assert events[1].played_ms == 100
    assert events[1].interrupted is False


def test_speak_without_auto_finish() -> None:
    """With auto_finish off the utterance only starts."""
    engine = MockVoiceEngine(auto_finish=False)
    events = _collect(engine)
    engine.speak("u1", 0, "Hi.", voice="af_heart", speed=1.0, final=True)
    assert [e.kind for e in events] == ["utterance_started"]


def test_speak_when_not_ready_raises() -> None:
    """Only a ready engine accepts speech."""
    engine = MockVoiceEngine("stopped")
    with pytest.raises(VoiceEngineError):
        engine.speak("u1", 0, "Hi.", voice="af_heart", speed=1.0, final=True)
    with pytest.raises(VoiceEngineError):
        engine.replay("u1")
    assert engine.wait_until_ready(0.0) is False


def test_ensure_started_from_stopped_becomes_ready() -> None:
    """ensure_started counts calls and readies a stopped engine."""
    engine = MockVoiceEngine("stopped")
    events = _collect(engine)
    engine.ensure_started()
    engine.ensure_started()
    assert engine.start_calls == 2
    assert engine.state == "ready"
    assert events == [VoiceEvent(kind="state", state="ready")]


def test_ensure_started_keeps_other_states() -> None:
    """An unavailable engine stays unavailable."""
    engine = MockVoiceEngine("unavailable")
    engine.ensure_started()
    assert engine.state == "unavailable"


def test_stop_replay_and_output_are_recorded() -> None:
    """stop interrupts a given utterance; stop-all emits nothing."""
    engine = MockVoiceEngine()
    events = _collect(engine)
    engine.stop("u1")
    engine.stop()
    engine.replay("u2")
    engine.set_output("Speakers", 0.5)
    assert engine.stopped == ["u1", None]
    assert engine.replayed == ["u2"]
    assert engine.outputs == [("Speakers", 0.5)]
    assert events == [VoiceEvent(kind="utterance_finished", utterance_id="u1", interrupted=True)]


def test_unsubscribe_and_shutdown() -> None:
    """Unsubscribed listeners receive nothing; shutdown stops the engine."""
    engine = MockVoiceEngine()
    events: list[VoiceEvent] = []
    unsubscribe = engine.subscribe(events.append)
    unsubscribe()
    unsubscribe()
    engine.set_state("error")
    engine.shutdown()
    assert events == []
    assert engine.shutdown_calls == 1
    assert engine.state == "stopped"
