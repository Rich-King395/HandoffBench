#!/usr/bin/env bash
# Isolated Qwen3.5 runtime; the older UI-Voyager vLLM environment stays separate.
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
BASE_PYTHON="${RESUMEBENCH_PYTHON:-$(command -v python3 || command -v python)}"
RUNTIME_DIR="${PHONEBUDDY_VENV:-$PROJECT_DIR/.runtime/phonebuddy-venv}"
"$BASE_PYTHON" -c 'import sys; assert (3, 10) <= sys.version_info < (3, 13), "Use Python 3.10-3.12"'
if [[ ! -x "$RUNTIME_DIR/bin/python" ]]; then
  "$BASE_PYTHON" -m venv "$RUNTIME_DIR"
fi
MODEL_PYTHON="$RUNTIME_DIR/bin/python"
"$MODEL_PYTHON" -m pip install --upgrade pip
"$MODEL_PYTHON" -m pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124
"$MODEL_PYTHON" -m pip install transformers==5.15.1 accelerate==1.14.0 Pillow==12.3.0 \
  huggingface-hub==1.30.0 safetensors==0.8.0 tokenizers==0.22.2
"$MODEL_PYTHON" -m pip check
"$MODEL_PYTHON" -c 'from transformers import Qwen3_5ForConditionalGeneration, AutoProcessor; import torchvision'
"$MODEL_PYTHON" -m pip freeze > "$PROJECT_DIR/.runtime/phonebuddy-python.lock.txt"
printf 'Download model and official prompt: %s scripts/download_phonebuddy.py\n' "$MODEL_PYTHON"
printf 'Start local inference server: bash scripts/start_phonebuddy.sh\n'
