"""Catalog of the Kokoro-82M voices offered by the Voice Agent.

The first letter of a Kokoro voice id selects the language and the second the gender
(``af_heart`` is an American English female voice). Grades come from the upstream
``VOICES.md``. Japanese and Chinese voices are excluded because they need the misaki
G2P, which the voice worker does not ship.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

from groundcontrol.exceptions import GroundControlError

VoiceGender = Literal["female", "male"]

DEFAULT_VOICE_ID: Final = "af_heart"


class UnknownVoiceError(GroundControlError):
    """Raised when a voice id is not part of the catalog."""


@dataclass(frozen=True)
class VoiceLanguage:
    """A language supported by Kokoro through the espeak-ng phonemizer.

    Attributes:
        prefix: First letter of the voice ids in this language.
        code: espeak-ng language code passed to the synthesiser.
        label: Human-readable language name.
        beta: ``True`` when upstream support is thin and the UI labels it as beta.
    """

    prefix: str
    code: str
    label: str
    beta: bool


@dataclass(frozen=True)
class VoiceInfo:
    """One selectable voice.

    Attributes:
        id: Kokoro voice id, as stored in the voices pack.
        display_name: Name shown in the UI.
        language_code: espeak-ng language code used for synthesis.
        language_label: Human-readable language name.
        gender: Voice gender.
        grade: Upstream overall quality grade, or ``None`` when upstream gives none.
        beta: ``True`` for languages with thin upstream support.
    """

    id: str
    display_name: str
    language_code: str
    language_label: str
    gender: VoiceGender
    grade: str | None
    beta: bool


_LANGUAGES: Final[dict[str, VoiceLanguage]] = {
    "a": VoiceLanguage("a", "en-us", "English (US)", beta=False),
    "b": VoiceLanguage("b", "en-gb", "English (UK)", beta=False),
    "e": VoiceLanguage("e", "es", "Spanish", beta=True),
    "f": VoiceLanguage("f", "fr-fr", "French", beta=True),
    "h": VoiceLanguage("h", "hi", "Hindi", beta=True),
    "i": VoiceLanguage("i", "it", "Italian", beta=True),
    "p": VoiceLanguage("p", "pt-br", "Portuguese (Brazil)", beta=True),
}

# (voice id, overall grade) in display order: best voices of each language first.
_VOICE_GRADES: Final[tuple[tuple[str, str | None], ...]] = (
    ("af_heart", "A"),
    ("af_bella", "A-"),
    ("af_nicole", "B-"),
    ("af_aoede", "C+"),
    ("af_kore", "C+"),
    ("af_sarah", "C+"),
    ("af_alloy", "C"),
    ("af_nova", "C"),
    ("af_sky", "C-"),
    ("af_jessica", "D"),
    ("af_river", "D"),
    ("am_fenrir", "C+"),
    ("am_michael", "C+"),
    ("am_puck", "C+"),
    ("am_echo", "D"),
    ("am_eric", "D"),
    ("am_liam", "D"),
    ("am_onyx", "D"),
    ("am_santa", "D-"),
    ("am_adam", "F+"),
    ("bf_emma", "B-"),
    ("bf_isabella", "C"),
    ("bf_alice", "D"),
    ("bf_lily", "D"),
    ("bm_fable", "C"),
    ("bm_george", "C"),
    ("bm_lewis", "D+"),
    ("bm_daniel", "D"),
    ("ef_dora", None),
    ("em_alex", None),
    ("em_santa", None),
    ("ff_siwis", "B-"),
    ("hf_alpha", "C"),
    ("hf_beta", "C"),
    ("hm_omega", "C"),
    ("hm_psi", "C"),
    ("if_sara", "C"),
    ("im_nicola", "C"),
    ("pf_dora", None),
    ("pm_alex", None),
    ("pm_santa", None),
)


def _build_voice(voice_id: str, grade: str | None) -> VoiceInfo:
    language = _LANGUAGES[voice_id[0]]
    gender: VoiceGender = "female" if voice_id[1] == "f" else "male"
    return VoiceInfo(
        id=voice_id,
        display_name=voice_id.split("_", 1)[1].capitalize(),
        language_code=language.code,
        language_label=language.label,
        gender=gender,
        grade=grade,
        beta=language.beta,
    )


VOICES: Final[tuple[VoiceInfo, ...]] = tuple(_build_voice(v, g) for v, g in _VOICE_GRADES)
_VOICES_BY_ID: Final[dict[str, VoiceInfo]] = {voice.id: voice for voice in VOICES}


def list_voices() -> tuple[VoiceInfo, ...]:
    """Return every catalog voice in display order."""
    return VOICES


def is_known_voice(voice_id: str) -> bool:
    """Return ``True`` when *voice_id* is part of the catalog."""
    return voice_id in _VOICES_BY_ID


def get_voice(voice_id: str) -> VoiceInfo:
    """Return the catalog entry for *voice_id*.

    Raises:
        UnknownVoiceError: If the voice is not in the catalog.
    """
    try:
        return _VOICES_BY_ID[voice_id]
    except KeyError:
        raise UnknownVoiceError(f"Unknown voice {voice_id!r}") from None


def lang_for_voice(voice_id: str) -> str:
    """Return the espeak-ng language code used to synthesise *voice_id*.

    Raises:
        UnknownVoiceError: If the voice is not in the catalog.
    """
    return get_voice(voice_id).language_code
