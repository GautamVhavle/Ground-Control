"""llama.cpp LLM provider.

Uses ``llama-cpp-python`` to load and run GGUF model files locally.
The heavy ``Llama`` object is only constructed in :meth:`initialize` so the
class can be created without the optional dependency being installed.

Install with: ``pip install groundcontrol[llm]``
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from loguru import logger

from groundcontrol.llm._chat import has_images
from groundcontrol.llm._types import (
    LLMCancelledError,
    LLMError,
    LLMProviderMetadata,
    LLMVisionUnsupportedError,
)

if TYPE_CHECKING:
    import threading
    from collections.abc import Iterator, Sequence

    from groundcontrol.llm._types import ChatMessage


class LlamaCppProvider:
    """LLM provider backed by llama.cpp (GGUF models).

    Args:
        model_path: Absolute path to a ``.gguf`` model file.  Must be set
            before calling :meth:`initialize`.
        n_ctx: Context window size in tokens.
        n_threads: Number of CPU threads for inference.
        n_gpu_layers: Number of model layers to offload to the GPU
            (0 = CPU-only).
        verbose: Whether to let llama.cpp print its own log output.
    """

    def __init__(
        self,
        model_path: str | None = None,
        n_ctx: int = 2048,
        n_threads: int = 4,
        n_gpu_layers: int = 0,
        verbose: bool = False,
    ) -> None:
        """Initialise without loading the model."""
        self._model_path = model_path
        self._n_ctx = n_ctx
        self._n_threads = n_threads
        self._n_gpu_layers = n_gpu_layers
        self._verbose = verbose
        self._model: Any = None

    # ------------------------------------------------------------------
    # LLMProvider protocol
    # ------------------------------------------------------------------

    def initialize(self) -> None:
        """Load the GGUF model into memory.

        Raises:
            LLMError: If ``model_path`` is not set, the file is missing, or
                ``llama-cpp-python`` is not installed.
        """
        if self._model_path is None:
            raise LLMError("No model path configured for the llama.cpp provider")

        model_file = Path(self._model_path)
        if not model_file.exists():
            raise LLMError(f"GGUF model file not found: {self._model_path}")

        try:
            if self._n_gpu_layers != 0:
                import os

                os.environ.setdefault("GGML_METAL_NO_RESIDENCY", "1")
            from llama_cpp import Llama  # type: ignore[import-untyped,import-not-found]
        except ImportError as exc:
            raise LLMError(
                "llama-cpp-python is not installed. Install with: pip install groundcontrol[llm]"
            ) from exc

        try:
            self._model = Llama(
                model_path=self._model_path,
                n_ctx=self._n_ctx,
                n_threads=self._n_threads,
                n_gpu_layers=self._n_gpu_layers,
                verbose=self._verbose,
            )
            logger.info(
                "llama.cpp model loaded",
                path=self._model_path,
                n_ctx=self._n_ctx,
                n_gpu_layers=self._n_gpu_layers,
            )
        except Exception as exc:
            raise LLMError(f"Failed to load GGUF model: {exc}") from exc

    def generate(
        self,
        prompt: str,
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        timeout: float | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        """Generate a completion for *prompt*.

        Raises:
            LLMError: If the model is not loaded or generation fails.
        """
        # Local inference has no HTTP deadline or provider reasoning control.
        _ = (timeout, reasoning_effort)
        if self._model is None:
            raise LLMError("llama.cpp model is not initialized - call initialize() first")

        try:
            output: Any = self._model.create_chat_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return str(output["choices"][0]["message"]["content"]).strip()
        except Exception as exc:
            raise LLMError(f"llama.cpp generation failed: {exc}") from exc

    def supports_vision(self) -> bool:
        """The bundled llama.cpp integration loads text-only GGUF models."""
        return False

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        cancel: threading.Event | None = None,
        reasoning_effort: str | None = None,
    ) -> Iterator[str]:
        """Stream a reply token by token from ``create_chat_completion(stream=True)``.

        Raises:
            LLMVisionUnsupportedError: If any message carries an image.
            LLMCancelledError: If *cancel* is set.
            LLMError: If the model is not loaded or generation fails.
        """
        del reasoning_effort
        if self._model is None:
            raise LLMError("llama.cpp model is not initialized - call initialize() first")
        if has_images(messages):
            raise LLMVisionUnsupportedError("llama.cpp text models do not accept images")
        try:
            chunks: Any = self._model.create_chat_completion(
                messages=[{"role": m.role, "content": m.content} for m in messages],
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True,
            )
            for chunk in chunks:
                if cancel is not None and cancel.is_set():
                    raise LLMCancelledError("generation cancelled")
                content = chunk["choices"][0].get("delta", {}).get("content")
                if isinstance(content, str) and content:
                    yield content
        except LLMError:
            raise
        except Exception as exc:
            raise LLMError(f"llama.cpp generation failed: {exc}") from exc

    def shutdown(self) -> None:
        """Unload the model and free memory."""
        if self._model is not None:
            del self._model
            self._model = None
            logger.info("llama.cpp model unloaded", path=self._model_path)

    def validate(self) -> bool:
        """Return ``True`` when the model is loaded and ready."""
        return self._model is not None

    def metadata(self) -> LLMProviderMetadata:
        """Return a snapshot of provider metadata."""
        model_name: str | None = None
        if self._model_path is not None:
            model_name = Path(self._model_path).name

        return LLMProviderMetadata(
            provider_id="llama_cpp",
            display_name="llama.cpp",
            is_local=True,
            model_id=self._model_path,
            model_name=model_name,
            is_available=self._model is not None,
        )
