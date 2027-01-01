"""Compatibility re-exports for TinyASR layout detection used by the model registry."""

from groundcontrol.tinyasr_layout import (
    TinyAsrFile,
    TinyAsrLayout,
    detect_tinyasr_layout,
    inspect_tinyasr_layout,
)

__all__ = [
    "TinyAsrFile",
    "TinyAsrLayout",
    "detect_tinyasr_layout",
    "inspect_tinyasr_layout",
]
