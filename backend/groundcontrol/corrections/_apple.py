"""Optional Apple Foundation Models helper for on-device Mac polish."""

from __future__ import annotations

import json
import os
import platform
import selectors
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Final

from loguru import logger

from groundcontrol.corrections._prompts import (
    build_messages,
    fast_default_polish,
    resolve_spoken_corrections,
    sanitize_output,
)

_STATUS_TIMEOUT_S: Final = 2.0
_REQUEST_TIMEOUT_S: Final = 1.25
# Startup must never let a throttled on-device model monopolize CPU for the full
# 20 second first-load window. If it is not responsive within this budget, Qwen
# handles dictation and Apple retries after the cooldown.
_WARMUP_TIMEOUT_S: Final = 3.0
_SLOW_COOLDOWN_S: Final = 120.0
_APPLE_MODEL_ID: Final = "apple-foundation-models"
_APPLE_MODEL_NAME: Final = "Apple Foundation Models"


@dataclass(frozen=True)
class AppleFoundationStatus:
    """Availability reported by the native FoundationModels helper."""

    platform_supported: bool
    os_supported: bool
    framework_available: bool
    model_available: bool
    reason: str
    recommended_fallback: str = "Qwen2.5 0.5B Instruct"

    @property
    def available(self) -> bool:
        return self.model_available

    def as_dict(self) -> dict[str, bool | str]:
        return asdict(self)


def resolve_apple_polish_helper() -> Path | None:
    """Return the bundled or development Apple polish helper when present."""
    override = os.environ.get("GROUNDCONTROL_APPLE_POLISH_BIN")
    if override:
        candidate = Path(override)
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate

    if getattr(sys, "frozen", False):
        candidate = (
            Path(sys.executable).resolve().parent.parent
            / "Resources"
            / "apple-polish"
            / "ground-control-apple-polish"
        )
        return candidate if candidate.is_file() and os.access(candidate, os.X_OK) else None

    repo = Path(__file__).resolve().parents[3]
    candidate = (
        repo / "apps" / "desktop" / "src-tauri" / "apple-polish" / "ground-control-apple-polish"
    )
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return candidate
    installed = shutil.which("ground-control-apple-polish")
    return Path(installed) if installed else None


def _macos_major_version() -> int | None:
    if sys.platform != "darwin":
        return None
    value = platform.mac_ver()[0]
    if not value:
        return None
    try:
        return int(value.split(".", 1)[0])
    except ValueError:
        return None


def unavailable_status(reason: str) -> AppleFoundationStatus:
    """Build a status object for an environment without a usable helper."""
    major = _macos_major_version()
    platform_supported = sys.platform == "darwin"
    os_supported = platform_supported and major is not None and major >= 26
    if not platform_supported:
        reason = "not_macos"
    elif not os_supported:
        reason = "os_too_old"
    return AppleFoundationStatus(
        platform_supported=platform_supported,
        os_supported=os_supported,
        framework_available=False,
        model_available=False,
        reason=reason,
    )


def _parse_status(payload: object) -> AppleFoundationStatus:
    if not isinstance(payload, dict):
        raise ValueError("status payload is not an object")
    return AppleFoundationStatus(
        platform_supported=bool(payload.get("platform_supported", False)),
        os_supported=bool(payload.get("os_supported", False)),
        framework_available=bool(payload.get("framework_available", False)),
        model_available=bool(payload.get("model_available", False)),
        reason=str(payload.get("reason") or "unavailable"),
        recommended_fallback=str(payload.get("recommended_fallback") or "Qwen2.5 0.5B Instruct"),
    )


def get_apple_foundation_status(helper: Path | None = None) -> AppleFoundationStatus:
    """Probe the native helper and return an honest eligibility result."""
    if sys.platform != "darwin":
        return unavailable_status("not_macos")
    helper = helper or resolve_apple_polish_helper()
    if helper is None or not helper.is_file():
        return unavailable_status("helper_missing")
    try:
        completed = subprocess.run(  # noqa: S603 - fixed bundled helper and constant argument
            [str(helper), "status"],
            capture_output=True,
            text=True,
            timeout=_STATUS_TIMEOUT_S,
            check=False,
        )
        if completed.returncode != 0:
            return unavailable_status("helper_failed")
        return _parse_status(json.loads(completed.stdout.strip()))
    except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError):
        return unavailable_status("helper_failed")


class AppleFoundationCorrectionService:
    """Long-lived FoundationModels helper process for optional local polish."""

    def __init__(self, helper: Path | None = None) -> None:
        self._helper = helper or resolve_apple_polish_helper()
        self._process: subprocess.Popen[str] | None = None
        self._request_id = 0
        self._ready = False
        self._slow_until = 0.0
        self._lock = threading.Lock()

    @property
    def is_ready(self) -> bool:
        # This property is polled by status endpoints on the API event loop while
        # warm_up() holds the service lock for an on-device generation. Never wait on
        # that lock here: a status poll must stay sub-millisecond even during a 20 s
        # first-load warm-up. Process and boolean reads are safe under the GIL.
        process = self._process
        return self._ready and process is not None and process.poll() is None

    @property
    def is_cooling_down(self) -> bool:
        """Whether a slow request temporarily paused this engine."""
        return time.monotonic() < self._slow_until

    def load(self) -> None:
        """Start the helper and warm the on-device model."""
        with self._lock:
            self._ensure_process_locked()
            self._ready = True

    def warm_up(self) -> None:
        """Start the helper and trigger one tiny completion so the model is ready."""
        with self._lock:
            self._ensure_process_locked()
            messages = build_messages("Hello world", mode_id="default")
            instructions = "\n".join(
                message["content"] for message in messages if message.get("role") == "system"
            )
            prompt = "\n".join(
                message["content"] for message in messages if message.get("role") != "system"
            )
            started = time.perf_counter()
            self._request_locked(
                instructions=instructions,
                prompt=prompt,
                temperature=0.0,
                max_tokens=32,
                timeout=_WARMUP_TIMEOUT_S,
            )
            self._ready = True
            logger.info(
                "Apple Foundation Models ready",
                warmup_ms=round((time.perf_counter() - started) * 1000),
            )

    def correct(
        self,
        text: str,
        *,
        mode_id: str = "default",
        mode_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> str | None:
        """Polish text with Apple Foundation Models; return None on any failure."""
        source = text.strip()
        if not source:
            return None
        prepared = fast_default_polish(source) or resolve_spoken_corrections(source)
        messages = build_messages(prepared, mode_id=mode_id, mode_prompt=mode_prompt)
        instructions = "\n".join(
            message["content"] for message in messages if message.get("role") == "system"
        )
        prompt = "\n".join(
            message["content"] for message in messages if message.get("role") != "system"
        )
        words = max(1, len(prepared.split()))
        budget = min(max_tokens, max(32, int(words * 2.0 + 24)))
        started = time.perf_counter()
        with self._lock:
            self._ensure_process_locked()
            raw = self._request_locked(
                instructions=instructions,
                prompt=prompt,
                temperature=temperature,
                max_tokens=budget,
            )
        logger.info(
            "Local correction complete (Apple Foundation Models)",
            mode=mode_id,
            latency_ms=round((time.perf_counter() - started) * 1000),
            source_chars=len(source),
            output_chars=len(raw.strip()),
        )
        return sanitize_output(raw, prepared, mode_id)

    def shutdown(self) -> None:
        """Close the helper process and release its model."""
        with self._lock:
            self._stop_process_locked()

    def _stop_process_locked(self, *, graceful: bool = True) -> None:
        process = self._process
        self._process = None
        self._ready = False
        if process is None:
            return
        try:
            if graceful and process.stdin is not None:
                process.stdin.close()
                process.wait(timeout=1.0)
            else:
                process.terminate()
                process.wait(timeout=0.2)
        except Exception:
            process.terminate()
            try:
                process.wait(timeout=0.2)
            except subprocess.TimeoutExpired:
                process.kill()

    def _ensure_process_locked(self) -> None:
        if time.monotonic() < self._slow_until:
            raise RuntimeError("Apple Foundation Models is cooling down after a slow request")
        if self._process is not None and self._process.poll() is None:
            return
        if self._helper is None or not self._helper.is_file():
            raise RuntimeError("Apple Foundation Models helper is not installed")
        status = get_apple_foundation_status(self._helper)
        if not status.model_available:
            raise RuntimeError(f"Apple Foundation Models unavailable: {status.reason}")
        self._process = subprocess.Popen(  # noqa: S603 - fixed bundled helper
            [str(self._helper)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
            start_new_session=True,
        )
        self._ready = False

    def _request_locked(
        self,
        *,
        instructions: str,
        prompt: str,
        temperature: float,
        max_tokens: int,
        timeout: float = _REQUEST_TIMEOUT_S,
    ) -> str:
        process = self._process
        if process is None or process.stdin is None or process.stdout is None:
            raise RuntimeError("Apple Foundation Models helper is not running")
        self._request_id += 1
        request_id = self._request_id
        payload = {
            "id": request_id,
            "instructions": instructions,
            "prompt": prompt,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        process.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        process.stdin.flush()

        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ)
        try:
            events = selector.select(timeout)
            if not events:
                self._stop_process_locked(graceful=False)
                self._slow_until = time.monotonic() + _SLOW_COOLDOWN_S
                raise TimeoutError("Apple Foundation Models timed out")
            line = process.stdout.readline()
        finally:
            selector.close()
        if not line:
            self._stop_process_locked(graceful=False)
            raise RuntimeError("Apple Foundation Models helper exited")
        try:
            response: Any = json.loads(line)
        except json.JSONDecodeError as exc:
            self._stop_process_locked(graceful=False)
            raise RuntimeError("Apple Foundation Models returned invalid JSON") from exc
        if not isinstance(response, dict) or response.get("id") != request_id:
            self._stop_process_locked(graceful=False)
            raise RuntimeError("Apple Foundation Models response out of sequence")
        if not response.get("ok"):
            raise RuntimeError(str(response.get("error", "generation_failed")))
        text = response.get("text")
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError("Apple Foundation Models returned empty text")
        return text


__all__ = [
    "AppleFoundationCorrectionService",
    "AppleFoundationStatus",
    "get_apple_foundation_status",
    "resolve_apple_polish_helper",
    "unavailable_status",
]
