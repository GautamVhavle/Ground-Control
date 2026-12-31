"""On-device transcript corrections powered by a small local GGUF model."""

from __future__ import annotations

from groundcontrol.corrections._apple import (
    AppleFoundationCorrectionService,
    AppleFoundationStatus,
    get_apple_foundation_status,
)
from groundcontrol.corrections._prompts import (
    GENERAL_LLM_MODE_IDS,
    SYSTEM_PROMPT,
    build_cloud_messages,
    build_messages,
    build_translation_prompt,
    cloud_output_budget,
    cloud_timeout_budget,
    sanitize_output,
    sanitize_output_with_reason,
)
from groundcontrol.corrections._service import (
    CorrectionRuntime,
    LocalCorrectionService,
    MlxCorrectionService,
    get_correction_runtime,
    reset_correction_runtime,
    set_correction_runtime,
)
from groundcontrol.corrections._types import CorrectionProvider

__all__ = [
    "GENERAL_LLM_MODE_IDS",
    "SYSTEM_PROMPT",
    "AppleFoundationCorrectionService",
    "AppleFoundationStatus",
    "CorrectionProvider",
    "CorrectionRuntime",
    "LocalCorrectionService",
    "MlxCorrectionService",
    "build_cloud_messages",
    "build_messages",
    "build_translation_prompt",
    "cloud_output_budget",
    "cloud_timeout_budget",
    "get_apple_foundation_status",
    "get_correction_runtime",
    "reset_correction_runtime",
    "sanitize_output",
    "sanitize_output_with_reason",
    "set_correction_runtime",
]
