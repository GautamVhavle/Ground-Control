#!/usr/bin/env bash
# Creates or updates the isolated Phonon development venv (.venv-phonon) on macOS.
# Python 3.12 venv with torch, MLX, fermion-research and the backend installed editable
# (--no-deps). MLX is Fermion's fast Apple Silicon speech runtime. Idempotent. Never touches .venv.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
VENV_DIR="$ROOT/.venv-phonon"
PYTHON="$VENV_DIR/bin/python"
FERMION_SPEC="fermion-research==0.3.36"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv not found. Install it from https://docs.astral.sh/uv/ and retry." >&2
  exit 1
fi

if [[ ! -x "$PYTHON" ]]; then
  uv venv --python 3.12 --managed-python "$VENV_DIR"
fi

uv pip install --python "$PYTHON" \
  torch "$FERMION_SPEC" numpy loguru psutil pytest pytest-asyncio pyinstaller \
  mlx mlx-audio mlx-lm soundfile scipy zstandard

if ! "$PYTHON" -c "import importlib.metadata as m, json, sys; d = m.distribution('groundcontrol'); sys.exit(0 if json.loads(d.read_text('direct_url.json') or '{}').get('dir_info', {}).get('editable') else 1)" 2>/dev/null; then
  uv pip install --python "$PYTHON" --no-deps -e "$ROOT/backend"
fi

"$PYTHON" -c "import torch, fermion; from fermion._speech import gate; print('Phonon venv ready:', torch.__version__, 'fermion', fermion.__version__, 'mlx', gate.available())"
