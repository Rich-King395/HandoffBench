#!/usr/bin/env bash
# Foreground, localhost-only model service. Model requests never access Android directly.
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="$PROJECT_DIR/.runtime"
MODEL_PYTHON="${PHONEBUDDY_PYTHON:-$RUNTIME_DIR/phonebuddy-venv/bin/python}"
MODEL_DIR="${PHONEBUDDY_MODEL_DIR:-$RUNTIME_DIR/models/PhoneBuddy-4B}"
if [[ ! -x "$MODEL_PYTHON" || ! -f "$MODEL_DIR/config.json" ]]; then
  echo 'Run scripts/setup_phonebuddy.sh and scripts/download_phonebuddy.py, or configure PHONEBUDDY_PYTHON and PHONEBUDDY_MODEL_DIR.' >&2
  exit 2
fi
if [[ -n "${PHONEBUDDY_PYTHONPATH:-}" ]]; then
  export PYTHONPATH="$PHONEBUDDY_PYTHONPATH${PYTHONPATH:+:$PYTHONPATH}"
fi
export CUDA_VISIBLE_DEVICES="${PHONEBUDDY_GPU:-0}"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-8}"
mkdir -p "$RUNTIME_DIR/logs" "$RUNTIME_DIR/phonebuddy-cache"
export HF_HOME="$RUNTIME_DIR/phonebuddy-cache/huggingface"
export TORCH_HOME="$RUNTIME_DIR/phonebuddy-cache/torch"
export TRITON_CACHE_DIR="$RUNTIME_DIR/phonebuddy-cache/triton"
export CUDA_CACHE_PATH="$RUNTIME_DIR/phonebuddy-cache/cuda"
exec > >(tee -a "$RUNTIME_DIR/logs/phonebuddy.log") 2>&1
exec "$MODEL_PYTHON" "$PROJECT_DIR/scripts/serve_phonebuddy.py" \
  --model-path "$MODEL_DIR" --served-model-name "${PHONEBUDDY_MODEL:-PhoneBuddy-4B}" \
  --port "${PHONEBUDDY_PORT:-8001}" \
  --max-input-tokens "${PHONEBUDDY_MAX_INPUT_TOKENS:-32768}" \
  --max-output-tokens "${PHONEBUDDY_MAX_OUTPUT_TOKENS:-8192}"
