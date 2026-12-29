#!/bin/zsh
set -euo pipefail

ROOT="${0:A:h:h:h}"
cd "$ROOT"

usage() {
  cat <<'EOF'
Usage: scripts/macos/dev-check.sh <scope>

Narrow scopes for fast development:
  hotkeys       Rust hotkey state machine and parsing tests
  config        Rust overlay window configuration test
  corrections   Local correction, prompt and mode-routing tests
  clipboard     macOS clipboard, copy/paste and pipeline tests
  vad           VAD and pipeline tests
  overlay-ui    Floating indicator and menu React tests
  renderer-ui   VAD/renderer unit tests
  mlx           Isolated MLX prompt-prefix benchmark using the installed 0.5B model
  perf          Warm installed-sidecar latency smoke test
EOF
}

scope="${1:-}"
case "$scope" in
  hotkeys)
    cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml hotkeys::tests --quiet
    ;;
  config)
    cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml overlay_accepts_first_mouse_without_taking_focus --quiet
    ;;
  corrections)
    .venv/bin/python -m pytest -q \
      backend/tests/unit/test_local_corrections.py \
      backend/tests/unit/test_llm_modes.py
    ;;
  clipboard)
    .venv/bin/python -m pytest -q \
      backend/tests/unit/test_clipboard_macos.py \
      backend/tests/unit/test_system_clipboard.py \
      backend/tests/unit/test_pipeline.py -k 'clipboard or paste or restore or snapshot'
    ;;
  vad)
    .venv/bin/python -m pytest -q \
      backend/tests/unit/test_vad.py \
      backend/tests/unit/test_pipeline.py -k 'vad or silence or speech'
    ;;
  overlay-ui)
    pnpm --filter @ground-control/desktop test -- --run \
      src/test/components/OverlayIndicator.test.tsx \
      src/test/pages/OverlayMenu.test.tsx
    ;;
  renderer-ui)
    pnpm --filter @ground-control/desktop test -- --run \
      src/test/components/audio/VadMeter.test.tsx \
      src/test/components/OverlayIndicator.test.tsx
    ;;
  mlx)
    .venv-phonon/bin/python scripts/macos/benchmark-mlx-polish.py
    ;;
  perf)
    shift
    .venv/bin/python scripts/macos/perf-smoke.py "$@"
    ;;
  *)
    usage
    [[ -n "$scope" ]] && exit 2
    ;;
esac
