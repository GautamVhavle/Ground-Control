"""Guardrails that keep model weights out of the installer and app bundle."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MODEL_NAMES = (
    "_bundled_models",
    "model.fermion",
    "model.safetensors",
    ".gguf",
    "model_q8f16.onnx",
    "voices-v1.0.bin",
    ".tzf",
    ".tpar",
    "tinylid.bin",
    "silero_vad.onnx",
)


def test_tauri_resource_lists_exclude_model_weights() -> None:
    for name in ("tauri.conf.json", "tauri.macos.conf.json"):
        config = json.loads((ROOT / "apps" / "desktop" / "src-tauri" / name).read_text())
        serialized = json.dumps(config.get("bundle", {}).get("resources", [])).lower()
        for model_name in MODEL_NAMES:
            assert model_name not in serialized


def test_pyinstaller_specs_do_not_collect_model_weights() -> None:
    for name in (
        "ground-control-backend.spec",
        "ground-control-phonon-worker.spec",
        "ground-control-tinyasr-worker.spec",
        "ground-control-voice-worker.spec",
    ):
        spec = (ROOT / "backend" / name).read_text()
        for model_name in MODEL_NAMES:
            assert model_name not in spec


def test_macos_bundle_script_rejects_model_weights() -> None:
    script = (ROOT / "scripts" / "macos" / "build-app.sh").read_text()
    assert "Verifying the installer contains no bundled model weights" in script
    assert "Model weight found in bundle inputs" in script
