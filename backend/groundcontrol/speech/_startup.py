"""Background model loading so the API can serve requests while models warm up."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from loguru import logger

from groundcontrol.speech._types import ModelLoadBusyError, ModelLoadState

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from groundcontrol.speech._types import ModelMetadata, SpeechEngine

EVENT_MODEL_LOADING: Final = "speech_model_loading"
EVENT_MODEL_LOADED: Final = "speech_model_loaded"
EVENT_MODEL_ERROR: Final = "speech_model_error"
EVENT_MODEL_UNLOADED: Final = "speech_model_unloaded"

PIPELINE_READY_TIMEOUT_SECONDS: Final = 30.0
"""How long a pipeline run waits for an in-flight model load before being skipped."""

type EventPublisher = Callable[[str, dict[str, Any]], None]


@dataclass(frozen=True)
class StartupTask:
    """An optional unit of startup work run on its own daemon thread.

    Attributes:
        name: Short identifier used in the thread name.
        run: Callable executed on the background thread.
        failure_message: Warning logged (with traceback) if *run* raises.
    """

    name: str
    run: Callable[[], None]
    failure_message: str


class ModelWarmupCoordinator:
    """Loads the speech model, VAD and optional tasks off the startup path.

    Every speech model load (startup and ``/speech/load``) goes through
    :meth:`load_model`, and every unload through :meth:`unload_model`. Both claim
    the same slot, so they are serialised, and publish the ``speech_model_*``
    events through the injected *publish* callable.
    """

    def __init__(
        self,
        engine: SpeechEngine,
        publish: EventPublisher,
        startup_tasks: Sequence[StartupTask] = (),
    ) -> None:
        """Create a coordinator; nothing runs until :meth:`start` or :meth:`load_model`."""
        self._engine = engine
        self._publish = publish
        self._startup_tasks = tuple(startup_tasks)
        self._guard = threading.Lock()
        self._loading = False
        self._started = False
        self._last_error: str | None = None
        self._fallback_from: str | None = None
        # Set whenever no load is in flight, so idle coordinators never block waiters.
        self._settled = threading.Event()
        self._settled.set()

    @property
    def state(self) -> ModelLoadState:
        """Return the current lifecycle state, derived from the engine when idle."""
        with self._guard:
            loading = self._loading
            failed = self._last_error is not None
        if loading:
            return ModelLoadState.LOADING
        if self._engine.is_loaded():
            return ModelLoadState.READY
        return ModelLoadState.ERROR if failed else ModelLoadState.IDLE

    @property
    def fallback_from(self) -> str | None:
        """Return the id that failed when the loaded model is its fallback, else ``None``."""
        with self._guard:
            return self._fallback_from

    def wait_until_ready(self, timeout: float | None = None) -> bool:
        """Block until no load is in flight; return ``False`` if *timeout* elapsed first.

        Returns ``True`` as soon as loading has settled, whether it ended in
        ``ready`` or ``error``; callers inspect :attr:`state` if they care.
        """
        return self._settled.wait(timeout)

    def start(
        self,
        model_id: str,
        device: str = "auto",
        *,
        fallback_id: str | None = None,
    ) -> None:
        """Start startup work on daemon threads and return immediately.

        Args:
            model_id: Registry id of the model to load.
            device: ``"auto"``, ``"cpu"`` or ``"cuda"``.
            fallback_id: Model loaded instead when loading *model_id* fails. The persisted
                setting is never changed by the fallback.
        """
        with self._guard:
            if self._started:
                return
            self._started = True

        for task in self._startup_tasks:
            threading.Thread(
                target=self._run_task,
                args=(task,),
                daemon=True,
                name=f"model-loader-{task.name}",
            ).start()

        if self._engine.is_loaded():
            return
        try:
            self._begin_load()
        except ModelLoadBusyError:
            logger.info("Speech model load already in progress - skipping startup load")
            return
        logger.info("Auto-loading speech model at startup", model=model_id)
        threading.Thread(
            target=self._run_load,
            args=(model_id, device, None, fallback_id),
            daemon=True,
            name="model-loader",
        ).start()

    def load_model(
        self,
        model_id: str,
        device: str = "auto",
        *,
        on_loaded: Callable[[], None] | None = None,
    ) -> bool:
        """Load *model_id* on the calling thread; return ``True`` on success.

        Args:
            model_id: Registry id of the model (e.g. ``whisper-small``).
            device: ``"auto"``, ``"cpu"`` or ``"cuda"``.
            on_loaded: Called after a successful load, before ``speech_model_loaded``
                is published (used to persist the active model).

        Raises:
            ModelLoadBusyError: If another load is already in progress.
        """
        self._begin_load()
        return self._run_load(model_id, device, on_loaded)

    def unload_model(self, *, on_unloaded: Callable[[], None] | None = None) -> bool:
        """Unload the current model on the calling thread; return ``True`` if one was loaded.

        Claims the same slot as :meth:`load_model`, so a load can never start
        between the busy check and the unload.

        Args:
            on_unloaded: Called after the engine unloaded, before
                ``speech_model_unloaded`` is published (used to clear the persisted model).

        Raises:
            ModelLoadBusyError: If a load or unload is already in progress.
        """
        self._begin_load()
        unloaded = False
        try:
            if self._engine.is_loaded():
                self._engine.unload()
                unloaded = True
                if on_unloaded is not None:
                    on_unloaded()
                self._emit(EVENT_MODEL_UNLOADED, {})
        finally:
            # A no-op unload must not erase a recorded load error.
            self._release(None if unloaded else self._last_error)
        return unloaded

    def _begin_load(self) -> None:
        """Claim the single load slot or raise :class:`ModelLoadBusyError`."""
        with self._guard:
            if self._loading or self._engine.is_loading:
                raise ModelLoadBusyError("A model load or unload operation is already in progress")
            self._loading = True
            self._settled.clear()

    def _run_load(
        self,
        model_id: str,
        device: str,
        on_loaded: Callable[[], None] | None,
        fallback_id: str | None = None,
    ) -> bool:
        """Perform a load for a slot claimed by :meth:`_begin_load`.

        When the load fails and *fallback_id* names a different model, that model is loaded
        instead and ``speech_model_loaded`` reports ``fallback_from``. A failing fallback ends
        in the ``error`` state; there is no second fallback.
        """
        self._emit(EVENT_MODEL_LOADING, {"model_id": model_id})
        with self._guard:
            self._fallback_from = None
        target = model_id
        fallback_from: str | None = None
        try:
            load_ms = self._load_engine(model_id, device, on_loaded)
        except Exception as exc:
            if fallback_id is None or fallback_id == model_id:
                return self._fail(model_id, exc)
            reason = str(exc) or type(exc).__name__
            logger.opt(exception=True).warning(
                "Speech model fallback: {model_id} failed ({reason}) \u2192 {fallback_id}",
                model_id=model_id,
                reason=reason,
                fallback_id=fallback_id,
            )
            target = fallback_id
            fallback_from = model_id
            self._emit(EVENT_MODEL_LOADING, {"model_id": fallback_id})
            try:
                load_ms = self._load_engine(fallback_id, device, None)
            except Exception as fallback_exc:
                return self._fail(fallback_id, fallback_exc)

        with self._guard:
            self._fallback_from = fallback_from
        meta = self._read_metadata(target)
        self._log_ready(target, meta, load_ms)
        try:
            self._emit(
                EVENT_MODEL_LOADED, self._loaded_payload(target, meta, load_ms, fallback_from)
            )
        finally:
            self._release(None)
        return True

    def _load_engine(
        self,
        model_id: str,
        device: str,
        on_loaded: Callable[[], None] | None,
    ) -> int:
        """Replace the loaded model with *model_id* and return the engine load time in ms."""
        if self._engine.is_loaded():
            logger.info("Unloading existing model before loading new one")
            self._engine.unload()
        started = time.perf_counter()
        self._engine.load(model_id=model_id, device=device)
        load_ms = round((time.perf_counter() - started) * 1000)
        if on_loaded is not None:
            on_loaded()
        return load_ms

    def _fail(self, model_id: str, exc: Exception) -> bool:
        """Record a failed load, publish ``speech_model_error`` and release the slot."""
        error = str(exc) or type(exc).__name__
        logger.opt(exception=exc).error(
            "Failed to load speech model", model_id=model_id, error=error
        )
        # Publish before releasing so waiters never observe "settled" ahead of the event.
        try:
            self._emit(EVENT_MODEL_ERROR, {"model_id": model_id, "error": error})
        finally:
            self._release(error)
        return False

    def _release(self, error: str | None) -> None:
        """Free the load slot and wake anything waiting for the load to settle."""
        with self._guard:
            self._loading = False
            self._last_error = error
            self._settled.set()

    def _read_metadata(self, model_id: str) -> ModelMetadata | None:
        """Return the loaded model's metadata, or ``None`` when it cannot be read.

        The load itself succeeded, so an unreadable metadata snapshot only degrades the
        event and log line; the engine stays the source of truth for :attr:`state`.
        """
        try:
            if not self._engine.is_loaded():
                return None
            return self._engine.metadata()
        except Exception as exc:
            logger.opt(exception=True).warning(
                "Could not read loaded model metadata", model_id=model_id, error=str(exc)
            )
            return None

    @staticmethod
    def _loaded_payload(
        model_id: str,
        meta: ModelMetadata | None,
        load_ms: int,
        fallback_from: str | None,
    ) -> dict[str, Any]:
        """Build the ``speech_model_loaded`` payload.

        Engine fields are ``None`` when *meta* is unavailable; ``fallback_from`` carries the
        model that failed when a fallback was loaded in its place.
        """
        return {
            "model_id": model_id,
            "engine": None if meta is None else meta.engine,
            "display_name": None if meta is None else meta.display_name,
            "device": None if meta is None else meta.device,
            "compute_type": None if meta is None else meta.compute_type,
            "load_ms": load_ms,
            "fallback_from": fallback_from,
        }

    @staticmethod
    def _log_ready(model_id: str, meta: ModelMetadata | None, load_ms: int) -> None:
        """Log the ``Speech model ready`` line with the model and load time in the message."""
        if meta is None:
            logger.info(
                "Speech model ready: {model_id} in {load_ms} ms",
                model_id=model_id,
                load_ms=load_ms,
            )
            return
        threads_part = f", {meta.threads} threads" if meta.threads else ""
        logger.info(
            "Speech model ready: {model_id} ({engine}, {device}/{compute_type}{threads_part}) "
            "in {load_ms} ms",
            model_id=model_id,
            engine=meta.engine,
            device=meta.device,
            compute_type=meta.compute_type,
            threads_part=threads_part,
            threads=meta.threads,
            load_ms=load_ms,
        )

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        """Publish an event, logging instead of raising if publishing fails."""
        try:
            self._publish(event_type, payload)
        except Exception as exc:
            logger.opt(exception=True).warning(
                "Failed to publish speech model event", type=event_type, error=str(exc)
            )

    @staticmethod
    def _run_task(task: StartupTask) -> None:
        """Run an optional startup task, logging its failure without propagating."""
        try:
            task.run()
        except Exception as exc:
            logger.opt(exception=True).warning(task.failure_message, error=str(exc))
