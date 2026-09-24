#!/usr/bin/env bash
# Foreground, localhost-only inference server; reserves only the selected GPU.
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="$PROJECT_DIR/.runtime"
MODEL_PYTHON="$RUNTIME_DIR/ui-voyager-venv/bin/python"
MODEL_DIR="${UI_VOYAGER_MODEL_DIR:-$RUNTIME_DIR/models/UI-Voyager}"
if [[ ! -x "$MODEL_PYTHON" || ! -f "$MODEL_DIR/resumebench-model-manifest.json" ]]; then
  echo 'Run scripts/setup_ui_voyager.sh and scripts/download_ui_voyager.py first.' >&2
  exit 2
fi
export CUDA_VISIBLE_DEVICES="${UI_VOYAGER_GPU:-0}"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
mkdir -p "$RUNTIME_DIR/logs" "$RUNTIME_DIR/ui-voyager-cache"
export VLLM_CACHE_ROOT="$RUNTIME_DIR/ui-voyager-cache"
exec > >(tee -a "$RUNTIME_DIR/logs/ui-voyager.log") 2>&1
"$MODEL_PYTHON" "$PROJECT_DIR/scripts/download_ui_voyager.py" --directory "$MODEL_DIR" --verify-only
exec "$MODEL_PYTHON" -m vllm.entrypoints.openai.api_server \
  --host 127.0.0.1 --port "${UI_VOYAGER_PORT:-8000}" \
  --model "$MODEL_DIR" --served-model-name UI-Voyager \
  --dtype bfloat16 --tensor-parallel-size 1 \
  --gpu-memory-utilization "${UI_VOYAGER_GPU_MEMORY_UTILIZATION:-0.45}" \
  --max-model-len "${UI_VOYAGER_MAX_MODEL_LEN:-8192}" \
  --max-num-seqs 1 --limit-mm-per-prompt '{"image":1,"video":0}' \
  --mm-processor-kwargs '{"max_pixels":2621440}' \
  --enforce-eager --disable-log-requests
