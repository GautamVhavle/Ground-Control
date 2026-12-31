"""Default recording controller shared by the global hotkeys and the REST API."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING, Final, Protocol

from loguru import logger

from groundcontrol.api.models import WebSocketMessage, WebSocketMessageType
from groundcontrol.config.settings import CONTEXT_MODE_IDS, VOICE_AGENT_MODE_ID
from groundcontrol.recording._types import RecordingError, RecordingSource

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from groundcontrol.audio._types import AudioBuffer
    from groundcontrol.config.settings import Settings
    from groundcontrol.context import ContextSnapshotStore
    from groundcontrol.pipeline import PipelineSession

WHISPER_MODE_GAIN_FACTOR: Final = 3.0
MAX_GAIN: Final = 10.0
_START_BEEP: Final = (800, 80)
_STOP_BEEP: Final = (600, 80)


class CaptureLike(Protocol):
    """The audio capture operations the controller needs."""

    def is_recording(self) -> bool:
        """``True`` while the input stream is open."""
        ...

    def start(self, device_id: str | None, sample_rate: int, gain: float) -> None:
        """Open the input stream."""
        ...

    def stop(self) -> None:
        """Close the input stream."""
        ...

    def drain(self) -> AudioBuffer:
        """Return and clear the captured audio."""
        ...


class VadMonitorLike(Protocol):
    """Live VAD meter shown while recording."""

    def set_threshold(self, threshold: float) -> None:
        """Set the speech probability threshold."""
        ...

    def start(self) -> None:
        """Start metering."""
        ...

    def stop(self) -> None:
        """Stop metering."""
        ...


class DefaultRecordingController:
    """Start, stop and cancel recordings, then hand the audio to the pipeline session.

    Hooks run before every start (e.g. the Voice Agent stops speaking so the microphone does
    not record it) and on every cancel. A failing hook is logged and never blocks recording.
    """

    def __init__(
        self,
        *,
        capture: CaptureLike,
        vad_monitor: VadMonitorLike | None,
        snapshot_store: ContextSnapshotStore,
        session_provider: Callable[[], PipelineSession | None],
        publish: Callable[[WebSocketMessage], None],
        settings: Callable[[], Settings],
        sample_rate: Callable[[str | None, int], int],
        vad_threshold: Callable[[Settings], float],
        beep: Callable[[int, int], None],
        before_start_hooks: Sequence[Callable[[], None]] = (),
        cancel_hooks: Sequence[Callable[[], None]] = (),
    ) -> None:
        """Wire the controller; nothing is started."""
        self._capture = capture
        self._vad_monitor = vad_monitor
        self._snapshot_store = snapshot_store
        self._session_provider = session_provider
        self._publish = publish
        self._settings = settings
        self._sample_rate = sample_rate
        self._vad_threshold = vad_threshold
        self._beep = beep
        self._before_start_hooks = list(before_start_hooks)
        self._cancel_hooks = list(cancel_hooks)
        # Native hotkeys and API controls can arrive together (for example a release racing a
        # settings change). Serialize lifecycle transitions so a second stop cannot unregister
        # VAD twice or deadlock halfway through closing the same stream.
        self._lifecycle_lock = threading.RLock()
        self._recording_started_at: float | None = None

    def add_before_start_hook(self, hook: Callable[[], None]) -> None:
        """Run *hook* before every recording starts."""
        self._before_start_hooks.append(hook)

    def add_cancel_hook(self, hook: Callable[[], None]) -> None:
        """Run *hook* whenever the cancel action fires."""
        self._cancel_hooks.append(hook)

    def is_recording(self) -> bool:
        """``True`` while audio is being captured."""
        return self._capture.is_recording()

    def start(self, source: RecordingSource) -> bool:
        """Start capturing audio; return ``True`` when recording.

        Lifecycle operations are serialized because hotkey and API events may overlap.

        Raises:
            RecordingError: If the audio stream cannot be opened.
        """
        with self._lifecycle_lock:
            return self._start_locked(source)

    def _start_locked(self, source: RecordingSource) -> bool:
        """Start capture while holding the lifecycle lock.

        From the API an active recording is left untouched. From the hotkey a stale stream (for
        example one restarted after a device change) is discarded so the new recording starts
        with an empty buffer.

        Raises:
            RecordingError: If the audio stream cannot be opened.
        """
        if self._capture.is_recording():
            if source == "api":
                return True
            self._discard_stream()

        self._run_hooks(self._before_start_hooks, "before-start")
        cfg = self._settings()
        if cfg.llm.active_mode_id in CONTEXT_MODE_IDS:
            self._snapshot_store.capture()
        else:
            self._snapshot_store.clear()

        gain = cfg.audio.gain
        if cfg.audio.whisper_mode:
            gain = min(cfg.audio.gain * WHISPER_MODE_GAIN_FACTOR, MAX_GAIN)
            logger.info("Whisper mode active - gain boosted", effective_gain=gain)
        try:
            # Open the stream before the beep so no speech is lost to the beep's duration.
            self._capture.start(
                device_id=cfg.audio.device_id,
                sample_rate=self._sample_rate(cfg.audio.device_id, cfg.audio.sample_rate),
                gain=gain,
            )
        except Exception as exc:
            self._snapshot_store.clear()
            logger.exception("Failed to start recording", source=source)
            raise RecordingError(str(exc)) from exc

        logger.info("Recording started", source=source)
        self._recording_started_at = time.monotonic()
        if source == "hotkey":
            self._beep(*_START_BEEP)
        self._publish_status("recording_started")
        if self._vad_monitor is not None:
            self._vad_monitor.set_threshold(self._vad_threshold(cfg))
            self._vad_monitor.start()
        return True

    def stop(self, source: RecordingSource) -> bool:
        """Stop capturing and submit the audio to the pipeline; return ``False`` if idle.

        Serialized with start/cancel so repeated release events are idempotent.

        Raises:
            RecordingError: If the audio stream cannot be stopped.
        """
        with self._lifecycle_lock:
            return self._stop_locked(source)

    def _stop_locked(self, source: RecordingSource) -> bool:
        """Stop capture while holding the lifecycle lock.

        Raises:
            RecordingError: If the audio stream cannot be stopped.
        """
        if source == "hotkey":
            self._beep(*_STOP_BEEP)
        if not self._capture.is_recording():
            return False
        if self._vad_monitor is not None:
            self._vad_monitor.stop()
        try:
            self._capture.stop()
            audio = self._capture.drain()
        except Exception as exc:
            self._snapshot_store.clear()
            logger.exception("Failed to stop recording", source=source)
            raise RecordingError(str(exc)) from exc
        started_at = self._recording_started_at
        self._recording_started_at = None
        wall_seconds = max(0.0, time.monotonic() - started_at) if started_at is not None else 0.0
        logger.info(
            "Recording stopped",
            source=source,
            wall_seconds=round(wall_seconds, 3),
            captured_seconds=round(float(getattr(audio, "duration_seconds", 0.0)), 3),
            stream_recoveries=int(getattr(self._capture, "recovery_count", 0)),
        )
        self._publish_status("recording_stopped")
        self._submit(audio)
        return True

    def cancel(self, source: RecordingSource) -> bool:
        """Discard an in-progress recording and run the cancel hooks; ``True`` if one was active."""
        with self._lifecycle_lock:
            return self._cancel_locked(source)

    def _cancel_locked(self, source: RecordingSource) -> bool:
        """Discard capture while holding the lifecycle lock."""
        self._run_hooks(self._cancel_hooks, "cancel")
        if not self._capture.is_recording():
            return False
        self._discard_stream()
        self._snapshot_store.clear()
        logger.info("Recording cancelled", source=source)
        self._publish_status("recording_cancelled")
        return True

    # ------------------------------------------------------------------

    def _submit(self, audio: AudioBuffer) -> None:
        session = self._session_provider()
        if session is None:
            self._snapshot_store.clear()
            logger.warning("Pipeline not initialised - discarding recorded audio")
            self._publish(
                WebSocketMessage(
                    type=WebSocketMessageType.PIPELINE_SKIPPED,
                    payload={"reason": "pipeline_not_initialised"},
                )
            )
            return
        cfg = self._settings()
        mode_id = cfg.llm.active_mode_id
        context = self._snapshot_store.take() if mode_id in CONTEXT_MODE_IDS else None
        is_agent = mode_id == VOICE_AGENT_MODE_ID
        # The Voice Agent answers out loud: nothing is ever pasted in that mode.
        auto_paste = cfg.clipboard.auto_paste and not is_agent
        streaming = cfg.speech.streaming_transcription and not is_agent
        session.submit(
            audio,
            language=cfg.speech.language if cfg.speech.language != "auto" else None,
            auto_paste=auto_paste,
            context=context,
            segment_callback=session.streaming_callback(
                auto_paste=auto_paste, paste_delay_ms=cfg.clipboard.paste_delay_ms
            )
            if streaming
            else None,
        )

    def _discard_stream(self) -> None:
        if self._vad_monitor is not None:
            self._vad_monitor.stop()
        self._capture.stop()
        self._capture.drain()
        self._recording_started_at = None

    def _publish_status(self, status: str) -> None:
        self._publish(
            WebSocketMessage(type=WebSocketMessageType.STATUS_UPDATE, payload={"status": status})
        )

    @staticmethod
    def _run_hooks(hooks: Sequence[Callable[[], None]], kind: str) -> None:
        for hook in hooks:
            try:
                hook()
            except Exception:
                logger.exception("Recording hook failed", kind=kind)
