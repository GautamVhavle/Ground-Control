"""Unit tests for RoutingSpeechEngine."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

import numpy as np
import pytest

from groundcontrol.speech import ModelMetadata, RoutingSpeechEngine, SpeechEngine, SpeechError
from groundcontrol.speech._types import TranscriptionResult

if TYPE_CHECKING:
    from collections.abc import Callable

    from numpy.typing import NDArray

AUDIO: NDArray[np.float32] = np.zeros(16_000, dtype=np.float32)


class _FakeEngine:
    """Records every call into a shared journal so cross-engine ordering can be asserted."""

    def __init__(self, name: str, journal: list[str], languages: list[str]) -> None:
        self.name = name
        self.journal = journal
        self._languages = languages
        self.loaded = False
        self.loading = False
        self.load_error: Exception | None = None
        self.configured: dict[str, Any] | None = None

    @property
    def is_loading(self) -> bool:
        return self.loading

    def is_loaded(self) -> bool:
        return self.loaded

    def load(self, model_id: str = "x", device: str = "auto") -> None:
        self.journal.append(f"{self.name}.load({model_id},{device})")
        if self.load_error is not None:
            raise self.load_error
        self.loaded = True

    def unload(self) -> None:
        self.journal.append(f"{self.name}.unload")
        self.loaded = False

    def transcribe(
        self, audio: NDArray[np.float32], sample_rate: int, language: str | None = None
    ) -> TranscriptionResult:
        self.journal.append(f"{self.name}.transcribe({sample_rate},{language})")
        return self._result()

    def transcribe_streaming(
        self,
        audio: NDArray[np.float32],
        sample_rate: int,
        language: str | None = None,
        *,
        on_segment: Callable[[str], None],
    ) -> TranscriptionResult:
        self.journal.append(f"{self.name}.stream")
        on_segment(self.name)
        return self._result()

    def benchmark(self, audio: NDArray[np.float32], sample_rate: int) -> float:
        self.journal.append(f"{self.name}.benchmark")
        return 0.25

    def metadata(self) -> ModelMetadata:
        return ModelMetadata(
            model_size=self.name, device="cpu", compute_type="int8", engine=self.name
        )

    def languages(self) -> list[str]:
        return list(self._languages)

    def configure(self, *, cpu_threads: int, beam_size: int | None, gpu_enabled: bool) -> None:
        self.configured = {
            "cpu_threads": cpu_threads,
            "beam_size": beam_size,
            "gpu_enabled": gpu_enabled,
        }

    def _result(self) -> TranscriptionResult:
        return TranscriptionResult(
            text=self.name,
            language="en",
            duration_seconds=1.0,
            latency_seconds=0.1,
            word_timestamps=[],
        )


class _NoConfigureEngine(_FakeEngine):
    """Engine without live configuration, like the Phonon engine."""

    configure = None  # type: ignore[assignment]


class _NoPolishEngine(_FakeEngine):
    """Engine that exposes polish but has no hosted polish model, like TinyASR."""

    def polish(
        self,
        messages: object,
        *,
        model_dir: object,
        max_tokens: int = 192,
        temperature: float = 0.0,
    ) -> str | None:
        _ = (messages, model_dir, max_tokens, temperature)
        return None


def _registry(model_id: str) -> str:
    if model_id.startswith("whisper-"):
        return "whisper"
    if model_id == "phonon-2":
        return "phonon"
    raise SpeechError(f"Unknown speech model '{model_id}'")


def _make() -> tuple[RoutingSpeechEngine, _FakeEngine, _FakeEngine, list[str]]:
    journal: list[str] = []
    whisper = _FakeEngine("whisper", journal, ["en", "de"])
    phonon = _NoConfigureEngine("phonon", journal, ["en"])
    router = RoutingSpeechEngine(
        {"whisper": cast("SpeechEngine", whisper), "phonon": cast("SpeechEngine", phonon)},
        _registry,
    )
    return router, whisper, phonon, journal


@pytest.mark.unit
def test_router_satisfies_the_speech_engine_protocol() -> None:
    router, _, _, _ = _make()

    assert isinstance(router, SpeechEngine)


@pytest.mark.unit
def test_polish_returns_none_when_active_engine_has_no_polish_model() -> None:
    journal: list[str] = []
    engine = _NoPolishEngine("tinyasr", journal, ["en"])
    router = RoutingSpeechEngine(
        {"tinyasr": cast("SpeechEngine", engine)}, lambda _model_id: "tinyasr"
    )

    router.load("tinyasr-en")

    assert router.polish([{"role": "user", "content": "hello"}], model_dir="/tmp") is None


@pytest.mark.unit
def test_load_delegates_to_the_engine_that_owns_the_model() -> None:
    router, whisper, phonon, journal = _make()

    router.load("phonon-2", "cpu")

    assert journal == ["phonon.load(phonon-2,cpu)"]
    assert phonon.loaded
    assert not whisper.loaded
    assert router.is_loaded()


@pytest.mark.unit
def test_load_unloads_a_different_engine_before_loading() -> None:
    router, whisper, phonon, journal = _make()
    router.load("whisper-small")
    journal.clear()

    router.load("phonon-2")

    assert journal == ["whisper.unload", "phonon.load(phonon-2,auto)"]
    assert phonon.loaded
    assert not whisper.loaded


@pytest.mark.unit
def test_load_on_the_same_engine_does_not_unload_it_first() -> None:
    router, _, _, journal = _make()
    router.load("whisper-small")
    journal.clear()

    router.load("whisper-tiny")

    assert journal == ["whisper.load(whisper-tiny,auto)"]


@pytest.mark.unit
def test_unknown_model_id_raises_before_anything_is_unloaded() -> None:
    router, whisper, _, journal = _make()
    router.load("whisper-small")
    journal.clear()

    with pytest.raises(SpeechError, match="Unknown speech model"):
        router.load("mystery-9")

    assert journal == []
    assert whisper.loaded
    assert router.is_loaded()


@pytest.mark.unit
def test_registry_naming_an_unavailable_engine_raises_without_unloading() -> None:
    journal: list[str] = []
    whisper = _FakeEngine("whisper", journal, ["en"])
    router = RoutingSpeechEngine({"whisper": cast("SpeechEngine", whisper)}, lambda _: "phonon")
    whisper.loaded = True

    with pytest.raises(SpeechError, match="No speech engine"):
        router.load("phonon-2")

    assert journal == []


@pytest.mark.unit
def test_failed_load_on_a_new_engine_leaves_nothing_active() -> None:
    router, _, phonon, _ = _make()
    router.load("whisper-small")
    phonon.load_error = SpeechError("no worker")

    with pytest.raises(SpeechError, match="no worker"):
        router.load("phonon-2")

    assert not router.is_loaded()
    with pytest.raises(SpeechError, match="not loaded"):
        router.transcribe(AUDIO, 16_000)


@pytest.mark.unit
def test_failed_reload_on_the_active_engine_keeps_it_active() -> None:
    router, whisper, _, _ = _make()
    router.load("whisper-small")
    whisper.load_error = SpeechError("out of memory")

    with pytest.raises(SpeechError, match="out of memory"):
        router.load("whisper-tiny")

    assert router.is_loaded()
    assert router.transcribe(AUDIO, 16_000).text == "whisper"


@pytest.mark.unit
def test_calls_are_delegated_to_the_active_engine() -> None:
    router, _, _, journal = _make()
    router.load("phonon-2")
    journal.clear()
    segments: list[str] = []

    assert router.transcribe(AUDIO, 16_000, "en").text == "phonon"
    assert router.transcribe_streaming(AUDIO, 8_000, on_segment=segments.append).text == "phonon"
    assert router.benchmark(AUDIO, 16_000) == 0.25
    assert router.metadata().engine == "phonon"

    assert journal == ["phonon.transcribe(16000,en)", "phonon.stream", "phonon.benchmark"]
    assert segments == ["phonon"]


@pytest.mark.unit
def test_inference_without_a_loaded_engine_raises_speech_error() -> None:
    router, _, _, _ = _make()

    with pytest.raises(SpeechError, match="not loaded"):
        router.transcribe(AUDIO, 16_000)
    with pytest.raises(SpeechError, match="not loaded"):
        router.transcribe_streaming(AUDIO, 16_000, on_segment=lambda _: None)
    with pytest.raises(SpeechError, match="not loaded"):
        router.benchmark(AUDIO, 16_000)
    with pytest.raises(SpeechError, match="not loaded"):
        router.metadata()
    assert not router.is_loaded()


@pytest.mark.unit
def test_active_engine_that_lost_its_model_still_answers_with_its_own_error() -> None:
    router, _, phonon, _ = _make()
    router.load("phonon-2")
    phonon.loaded = False

    assert not router.is_loaded()
    assert router.transcribe(AUDIO, 16_000).text == "phonon"


@pytest.mark.unit
def test_unload_unloads_the_active_engine_and_resets_routing() -> None:
    router, whisper, _, journal = _make()
    router.load("whisper-small")
    journal.clear()

    router.unload()

    assert journal == ["whisper.unload"]
    assert not whisper.loaded
    assert not router.is_loaded()
    with pytest.raises(SpeechError):
        router.metadata()


@pytest.mark.unit
def test_unload_during_a_load_reaches_the_engine_being_loaded() -> None:
    router, _, phonon, journal = _make()
    observed: list[str] = []

    def unloading_load(model_id: str = "x", device: str = "auto") -> None:
        router.unload()
        observed.extend(journal)

    phonon.load = unloading_load  # type: ignore[method-assign]

    router.load("phonon-2")

    assert observed == ["phonon.unload"]


@pytest.mark.unit
def test_unload_without_a_loaded_engine_is_a_noop() -> None:
    router, _, _, journal = _make()

    router.unload()

    assert journal == []


@pytest.mark.unit
def test_is_loading_reflects_any_engine() -> None:
    router, whisper, phonon, _ = _make()
    assert not router.is_loading

    whisper.loading = True
    assert router.is_loading
    whisper.loading = False
    phonon.loading = True
    assert router.is_loading


@pytest.mark.unit
def test_is_loading_is_true_while_switching_engines() -> None:
    router, whisper, phonon, _ = _make()
    router.load("whisper-small")
    observed: list[bool] = []
    original_unload = whisper.unload

    def spying_unload() -> None:
        observed.append(router.is_loading)
        original_unload()

    whisper.unload = spying_unload  # type: ignore[method-assign]

    router.load("phonon-2")

    assert observed == [True]
    assert phonon.loaded
    assert not router.is_loading


@pytest.mark.unit
def test_languages_follow_the_active_engine() -> None:
    router, _, _, _ = _make()
    assert router.languages() == ["en", "de"]  # first engine while nothing is loaded

    router.load("phonon-2")

    assert router.languages() == ["en"]


@pytest.mark.unit
def test_languages_without_engines_is_empty() -> None:
    assert RoutingSpeechEngine({}, _registry).languages() == []


@pytest.mark.unit
def test_configure_reaches_engines_that_support_it() -> None:
    router, whisper, _, _ = _make()

    router.configure(cpu_threads=4, beam_size=2, gpu_enabled=False)

    assert whisper.configured == {"cpu_threads": 4, "beam_size": 2, "gpu_enabled": False}
