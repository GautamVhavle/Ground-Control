"""Unit tests for the voice worker wire protocol parser."""

from __future__ import annotations

import pytest

from groundcontrol_voice_worker.protocol import (
    ERR_BAD_REQUEST,
    ERR_UNKNOWN_OP,
    EVENT_ERROR,
    MAX_TEXT_CHARS,
    HelloRequest,
    LoadRequest,
    ReplayRequest,
    RequestError,
    SetOutputRequest,
    ShutdownRequest,
    SpeakRequest,
    StopRequest,
    error_event,
    parse_request,
)

pytestmark = pytest.mark.unit


def _speak(**overrides: object) -> dict[str, object]:
    header: dict[str, object] = {
        "op": "speak",
        "utterance_id": "u1",
        "seq": 0,
        "text": "Hello there.",
        "voice": "af_heart",
        "speed": 1.0,
        "lang": "en-us",
        "final": False,
    }
    header.update(overrides)
    return header


def _load(**overrides: object) -> dict[str, object]:
    header: dict[str, object] = {
        "op": "load",
        "model_path": "C:/m.onnx",
        "voices_path": "C:/v.bin",
        "threads": 0,
    }
    header.update(overrides)
    return header


def test_simple_ops() -> None:
    assert parse_request({"op": "hello"}) == HelloRequest()
    assert parse_request({"op": "shutdown"}) == ShutdownRequest()
    assert parse_request({"op": "replay", "utterance_id": "u"}) == ReplayRequest("u")


def test_load_defaults_to_basic_graph_opt() -> None:
    assert parse_request(_load()) == LoadRequest("C:/m.onnx", "C:/v.bin", 0, "basic")


def test_load_accepts_all_graph_opt() -> None:
    request = parse_request(_load(graph_opt="all", threads=4))
    assert request == LoadRequest("C:/m.onnx", "C:/v.bin", 4, "all")


@pytest.mark.parametrize(
    "overrides",
    [
        {"graph_opt": "extended"},
        {"model_path": ""},
        {"voices_path": 3},
        {"threads": -1},
        {"threads": True},
        {"threads": 1.5},
    ],
)
def test_load_rejects_invalid_fields(overrides: dict[str, object]) -> None:
    with pytest.raises(RequestError) as info:
        parse_request(_load(**overrides))
    assert info.value.code == ERR_BAD_REQUEST
    assert info.value.message == str(info.value)


def test_speak_parses_all_fields() -> None:
    request = parse_request(_speak(seq=3, speed=2, final=True))
    assert request == SpeakRequest("u1", 3, "Hello there.", "af_heart", 2.0, "en-us", True)
    assert isinstance(request, SpeakRequest)
    assert isinstance(request.speed, float)


def test_speak_allows_empty_text_only_for_final_chunk() -> None:
    request = parse_request(_speak(text="  ", final=True))
    assert isinstance(request, SpeakRequest)
    assert request.text == "  "
    with pytest.raises(RequestError, match="final chunk"):
        parse_request(_speak(text="", final=False))


@pytest.mark.parametrize(
    "overrides",
    [
        {"final": 1},
        {"text": None},
        {"text": "x" * (MAX_TEXT_CHARS + 1)},
        {"utterance_id": ""},
        {"seq": -1},
        {"voice": None},
        {"speed": 0.4},
        {"speed": 2.5},
        {"speed": "1"},
        {"speed": True},
        {"lang": ""},
    ],
)
def test_speak_rejects_invalid_fields(overrides: dict[str, object]) -> None:
    with pytest.raises(RequestError) as info:
        parse_request(_speak(**overrides))
    assert info.value.code == ERR_BAD_REQUEST


def test_speak_accepts_max_length_text() -> None:
    assert isinstance(parse_request(_speak(text="x" * MAX_TEXT_CHARS)), SpeakRequest)


def test_stop_with_and_without_id() -> None:
    assert parse_request({"op": "stop"}) == StopRequest(None)
    assert parse_request({"op": "stop", "utterance_id": None}) == StopRequest(None)
    assert parse_request({"op": "stop", "utterance_id": "u"}) == StopRequest("u")
    with pytest.raises(RequestError, match="or null"):
        parse_request({"op": "stop", "utterance_id": ""})
    with pytest.raises(RequestError):
        parse_request({"op": "stop", "utterance_id": 7})


def test_set_output() -> None:
    assert parse_request({"op": "set_output", "volume": 0}) == SetOutputRequest(None, 0.0)
    assert parse_request({"op": "set_output", "device": "3", "volume": 1}) == SetOutputRequest(
        "3", 1.0
    )
    with pytest.raises(RequestError, match="between"):
        parse_request({"op": "set_output", "volume": 1.5})
    with pytest.raises(RequestError):
        parse_request({"op": "set_output"})


def test_replay_requires_id() -> None:
    with pytest.raises(RequestError) as info:
        parse_request({"op": "replay"})
    assert info.value.code == ERR_BAD_REQUEST


@pytest.mark.parametrize("header", [{}, {"op": "dance"}, {"op": None}, {"op": 1}])
def test_unknown_op(header: dict[str, object]) -> None:
    with pytest.raises(RequestError) as info:
        parse_request(header)
    assert info.value.code == ERR_UNKNOWN_OP


def test_error_event_with_and_without_utterance() -> None:
    assert error_event("c", "m") == {"event": EVENT_ERROR, "code": "c", "message": "m"}
    assert error_event("c", "m", "u") == {
        "event": EVENT_ERROR,
        "code": "c",
        "message": "m",
        "utterance_id": "u",
    }
