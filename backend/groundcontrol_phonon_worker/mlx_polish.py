"""On-device MLX language-model polish used by the Phonon worker.

The worker already bundles mlx_lm for Apple Silicon. Hosting a small quantised
Qwen model in the same process avoids adding a second runtime to the app bundle.
Built-in tone prompts prefill their shared instruction/example KV prefix once, leaving
only the transcript suffix and a short completion for warm requests.
"""

from __future__ import annotations

import copy
import time
from typing import TYPE_CHECKING, Any

from loguru import logger

if TYPE_CHECKING:
    from pathlib import Path

_TRANSCRIPT_SENTINEL = "__GROUNDCONTROL_TRANSCRIPT_7F3A__"
_MAX_PREFIX_CACHES = 8


class MlxPolisher:
    """Lazily loads one MLX chat model and generates replies for message lists."""

    def __init__(self, model_dir: Path) -> None:
        """Remember model_dir; nothing is loaded until the first generation."""
        self.model_dir = model_dir
        self._model: Any = None
        self._tokenizer: Any = None
        self._load_ms = 0
        # Shared instruction/example prefixes keep repeated cleanups and transformations
        # fast without re-prefilling the same prompt on every dictation.
        self._prefix_caches: dict[str, tuple[list[int], list[Any]]] = {}

    def _load(self) -> None:
        """Load the model and tokenizer once."""
        if self._model is not None and self._tokenizer is not None:
            return
        if not (self.model_dir / "config.json").is_file():
            raise FileNotFoundError(f"MLX polish model not found at {self.model_dir}")
        from mlx_lm import load

        started = time.perf_counter()
        model, tokenizer = load(str(self.model_dir))
        self._model = model
        self._tokenizer = tokenizer
        self._prefix_caches.clear()
        self._load_ms = round((time.perf_counter() - started) * 1000)
        logger.info("MLX polish model loaded", model_dir=str(self.model_dir), load_ms=self._load_ms)

    def _prompt(self, messages: list[dict[str, str]]) -> str:
        """Apply the model chat template, disabling Qwen3-style thinking when supported."""
        try:
            prompt = self._tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
        except Exception:
            prompt = self._tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )
        return str(prompt)

    def _encode(self, text: str) -> list[int]:
        """Tokenize exactly as ``mlx_lm.generate`` does for a prompt string."""
        try:
            return list(self._tokenizer.encode(text, add_special_tokens=True))
        except TypeError:  # pragma: no cover - older tokenizer wrappers
            return list(self._tokenizer.encode(text))

    def _static_prefix(self, messages: list[dict[str, str]]) -> str | None:
        """Return the rendered shared prompt before the final transcript.

        Built-in polish prompts end in ``Input: <transcript>\nOutput:``. Their
        instructions and one-shot example are identical across requests, so their KV
        projection can be computed once. Custom prompts without this shape use the
        normal full-prompt path unchanged.
        """
        if not messages or messages[-1].get("role") != "user":
            return None
        content = str(messages[-1].get("content", ""))
        input_at = content.rfind("Input: ")
        output_at = content.rfind("\nOutput:")
        if input_at < 0 or output_at <= input_at:
            return None
        transcript_at = input_at + len("Input: ")
        if not content[transcript_at:output_at].strip():
            return None
        prefix_content = content[:transcript_at]
        suffix_content = content[output_at:]
        probe_messages = [
            *messages[:-1],
            {**messages[-1], "content": prefix_content + _TRANSCRIPT_SENTINEL + suffix_content},
        ]
        rendered = self._prompt(probe_messages)
        marker = rendered.find(_TRANSCRIPT_SENTINEL)
        if marker < 0 or rendered.find(_TRANSCRIPT_SENTINEL, marker + 1) >= 0:
            return None
        return rendered[:marker]

    def _ensure_prefix_cache(self, prefix_text: str) -> tuple[list[int], list[Any]] | None:
        """Prefill and retain a small bounded set of static prompt prefixes."""
        cached = self._prefix_caches.get(prefix_text)
        if cached is not None:
            return cached
        token_ids = self._encode(prefix_text)
        # Keep the final boundary token out of the cache. The transcript may change how
        # that one token merges, while every preceding token remains identical.
        if len(token_ids) < 2:
            return None
        cached_ids = token_ids[:-1]
        import mlx.core as mx
        from mlx_lm.models.cache import make_prompt_cache

        cache = make_prompt_cache(self._model)
        self._model(mx.array(cached_ids)[None], cache=cache)
        mx.eval([entry.state for entry in cache])
        while len(self._prefix_caches) >= _MAX_PREFIX_CACHES:
            oldest = next(iter(self._prefix_caches))
            del self._prefix_caches[oldest]
        self._prefix_caches[prefix_text] = (cached_ids, cache)
        return cached_ids, cache

    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int = 192,
        temperature: float = 0.0,
    ) -> tuple[str, int, int]:
        """Return (text, latency_ms, load_ms) for messages."""
        self._load()
        from mlx_lm import generate
        from mlx_lm.sample_utils import greedy_sampler, make_sampler

        prompt = self._prompt(messages)
        sampler = greedy_sampler if temperature <= 0.0 else make_sampler(temp=temperature)
        prompt_input: Any = prompt
        prompt_cache: list[Any] | None = None
        prefix_text = self._static_prefix(messages)
        if prefix_text:
            try:
                prepared = self._ensure_prefix_cache(prefix_text)
                if prepared is not None:
                    cached_ids, base_cache = prepared
                    full_ids = self._encode(prompt)
                    if (
                        len(full_ids) > len(cached_ids)
                        and full_ids[: len(cached_ids)] == cached_ids
                    ):
                        prompt_input = full_ids[len(cached_ids) :]
                        prompt_cache = copy.deepcopy(base_cache)
            except Exception as exc:  # pragma: no cover - optional acceleration
                logger.debug(
                    "MLX prompt-prefix cache unavailable; using full prompt", error=str(exc)
                )
        started = time.perf_counter()
        generation_kwargs: dict[str, Any] = {
            "max_tokens": max(1, int(max_tokens)),
            "sampler": sampler,
        }
        if prompt_cache is not None:
            generation_kwargs["prompt_cache"] = prompt_cache
        text = generate(
            self._model,
            self._tokenizer,
            prompt=prompt_input,
            **generation_kwargs,
        )
        return str(text).strip(), round((time.perf_counter() - started) * 1000), self._load_ms

    def unload(self) -> None:
        """Drop model references so a different model can be loaded."""
        self._model = None
        self._tokenizer = None
        self._prefix_caches.clear()
