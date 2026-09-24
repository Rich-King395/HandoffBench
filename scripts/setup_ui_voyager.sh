#!/usr/bin/env bash
# Isolated vLLM environment using unified dependencies; leaves Appium/conda environments intact.
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="$PROJECT_DIR/.runtime"
BASE_PYTHON="${RESUMEBENCH_PYTHON:-$(command -v python || command -v python3)}"
"$BASE_PYTHON" -c 'import sys; assert (3, 10) <= sys.version_info < (3, 13), "Use Python 3.10-3.12 for this pinned vLLM runtime"'
if [[ ! -x "$RUNTIME_DIR/ui-voyager-venv/bin/python" ]]; then
  "$BASE_PYTHON" -m venv "$RUNTIME_DIR/ui-voyager-venv"
fi
MODEL_PYTHON="$RUNTIME_DIR/ui-voyager-venv/bin/python"
"$MODEL_PYTHON" -m pip install uv==0.12.17
"$RUNTIME_DIR/ui-voyager-venv/bin/uv" pip install --python "$MODEL_PYTHON" -r "$PROJECT_DIR/requirements.txt"
"$MODEL_PYTHON" -m pip check
"$MODEL_PYTHON" -m pip freeze > "$RUNTIME_DIR/ui-voyager-python.lock.txt"
printf 'Download weights: %s scripts/download_ui_voyager.py\n' "$MODEL_PYTHON"
printf 'Start inference server: %s/scripts/start_ui_voyager.sh\n' "$PROJECT_DIR"
