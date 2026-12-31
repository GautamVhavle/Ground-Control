"""Local GGUF correction service and the process-wide runtime."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from loguru import logger

from groundcontrol.corrections._apple import (
    AppleFoundationCorrectionService,
    AppleFoundationStatus,
    get_apple_foundation_status,
)
from groundcontrol.corrections._prompts import (
    build_cloud_messages,
    build_messages,
    cloud_output_budget,
    cloud_timeout_budget,
    sanitize_output,
    sanitize_output_with_reason,
)
from groundcontrol.models._catalog import (
    DEFAULT_CORRECTION_MODEL_ID,
    LIGHT_CORRECTION_MODEL_ID,
)
from groundcontrol.models._types import ModelType

if TYPE_CHECKING:
    from groundcontrol.models._types import ModelInfo

_DEFAULT_CONTEXT_TOKENS = 2048


def _model_file(info: ModelInfo) -> Path | None:
    """Return the GGUF file for a registry entry, resolving catalog directories."""
    if not info.path:
        return None
    path = Path(info.path)
    if path.is_file():
        return path
    if not path.is_dir():
        return None
    from groundcontrol.models._catalog import get_catalog_entry

    entry = get_catalog_entry(info.id)
    if entry is not None:
        for name in entry.required_files:
            candidate = path / name
            if candidate.is_file():
                return candidate
    candidates = sorted(path.glob("*.gguf"))
    return candidates[0] if candidates else None


def _service_kind(info: ModelInfo) -> str | None:
    """Return 'mlx' for an MLX model directory, 'gguf' for a GGUF file, or None."""
    if not info.path:
        return None
    path = Path(info.path)
    if path.is_dir():
        has_weights = (path / "model.safetensors").is_file() or any(path.glob("*.safetensors"))
        if (path / "config.json").is_file() and has_weights:
            return "mlx"
        if _model_file(info) is not None:
            return "gguf"
        return None
    if path.is_file() and path.suffix.lower() == ".gguf":
        return "gguf"
    return None


class LocalCorrectionService:
    """Thin llama.cpp wrapper tailored to short transcript editing.

    The llama context is created lazily and guarded by a lock because a llama.cpp
    context is not safe for concurrent decoding. Nothing here raises to the pipeline:
    callers receive ``None`` on failure and paste the original transcript.
    """

    def __init__(
        self,
        model_path: str | Path,
        *,
        n_ctx: int = _DEFAULT_CONTEXT_TOKENS,
        n_threads: int | None = None,
        n_gpu_layers: int = 0,
        verbose: bool = False,
    ) -> None:
        self._model_path = Path(model_path)
        self._n_ctx = n_ctx
        self._n_threads = n_threads or max(2, min(6, (os.cpu_count() or 4) - 1))
        self._n_gpu_layers = n_gpu_layers
        self._verbose = verbose
        self._model: Any = None
        self._lock = threading.Lock()

    @property
    def model_path(self) -> Path:
        """Path of the GGUF file backing this service."""
        return self._model_path

    @property
    def is_ready(self) -> bool:
        """Whether the model is loaded in memory."""
        return self._model is not None

    def load(self) -> None:
        """Load the GGUF model if it is not already loaded."""
        with self._lock:
            self._load_locked()

    def warm_up(self, mode_id: str = "default") -> None:
        """Load the model and prime the selected mode's shared prompt."""
        with self._lock:
            self._load_locked()
            try:
                self._model.create_chat_completion(
                    messages=build_messages("hello world", mode_id=mode_id),
                    temperature=0.0,
                    max_tokens=4,
                )
            except Exception as exc:  # pragma: no cover - environmental
                logger.debug("Correction warm-up completion failed", error=str(exc))

    def correct(
        self,
        text: str,
        *,
        mode_id: str = "default",
        mode_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> str | None:
        """Return cleaned text, or ``None`` when generation should be ignored."""
        source = text.strip()
        if not source or not self._model_path.is_file():
            return None
        with self._lock:
            self._load_locked()
            messages = build_messages(source, mode_id=mode_id, mode_prompt=mode_prompt)
            budget = self._output_budget(source, messages, max_tokens)
            if budget <= 0:
                logger.debug("Skipping local correction: transcript exceeds context window")
                return None
            started = time.perf_counter()
            try:
                output: Any = self._model.create_chat_completion(
                    messages=messages,
                    temperature=temperature,
                    top_p=0.8,
                    top_k=20,
                    repeat_penalty=1.05,
                    max_tokens=budget,
                    seed=42,
                )
                raw = str(output["choices"][0]["message"]["content"] or "")
            except Exception as exc:
                logger.warning("Local correction generation failed", error=str(exc))
                return None
            logger.info(
                "Local correction complete",
                mode=mode_id,
                latency_ms=round((time.perf_counter() - started) * 1000),
                source_chars=len(source),
                output_chars=len(raw.strip()),
            )
            return sanitize_output(raw, source, mode_id)

    def shutdown(self) -> None:
        """Unload the model and release its memory."""
        with self._lock:
            self._model = None

    def _load_locked(self) -> None:
        if self._model is not None:
            return
        if not self._model_path.is_file():
            raise FileNotFoundError(f"Correction model not found: {self._model_path}")
        if self._n_gpu_layers != 0:
            # ggml-metal residency sets can abort in a static destructor on interpreter
            # exit; disabling them is slightly slower at load but exits cleanly.
            os.environ.setdefault("GGML_METAL_NO_RESIDENCY", "1")
        from llama_cpp import Llama  # type: ignore[import-untyped,import-not-found]

        started = time.perf_counter()
        self._model = Llama(
            model_path=str(self._model_path),
            n_ctx=self._n_ctx,
            n_threads=self._n_threads,
            n_gpu_layers=self._n_gpu_layers,
            verbose=self._verbose,
            seed=42,
        )
        logger.info(
            "Local correction model loaded",
            path=str(self._model_path),
            n_ctx=self._n_ctx,
            n_threads=self._n_threads,
            n_gpu_layers=self._n_gpu_layers,
            load_ms=round((time.perf_counter() - started) * 1000),
        )

    def _output_budget(self, source: str, messages: list[dict[str, str]], max_tokens: int) -> int:
        words = max(1, len(source.split()))
        prompt_chars = sum(len(message["content"]) for message in messages)
        # Conservative token estimate: ~3.4 chars/token for English prose.
        prompt_tokens = int(prompt_chars / 3.4) + 16
        desired = min(max_tokens, max(32, int(words * 2.0 + 24)))
        available = self._n_ctx - prompt_tokens - 16
        if available < 16:
            return 0
        return min(desired, available)


class MlxCorrectionService:
    """Local Polish backed by the MLX model already bundled in the Phonon worker.

    On Apple Silicon this avoids a second inference runtime and is about 2x faster
    and lighter than running Qwen through llama.cpp on the CPU/Metal path.
    """

    def __init__(self, model_dir: str | Path) -> None:
        self._model_dir = Path(model_dir)
        self._ready = False
        self._lock = threading.Lock()

    @property
    def model_path(self) -> Path:
        """Directory containing the MLX model files."""
        return self._model_dir

    @property
    def is_ready(self) -> bool:
        """Whether the MLX model has been warmed in the worker."""
        return self._ready

    def load(self) -> None:
        """Load the MLX model in the active Phonon worker (raises when unavailable)."""
        from groundcontrol.speech import get_speech_engine

        with self._lock:
            engine = get_speech_engine()
            if not engine.is_loaded():
                raise RuntimeError("Speech engine is not loaded yet")
            polish = getattr(engine, "polish", None)
            if polish is None:
                raise RuntimeError("Local Polish MLX requires the Phonon speech engine")
            result = polish(
                build_messages("hello world", mode_id="default"),
                model_dir=str(self._model_dir),
                max_tokens=1,
                temperature=0.0,
            )
            if result is None:
                raise RuntimeError("Local Polish MLX requires the Phonon speech engine")
            self._ready = True

    def warm_up(self, mode_id: str = "default") -> None:
        """Wait for the speech worker, then prime the selected mode's prompt cache."""
        from groundcontrol.speech import get_speech_engine

        deadline = time.monotonic() + 25.0
        while time.monotonic() < deadline:
            engine = get_speech_engine()
            if engine.is_loaded():
                try:
                    polish = getattr(engine, "polish", None)
                    if polish is None:
                        return
                    result = polish(
                        build_messages("hello world", mode_id=mode_id),
                        model_dir=str(self._model_dir),
                        max_tokens=1,
                        temperature=0.0,
                    )
                except Exception as exc:
                    logger.debug("MLX polish warm-up will retry", error=str(exc))
                    time.sleep(0.25)
                    continue
                if result is None:
                    return
                with self._lock:
                    self._ready = True
                return
            time.sleep(0.2)
        logger.warning("Local Polish MLX warm-up timed out waiting for the speech worker")

    def correct(
        self,
        text: str,
        *,
        mode_id: str = "default",
        mode_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> str | None:
        """Polish text through the MLX worker; return None on any failure."""
        from groundcontrol.speech import get_speech_engine

        source = text.strip()
        if not source:
            return None
        messages = build_messages(source, mode_id=mode_id, mode_prompt=mode_prompt)
        words = max(1, len(source.split()))
        budget = min(max_tokens, max(32, int(words * 2.0 + 24)))
        started = time.perf_counter()
        try:
            polish = getattr(get_speech_engine(), "polish", None)
            if polish is None:
                return None
            raw = polish(
                messages,
                model_dir=str(self._model_dir),
                max_tokens=budget,
                temperature=temperature,
            )
        except Exception as exc:
            logger.warning("MLX Local Polish failed - using raw transcript", error=str(exc))
            self._ready = False
            return None
        if raw is None:
            return None
        logger.info(
            "Local correction complete (MLX)",
            mode=mode_id,
            latency_ms=round((time.perf_counter() - started) * 1000),
            source_chars=len(source),
            output_chars=len(raw.strip()),
        )
        with self._lock:
            self._ready = True
        return sanitize_output(raw, source, mode_id)

    def shutdown(self) -> None:
        """Release the MLX model held by the speech worker."""
        from groundcontrol.speech import get_speech_engine

        try:
            unload = getattr(get_speech_engine(), "polish_unload", None)
            if unload is not None:
                unload()
        except Exception as exc:
            logger.debug("Could not release MLX polish model", error=str(exc))
        self._ready = False


class CorrectionRuntime:
    """Resolves the active installed correction model and runs it when enabled."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._service: LocalCorrectionService | MlxCorrectionService | None = None
        self._apple_service: AppleFoundationCorrectionService | None = None
        self._apple_status: AppleFoundationStatus | None = None
        self._signature: tuple[str, int, int, str] | None = None
        self._warming = False

    def apple_status(self, *, refresh: bool = False) -> AppleFoundationStatus:
        """Return cached Apple Foundation Models eligibility for this runtime."""
        if self._apple_status is None or refresh:
            self._apple_status = get_apple_foundation_status()
        return self._apple_status

    def resolve_model(self) -> ModelInfo | None:
        """Return the configured (or default) installed correction model, if any."""
        from groundcontrol.config.settings import get_settings
        from groundcontrol.models import get_model_registry

        registry = get_model_registry()
        configured = get_settings().corrections.model_id
        candidates: list[str] = []
        if configured:
            candidates.append(configured)
        candidates.extend([DEFAULT_CORRECTION_MODEL_ID, LIGHT_CORRECTION_MODEL_ID])
        for model_id in candidates:
            info = registry.get_model(model_id)
            if info is not None and info.is_installed and _service_kind(info) is not None:
                return info
        installed = registry.list_models(installed_only=True, model_type=ModelType.CORRECTION)
        for info in installed:
            if _service_kind(info) is not None:
                return info
        return None

    def is_ready(self) -> bool:
        """Whether a correction engine is currently ready to serve a request."""
        return self.status_state() in {"ready", "fallback"}

    @property
    def uses_general_llm(self) -> bool:
        """Whether this runtime delegates corrections to the configured AI Provider."""
        from groundcontrol.config.settings import get_settings

        return get_settings().corrections.provider == "cloud"

    def warm_loaded(self) -> None:
        """Page an already-loaded model back in without cold-loading a new one."""
        if self.uses_general_llm:
            self.warm_up()
            return
        with self._lock:
            loaded = (self._service is not None and self._service.is_ready) or (
                self._apple_service is not None and self._apple_service.is_ready
            )
        if loaded:
            self.warm_up()

    def status_state(self) -> str:
        """Return the selected engine state used by the status endpoint and UI."""
        from groundcontrol.config.settings import get_settings

        cfg = get_settings().corrections
        if not cfg.enabled:
            return "disabled"
        if cfg.provider == "cloud":
            return "ready" if get_settings().llm.enabled else "unavailable"
        if get_settings().llm.active_mode_id in {"ask_ai", "voice_agent"}:
            # The local model is deliberately unloaded while the general LLM handles
            # Ask AI or Voice Agent. Report that accurately instead of pretending to warm.
            return "standby"
        apple_ready = self._apple_service is not None and self._apple_service.is_ready
        fallback_ready = self._service is not None and self._service.is_ready
        if cfg.provider == "apple":
            if not self.apple_status().available:
                return "fallback" if fallback_ready else "unavailable"
            if apple_ready:
                return "ready"
            return "fallback" if fallback_ready else "warming"
        if self.resolve_model() is None:
            return "unavailable"
        return "ready" if fallback_ready else "warming"

    def warm_up(self) -> None:
        """Load and warm the correction model when corrections are enabled."""
        from groundcontrol.config.settings import get_settings

        cfg = get_settings()
        if not cfg.corrections.enabled:
            return
        if cfg.corrections.provider == "cloud":
            if cfg.llm.enabled:
                try:
                    from groundcontrol.llm import get_llm_provider
                    from groundcontrol.llm._types import WarmableLLMProvider

                    provider = get_llm_provider()
                    if isinstance(provider, WarmableLLMProvider):
                        provider.warm_up()
                except Exception as exc:
                    logger.debug("Cloud polish connection warm-up failed", error=str(exc))
            return
        active_mode_id = cfg.llm.active_mode_id
        warm_mode_id = (
            active_mode_id if active_mode_id not in {"ask_ai", "voice_agent"} else "default"
        )
        if cfg.corrections.provider == "apple" and self.apple_status().available:
            # Warm the fast installed fallback first so Apple throttling never leaves
            # dictation without a ready correction engine. Then warm Apple's model.
            info = self.resolve_model()
            if info is not None:
                kind = _service_kind(info)
                if kind is not None:
                    try:
                        self._ensure_service(info, kind).warm_up(mode_id=warm_mode_id)
                        logger.info("Local Polish fallback ready", provider=kind)
                    except Exception as exc:
                        logger.warning(
                            "Local Polish fallback failed to warm",
                            provider=kind,
                            error=str(exc),
                        )
            try:
                self._ensure_apple_service().warm_up()
            except Exception as exc:
                logger.warning("Apple Foundation Models warm-up failed", error=str(exc))
            return
        info = self.resolve_model()
        if info is None:
            return
        kind = _service_kind(info)
        if kind is None:
            return
        service = self._ensure_service(info, kind)
        service.warm_up(mode_id=warm_mode_id)
        logger.info("Local Polish ready", provider=kind)

    def correct(
        self,
        text: str,
        *,
        mode_id: str = "default",
        mode_prompt: str | None = None,
        allow_load: bool = False,
    ) -> str | None:
        """Run the selected on-device LLM for cleanup and the requested transformation.

        Every transformation mode first receives a model-backed cleanup pass. The cleaned
        transcript then goes through the selected mode prompt. This keeps spoken correction
        resolution accurate without deterministic text rewriting. If the model is cold or
        fails validation, return ``None`` so the pipeline keeps the raw transcript instead
        of fabricating a polished result.
        """
        from groundcontrol.config.settings import get_settings

        cfg = get_settings().corrections
        if not cfg.enabled:
            return None
        # A cloud model is strong enough to apply the selected tone and resolve
        # spoken repairs in one request. Keep the two-pass path for the small local
        # model, where split cleanup and rewriting are more reliable.
        if mode_id == "default" or cfg.provider == "cloud":
            return self._correct_once(
                text,
                mode_id=mode_id,
                mode_prompt=mode_prompt,
                allow_load=allow_load,
            )

        cleaned = self._correct_once(
            text,
            mode_id="default",
            mode_prompt=None,
            allow_load=allow_load,
        )
        if cleaned is None:
            return None
        transformed = self._correct_once(
            cleaned,
            mode_id=mode_id,
            mode_prompt=mode_prompt,
            allow_load=allow_load,
        )
        if transformed is not None:
            return transformed
        logger.warning(
            "Local transformation failed validation - using model-backed cleanup",
            mode=mode_id,
        )
        return cleaned

    def _correct_once(
        self,
        text: str,
        *,
        mode_id: str,
        mode_prompt: str | None,
        allow_load: bool,
    ) -> str | None:
        """Run one model-backed pass with the selected engine and safe fallback."""
        from groundcontrol.config.settings import get_settings

        cfg = get_settings().corrections
        if cfg.provider == "cloud":
            return self._correct_cloud(
                text,
                mode_id=mode_id,
                mode_prompt=mode_prompt,
                temperature=cfg.temperature,
            )
        if cfg.provider == "apple" and self.apple_status().available:
            try:
                service = self._ensure_apple_service()
                if not service.is_ready:
                    self._start_background_warm()
                if service.is_ready:
                    result = service.correct(
                        text,
                        mode_id=mode_id,
                        mode_prompt=mode_prompt,
                        temperature=cfg.temperature,
                        max_tokens=cfg.max_tokens,
                    )
                    if result is not None:
                        return result
            except Exception as exc:
                logger.warning(
                    "Apple Foundation Models was unavailable or slow - trying Local Polish",
                    error=str(exc),
                )
        info = self.resolve_model()
        if info is None:
            return None
        kind = _service_kind(info)
        if kind is None:
            return None
        try:
            service = self._ensure_service(info, kind)
            if not service.is_ready:
                self._start_background_warm()
                if not allow_load:
                    return None
                service.warm_up(mode_id=mode_id)
            if not service.is_ready:
                return None
            result = service.correct(
                text,
                mode_id=mode_id,
                mode_prompt=mode_prompt,
                temperature=cfg.temperature,
                max_tokens=cfg.max_tokens,
            )
            if result is not None:
                return result
            logger.info("Local correction output was rejected", mode=mode_id)
            return None
        except Exception as exc:
            logger.warning("Local correction unavailable - keeping raw transcript", error=str(exc))
            return None

    @staticmethod
    def _correct_cloud(
        text: str,
        *,
        mode_id: str,
        mode_prompt: str | None,
        temperature: float,
    ) -> str | None:
        """Polish with the configured AI Provider when cloud polishing is selected."""
        from groundcontrol.llm import get_llm_provider

        try:
            from groundcontrol.config.settings import get_settings

            if not get_settings().llm.enabled:
                return None
            provider = get_llm_provider()
            metadata = provider.metadata()
            if metadata.is_local:
                logger.warning("Cloud polish requires a non-local AI Provider")
                return None
            settings = get_settings()
            cfg = settings.corrections
            messages = build_cloud_messages(text, mode_id=mode_id, mode_prompt=mode_prompt)
            budget = cloud_output_budget(text, cfg.cloud_max_tokens)
            deadline = cloud_timeout_budget(
                text, cfg.cloud_timeout_seconds, cfg.cloud_timeout_max_seconds
            )
            started = time.perf_counter()
            generate_messages = getattr(provider, "generate_messages", None)
            raw: str | None
            if callable(generate_messages):
                raw_candidate: object = generate_messages(
                    messages,
                    temperature=temperature,
                    max_tokens=budget,
                    timeout=deadline,
                    reasoning_effort="none",
                )
                raw = raw_candidate if isinstance(raw_candidate, str) else None
            else:
                prompt = "\n\n".join(message["content"] for message in messages)
                raw = provider.generate(
                    prompt,
                    temperature=temperature,
                    max_tokens=budget,
                    timeout=deadline,
                    reasoning_effort="none",
                )
            elapsed_ms = round((time.perf_counter() - started) * 1000)
            cleaned, reason = sanitize_output_with_reason(raw, text, mode_id)
            if cleaned is None:
                logger.info(
                    "Cloud correction output was rejected",
                    mode=mode_id,
                    reason=reason,
                    source_words=len(text.split()),
                    output_words=len(raw.split()) if isinstance(raw, str) else 0,
                    elapsed_ms=elapsed_ms,
                    timeout_s=round(deadline, 2),
                )
            else:
                logger.debug(
                    "Cloud correction complete",
                    mode=mode_id,
                    source_words=len(text.split()),
                    output_words=len(cleaned.split()),
                    elapsed_ms=elapsed_ms,
                    timeout_s=round(deadline, 2),
                )
            return cleaned
        except Exception as exc:
            logger.warning("Cloud polish unavailable - keeping raw transcript", error=str(exc))
            return None

    def reset(self) -> None:
        """Unload the loaded model (used after deleting a model or changing settings)."""
        with self._lock:
            if self._service is not None:
                self._service.shutdown()
            if self._apple_service is not None:
                self._apple_service.shutdown()
            self._service = None
            self._apple_service = None
            self._apple_status = None
            self._signature = None
            self._warming = False

    def _start_background_warm(self) -> None:
        with self._lock:
            if self._warming:
                return
            self._warming = True

        def _warm() -> None:
            try:
                self.warm_up()
            finally:
                with self._lock:
                    self._warming = False

        threading.Thread(target=_warm, daemon=True, name="correction-warmup").start()

    def _ensure_apple_service(self) -> AppleFoundationCorrectionService:
        with self._lock:
            if self._apple_service is None:
                self._apple_service = AppleFoundationCorrectionService()
            return self._apple_service

    def _ensure_service(
        self, info: ModelInfo, kind: str
    ) -> LocalCorrectionService | MlxCorrectionService:
        from groundcontrol.config.settings import get_settings

        if kind == "mlx":
            signature = (str(info.path), 0, 0, "mlx")
            with self._lock:
                if self._service is not None and self._signature == signature:
                    return self._service
                if self._service is not None:
                    self._service.shutdown()
                self._service = MlxCorrectionService(info.path)
                self._signature = signature
                return self._service
        file_path = _model_file(info)
        if file_path is None:
            raise FileNotFoundError(f"GGUF correction model not found at {info.path}")
        advanced = get_settings().advanced
        n_threads = max(1, min(int(advanced.cpu_threads), os.cpu_count() or 4))
        n_gpu_layers = 999 if advanced.gpu_enabled else 0
        signature = (str(file_path), n_threads, n_gpu_layers, "gguf")
        with self._lock:
            if self._service is not None and self._signature == signature:
                return self._service
            if self._service is not None:
                self._service.shutdown()
            self._service = LocalCorrectionService(
                file_path,
                n_threads=n_threads,
                n_gpu_layers=n_gpu_layers,
            )
            self._signature = signature
            return self._service


_runtime = CorrectionRuntime()


def get_correction_runtime() -> CorrectionRuntime:
    """Return the process-wide correction runtime."""
    return _runtime


def set_correction_runtime(runtime: CorrectionRuntime | None) -> None:
    """Replace the process-wide runtime (tests)."""
    global _runtime
    _runtime = runtime or CorrectionRuntime()


def reset_correction_runtime() -> None:
    """Unload any loaded correction model and clear the cached service."""
    _runtime.reset()
