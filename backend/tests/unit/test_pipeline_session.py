"""Tests for the single-flight pipeline session."""

from __future__ import annotations

from concurrent.futures import Future
from threading import Event
from unittest.mock import MagicMock, call, patch

import numpy as np
import pytest

from groundcontrol.audio._types import AudioBuffer
from groundcontrol.context import CapturedContext
from groundcontrol.pipeline._session import PipelineSession
from groundcontrol.pipeline._types import PipelineResult


def _buffer() -> AudioBuffer:
    return AudioBuffer(data=np.empty(0, dtype=np.float32), sample_rate=16000, duration_seconds=0)


def _result(**overrides: object) -> PipelineResult:
    fields: dict[str, object] = {
        "text": "hello",
        "raw_text": "hello",
        "language": "en",
        "audio_duration_seconds": 1,
        "speech_ratio": 1,
        "model_id": "whisper-small",
        "engine": "whisper",
    }
    fields.update(overrides)
    return PipelineResult(**fields)  # type: ignore[arg-type]


@pytest.mark.unit
def test_result_is_published_before_persisting() -> None:
    ordered = MagicMock()
    ordered.publish.return_value = None
    pipeline = MagicMock()
    pipeline.run.return_value = _result(model_name="Whisper Small")
    pipeline.run.return_value.latency.transcription_seconds = 0.25
    session = PipelineSession(lambda: pipeline, ordered.publish, ordered.persist, lambda: None)
    try:
        session.submit(_buffer(), language=None, auto_paste=False, context=None).result(2)
        assert ordered.mock_calls[0] == call.publish("pipeline_started", {"context_summary": None})
        assert ordered.mock_calls[1].args[0] == "transcription_result"
        assert ordered.mock_calls[1].args[1] == {
            "text": "hello",
            "raw_text": "hello",
            "corrected_text": None,
            "language": "en",
            "audio_duration_seconds": 1,
            "speech_ratio": 1,
            "model_id": "whisper-small",
            "model_name": "Whisper Small",
            "engine": "whisper",
            "stt_latency_seconds": 0.25,
            "total_latency_seconds": 0.0,
            "copied_to_clipboard": False,
            "pasted": False,
            "paste_deferred": False,
            "context_summary": None,
            "mode_id": None,
        }
        assert ordered.mock_calls[2] == call.persist(pipeline.run.return_value)
    finally:
        session.shutdown()


@pytest.mark.unit
@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, ("whisper-small", "whisper-small", "whisper")),
        ({"model_id": "", "engine": ""}, (None, None, None)),
    ],
)
def test_payload_model_fields_fall_back_to_id_or_null(
    overrides: dict[str, object], expected: tuple[str | None, str | None, str | None]
) -> None:
    publish = MagicMock(return_value=None)
    pipeline = MagicMock()
    pipeline.run.return_value = _result(**overrides)
    session = PipelineSession(lambda: pipeline, publish, MagicMock(), lambda: None)
    try:
        session.submit(_buffer(), language=None, auto_paste=False, context=None).result(2)
        payload = publish.call_args_list[1].args[1]
        assert (payload["model_id"], payload["model_name"], payload["engine"]) == expected
    finally:
        session.shutdown()


@pytest.mark.unit
def test_persist_waits_for_result_delivery() -> None:
    delivery: Future[None] = Future()
    published = Event()
    persist = MagicMock()
    pipeline = MagicMock()
    pipeline.run.return_value = _result()

    def publish(event: str, _payload: dict[str, object]) -> Future[None] | None:
        if event == "transcription_result":
            published.set()
            return delivery
        return None

    session = PipelineSession(lambda: pipeline, publish, persist, lambda: None)
    try:
        run = session.submit(_buffer(), language=None, auto_paste=False, context=None)
        assert published.wait(2)
        persist.assert_not_called()
        delivery.set_result(None)
        run.result(2)
        persist.assert_called_once_with(pipeline.run.return_value)
    finally:
        session.shutdown()


@pytest.mark.unit
@pytest.mark.parametrize("failure", ["timeout", "error", "publish_error"])
def test_delivery_failure_still_persists(failure: str) -> None:
    delivery: Future[None] = Future()
    if failure == "error":
        delivery.set_exception(OSError("send failed"))
    persist = MagicMock()
    pipeline = MagicMock()
    pipeline.run.return_value = _result()

    def publish(event: str, _payload: dict[str, object]) -> Future[None] | None:
        if event == "transcription_result":
            if failure == "publish_error":
                raise OSError("schedule failed")
            return delivery
        return None

    session = PipelineSession(
        lambda: pipeline, publish, persist, lambda: None, result_delivery_timeout_s=0.01
    )
    try:
        session.submit(_buffer(), language=None, auto_paste=False, context=None).result(2)
        persist.assert_called_once_with(pipeline.run.return_value)
    finally:
        session.shutdown()


@pytest.mark.unit
def test_rapid_submits_run_sequentially() -> None:
    entered = Event()
    release = Event()
    pipeline = MagicMock()
    first_audio = _buffer()
    second_audio = _buffer()

    def run(audio: AudioBuffer, **_kwargs: object) -> None:
        if audio is first_audio:
            entered.set()
            assert release.wait(2)

    pipeline.run.side_effect = run
    session = PipelineSession(lambda: pipeline, MagicMock(), MagicMock(), lambda: None)
    try:
        first = session.submit(first_audio, language=None, auto_paste=False, context=None)
        assert entered.wait(2)
        second = session.submit(second_audio, language=None, auto_paste=False, context=None)
        assert pipeline.run.call_count == 1
        release.set()
        first.result(2)
        second.result(2)
        assert [item.args[0] for item in pipeline.run.call_args_list] == [first_audio, second_audio]
    finally:
        release.set()
        session.shutdown()


@pytest.mark.unit
@pytest.mark.parametrize("failure", [None, RuntimeError("boom")])
def test_no_speech_or_failure_publishes_terminal_message(failure: RuntimeError | None) -> None:
    publish = MagicMock()
    pipeline = MagicMock()
    pipeline.run.side_effect = failure
    pipeline.run.return_value = None
    session = PipelineSession(lambda: pipeline, publish, MagicMock(), lambda: None)
    try:
        session.submit(_buffer(), language=None, auto_paste=False, context=None).result(2)
        event_type, payload = publish.call_args.args
        assert event_type == ("error" if failure else "pipeline_skipped")
        assert payload == ({"error": "boom"} if failure else {"reason": "no_speech"})
    finally:
        session.shutdown()


@pytest.mark.unit
def test_persistence_failure_does_not_replace_published_result() -> None:
    publish = MagicMock()
    persist = MagicMock(side_effect=OSError("disk full"))
    pipeline = MagicMock()
    pipeline.run.return_value = _result()
    session = PipelineSession(lambda: pipeline, publish, persist, lambda: None)
    try:
        session.submit(_buffer(), language=None, auto_paste=False, context=None).result(2)
        assert [item.args[0] for item in publish.call_args_list] == [
            "pipeline_started",
            "transcription_result",
        ]
        persist.assert_called_once_with(pipeline.run.return_value)
    finally:
        session.shutdown()


@pytest.mark.unit
@pytest.mark.parametrize("reason", ["model_loading", "model_error"])
def test_unready_model_skips_pipeline(reason: str) -> None:
    publish = MagicMock()
    pipeline = MagicMock()
    session = PipelineSession(lambda: pipeline, publish, MagicMock(), lambda: reason)
    try:
        session.submit(_buffer(), language=None, auto_paste=False, context=None).result(2)
        pipeline.run.assert_not_called()
        assert publish.call_args.args == ("pipeline_skipped", {"reason": reason})
    finally:
        session.shutdown()


@pytest.mark.unit
def test_pipeline_started_carries_context_summary_and_run_gets_context() -> None:
    publish = MagicMock(return_value=None)
    pipeline = MagicMock()
    pipeline.run.return_value = None
    context = CapturedContext(text="copied")
    session = PipelineSession(lambda: pipeline, publish, MagicMock(), lambda: None)
    try:
        session.submit(_buffer(), language="de", auto_paste=True, context=context).result(2)
        assert publish.call_args_list[0].args == (
            "pipeline_started",
            {"context_summary": "copied text"},
        )
        assert pipeline.run.call_args.kwargs["context"] is context
        assert pipeline.run.call_args.kwargs["language"] == "de"
    finally:
        session.shutdown()


@pytest.mark.unit
def test_pipeline_stages_are_published_in_order() -> None:
    publish = MagicMock(return_value=None)
    pipeline = MagicMock()

    def run(_audio: AudioBuffer, **kwargs: object) -> None:
        callback = kwargs["stage_callback"]
        assert callable(callback)
        callback("transcribing")
        callback("polishing")
        callback("delivering")
        return

    pipeline.run.side_effect = run
    session = PipelineSession(lambda: pipeline, publish, MagicMock(), lambda: None)
    try:
        session.submit(_buffer(), language=None, auto_paste=False, context=None).result(2)
        assert publish.call_args_list == [
            call("pipeline_started", {"context_summary": None}),
            call("pipeline_stage", {"stage": "transcribing"}),
            call("pipeline_stage", {"stage": "polishing"}),
            call("pipeline_stage", {"stage": "delivering"}),
            call("pipeline_skipped", {"reason": "no_speech"}),
        ]
    finally:
        session.shutdown()


@pytest.mark.unit
def test_result_payload_propagates_context_summary() -> None:
    publish = MagicMock(return_value=None)
    persist = MagicMock()
    pipeline = MagicMock()
    pipeline.run.return_value = _result(context_summary="screenshot")
    session = PipelineSession(lambda: pipeline, publish, persist, lambda: None)
    try:
        session.submit(_buffer(), language=None, auto_paste=False, context=None).result(2)
        payload = publish.call_args_list[1].args[1]
        assert payload["context_summary"] == "screenshot"
        assert payload["mode_id"] is None
        persist.assert_called_once_with(pipeline.run.return_value)
    finally:
        session.shutdown()


@pytest.mark.unit
def test_agent_turn_is_published_and_dispatched_without_persisting() -> None:
    ordered = MagicMock()
    ordered.publish.return_value = None
    pipeline = MagicMock()
    pipeline.run.return_value = _result(handled_by="voice_agent", context_summary="copied text")
    context = CapturedContext(text="copied")
    session = PipelineSession(
        lambda: pipeline,
        ordered.publish,
        ordered.persist,
        lambda: None,
        agent_dispatch=ordered.dispatch,
    )
    try:
        session.submit(_buffer(), language=None, auto_paste=False, context=context).result(2)
        assert [c[0] for c in ordered.mock_calls] == ["publish", "publish", "dispatch"]
        event, payload = ordered.mock_calls[1].args
        assert event == "transcription_result"
        assert payload["mode_id"] == "voice_agent"
        assert payload["context_summary"] == "copied text"
        assert ordered.mock_calls[2] == call.dispatch(pipeline.run.return_value, context)
        ordered.persist.assert_not_called()
    finally:
        session.shutdown()


@pytest.mark.unit
def test_agent_turn_without_dispatch_is_skipped() -> None:
    publish = MagicMock(return_value=None)
    persist = MagicMock()
    pipeline = MagicMock()
    pipeline.run.return_value = _result(handled_by="voice_agent")
    session = PipelineSession(lambda: pipeline, publish, persist, lambda: None)
    try:
        session.submit(_buffer(), language=None, auto_paste=False, context=None).result(2)
        assert [c.args[0] for c in publish.call_args_list] == [
            "pipeline_started",
            "pipeline_skipped",
        ]
        assert publish.call_args.args[1] == {"reason": "agent_unavailable"}
        persist.assert_not_called()
    finally:
        session.shutdown()


@pytest.mark.unit
@pytest.mark.parametrize("auto_paste", [True, False])
def test_streaming_callback_publishes_progress_and_pastes(auto_paste: bool) -> None:
    publish = MagicMock(return_value=None)
    session = PipelineSession(MagicMock(), publish, MagicMock(), lambda: None)
    try:
        with (
            patch("groundcontrol.system.clipboard.copy_text") as copy_text,
            patch("groundcontrol.system.clipboard.paste_text") as paste_text,
        ):
            on_segment = session.streaming_callback(auto_paste=auto_paste, paste_delay_ms=200)
            on_segment("")
            on_segment("one")
            on_segment("two")
        assert [c.args for c in publish.call_args_list] == [
            ("transcription_progress", {"segment": "one", "accumulated": "one"}),
            ("transcription_progress", {"segment": "two", "accumulated": "one two"}),
        ]
        assert copy_text.call_count == (2 if auto_paste else 0)
        if auto_paste:
            assert [c.args for c in copy_text.call_args_list] == [("one ",), ("two ",)]
        assert paste_text.call_args_list == ([call(delay_seconds=0.2)] * 2 if auto_paste else [])
    finally:
        session.shutdown()


@pytest.mark.unit
def test_streaming_paste_failure_is_not_fatal() -> None:
    publish = MagicMock(return_value=None)
    session = PipelineSession(MagicMock(), publish, MagicMock(), lambda: None)
    try:
        with patch("groundcontrol.system.clipboard.copy_text", side_effect=OSError("locked")):
            session.streaming_callback(auto_paste=True, paste_delay_ms=0)("one")
        assert publish.call_count == 1
    finally:
        session.shutdown()
