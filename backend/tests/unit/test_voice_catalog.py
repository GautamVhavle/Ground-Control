"""Unit tests for the Kokoro voice catalog."""

from __future__ import annotations

import pytest

from groundcontrol.exceptions import GroundControlError
from groundcontrol.voice._catalog import (
    DEFAULT_VOICE_ID,
    VOICES,
    UnknownVoiceError,
    VoiceInfo,
    get_voice,
    is_known_voice,
    lang_for_voice,
    list_voices,
)

pytestmark = pytest.mark.unit

_EXPECTED_LANGS = {
    "a": "en-us",
    "b": "en-gb",
    "e": "es",
    "f": "fr-fr",
    "h": "hi",
    "i": "it",
    "p": "pt-br",
}


def test_voice_ids_are_unique() -> None:
    ids = [voice.id for voice in VOICES]
    assert len(ids) == len(set(ids))
    assert list_voices() == VOICES


def test_default_voice_exists_and_is_first() -> None:
    assert is_known_voice(DEFAULT_VOICE_ID)
    assert VOICES[0].id == DEFAULT_VOICE_ID
    default = get_voice(DEFAULT_VOICE_ID)
    assert default.grade == "A"
    assert default.display_name == "Heart"


def test_japanese_and_chinese_voices_are_excluded() -> None:
    assert not any(voice.id[0] in {"j", "z"} for voice in VOICES)
    assert not is_known_voice("jf_alpha")
    assert not is_known_voice("zf_xiaobei")


@pytest.mark.parametrize("voice", VOICES, ids=lambda v: v.id)
def test_language_and_gender_follow_voice_id(voice: VoiceInfo) -> None:
    assert lang_for_voice(voice.id) == _EXPECTED_LANGS[voice.id[0]]
    assert voice.language_code == _EXPECTED_LANGS[voice.id[0]]
    assert voice.gender == ("female" if voice.id[1] == "f" else "male")
    assert voice.id[1] in {"f", "m"}
    assert voice.beta is (voice.id[0] not in {"a", "b"})
    assert voice.display_name == voice.id.split("_", 1)[1].capitalize()


@pytest.mark.parametrize(
    ("voice_id", "language_label", "gender", "beta", "grade"),
    [
        ("bm_george", "English (UK)", "male", False, "C"),
        ("ff_siwis", "French", "female", True, "B-"),
        ("em_alex", "Spanish", "male", True, None),
        ("pf_dora", "Portuguese (Brazil)", "female", True, None),
    ],
)
def test_selected_voice_metadata(
    voice_id: str, language_label: str, gender: str, beta: bool, grade: str | None
) -> None:
    voice = get_voice(voice_id)
    assert voice.language_label == language_label
    assert voice.gender == gender
    assert voice.beta is beta
    assert voice.grade == grade


def test_unknown_voice_raises() -> None:
    assert not is_known_voice("xx_nobody")
    with pytest.raises(UnknownVoiceError, match="xx_nobody"):
        get_voice("xx_nobody")
    with pytest.raises(UnknownVoiceError):
        lang_for_voice("")
    assert issubclass(UnknownVoiceError, GroundControlError)
