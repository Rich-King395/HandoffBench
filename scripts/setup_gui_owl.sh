#!/usr/bin/env bash
# Build a dedicated environment, or validate an explicitly selected environment read-only.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="${GUI_OWL_RUNTIME_DIR:-$PROJECT_DIR/.runtime}"
if [[ -n "${GUI_OWL_PYTHON:-}" ]]; then
  MODEL_PYTHON="$GUI_OWL_PYTHON"
else
  BASE_PYTHON="${RESUMEBENCH_PYTHON:-$(command -v python3 || command -v python)}"
  "$BASE_PYTHON" -c 'import sys; assert (3, 10) <= sys.version_info < (3, 13), "Use Python 3.10-3.12 for the pinned vLLM runtime"'
  MODEL_PYTHON="$RUNTIME_DIR/gui-owl-venv/bin/python"
  if [[ ! -x "$MODEL_PYTHON" ]]; then
    "$BASE_PYTHON" -m venv "$RUNTIME_DIR/gui-owl-venv"
  fi
  "$MODEL_PYTHON" -m pip install \
    vllm==0.11.0 transformers==4.57.3 huggingface-hub==0.35.3 \
    torch==2.8.0 torchaudio==2.8.0 torchvision==0.23.0
fi
# GUI_OWL_PYTHON is deliberately never installed into or upgraded.
"$MODEL_PYTHON" - <<'PY'
import importlib.metadata as metadata
import json
import sys
assert (3, 10) <= sys.version_info < (3, 13), "Use Python 3.10-3.12"
pins = {"vllm": "0.11.0", "transformers": "4.57.3", "huggingface-hub": "0.35.3",
        "torch": "2.8.0", "torchaudio": "2.8.0", "torchvision": "0.23.0"}
versions = {name: metadata.version(name) for name in pins}
for name, expected in pins.items():
    if versions[name].split("+")[0] != expected:
        raise SystemExit(f"Incompatible {name}: expected {expected}, found {versions[name]}")
print(json.dumps({"python": sys.executable, "packages": versions}, indent=2))
PY
mkdir -p "$RUNTIME_DIR"
"$MODEL_PYTHON" -m pip freeze > "$RUNTIME_DIR/gui-owl-python.lock.txt"
printf 'Download: GUI_OWL_RUNTIME_DIR=%q %q %q\n' "$RUNTIME_DIR" "$MODEL_PYTHON" "$PROJECT_DIR/scripts/download_gui_owl.py"
printf 'Serve: GUI_OWL_RUNTIME_DIR=%q GUI_OWL_PYTHON=%q %q\n' "$RUNTIME_DIR" "$MODEL_PYTHON" "$PROJECT_DIR/scripts/start_gui_owl.sh"
