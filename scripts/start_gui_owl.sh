#!/usr/bin/env bash
# Foreground localhost service. Never replaces another process or modifies packages.
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export GUI_OWL_VARIANT="${GUI_OWL_VARIANT:-4b}"
GUI_OWL_VARIANT="${GUI_OWL_VARIANT,,}"
case "$GUI_OWL_VARIANT" in
  2b|4b|8b) MODEL_NAME="GUI-Owl-1.5-${GUI_OWL_VARIANT^^}-Instruct" ;;
  *) echo 'GUI_OWL_VARIANT must be one of 2b, 4b, 8b' >&2; exit 2 ;;
esac
export GUI_OWL_SERVED_MODEL_NAME="${GUI_OWL_SERVED_MODEL_NAME:-$MODEL_NAME}"
case "$GUI_OWL_SERVED_MODEL_NAME" in
  GUI-Owl-1.5-2B-Instruct|GUI-Owl-1.5-4B-Instruct|GUI-Owl-1.5-8B-Instruct)
    if [[ "$GUI_OWL_SERVED_MODEL_NAME" != "$MODEL_NAME" ]]; then
      echo 'GUI_OWL_SERVED_MODEL_NAME identifies a different variant' >&2
      exit 2
    fi ;;
esac
export GUI_OWL_RUNTIME_DIR="${GUI_OWL_RUNTIME_DIR:-$PROJECT_DIR/.runtime}"
export GUI_OWL_MODEL_DIR="${GUI_OWL_MODEL_DIR:-$GUI_OWL_RUNTIME_DIR/models/$MODEL_NAME}"
MODEL_PYTHON="${GUI_OWL_PYTHON:-$GUI_OWL_RUNTIME_DIR/gui-owl-venv/bin/python}"
if [[ ! -x "$MODEL_PYTHON" || ! -f "$GUI_OWL_MODEL_DIR/resumebench-model-manifest.json" ]]; then
  echo 'Run scripts/setup_gui_owl.sh and scripts/download_gui_owl.py first; use GUI_OWL_PYTHON to reuse a compatible environment read-only.' >&2
  exit 2
fi
export GUI_OWL_PORT="${GUI_OWL_PORT:-8002}"
export GUI_OWL_GPU="${GUI_OWL_GPU:-0}"
export GUI_OWL_GPU_MEMORY_UTILIZATION="${GUI_OWL_GPU_MEMORY_UTILIZATION:-0.45}"
export GUI_OWL_MAX_MODEL_LEN="${GUI_OWL_MAX_MODEL_LEN:-16384}"
export GUI_OWL_MAX_PIXELS="${GUI_OWL_MAX_PIXELS:-1572864}"
export CUDA_VISIBLE_DEVICES="$GUI_OWL_GPU"
export HF_HUB_OFFLINE=1
export HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
export PYTHONDONTWRITEBYTECODE=1
export VLLM_CACHE_ROOT="$GUI_OWL_RUNTIME_DIR/gui-owl-cache"
export TORCHINDUCTOR_CACHE_DIR="$GUI_OWL_RUNTIME_DIR/gui-owl-cache/torchinductor"
export TRITON_CACHE_DIR="$GUI_OWL_RUNTIME_DIR/gui-owl-cache/triton"
export HF_HOME="$GUI_OWL_RUNTIME_DIR/gui-owl-cache/huggingface"
export VLLM_NO_USAGE_STATS=1
export GUI_OWL_SERVER_PID="$$"
export GUI_OWL_SERVER_SCRIPT="$PROJECT_DIR/scripts/start_gui_owl.sh"
mkdir -p "$GUI_OWL_RUNTIME_DIR/logs" "$VLLM_CACHE_ROOT"
exec > >(tee -a "$GUI_OWL_RUNTIME_DIR/logs/gui-owl.log") 2>&1
"$MODEL_PYTHON" "$PROJECT_DIR/scripts/download_gui_owl.py" --variant "$GUI_OWL_VARIANT" --directory "$GUI_OWL_MODEL_DIR" --verify-only
# Record the local resource limits separately from the official published profile.
"$MODEL_PYTHON" - <<'PY'
from datetime import datetime, timezone
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import socket
import sys
port = int(os.environ["GUI_OWL_PORT"])
if not 1 <= port <= 65535:
    raise SystemExit("GUI_OWL_PORT must be between 1 and 65535")
with socket.socket() as probe:
    probe.settimeout(2)
    if probe.connect_ex(("127.0.0.1", port)) == 0:
        raise SystemExit(f"Port {port} is already occupied; existing services are left running")
pixels = int(os.environ["GUI_OWL_MAX_PIXELS"])
context = int(os.environ["GUI_OWL_MAX_MODEL_LEN"])
utilization = float(os.environ["GUI_OWL_GPU_MEMORY_UTILIZATION"])
if pixels < 65536 or not 1 <= context <= 32768 or not 0 < utilization < 1:
    raise SystemExit("Invalid pixel, context, or GPU memory limits")
manifest = json.loads((Path(os.environ["GUI_OWL_MODEL_DIR"]) / "resumebench-model-manifest.json").read_text())
profile = {
    "launch_requested_at": datetime.now(timezone.utc).isoformat(), "pid": int(os.environ["GUI_OWL_SERVER_PID"]),
    "host": "127.0.0.1", "port": port, "gpu": os.environ["GUI_OWL_GPU"],
    "python": sys.executable, "serving_script": os.environ["GUI_OWL_SERVER_SCRIPT"],
    "model_directory": os.environ["GUI_OWL_MODEL_DIR"],
    "model_id": manifest["repo_id"], "revision": manifest["revision"],
    "variant": os.environ["GUI_OWL_VARIANT"], "served_model_name": os.environ["GUI_OWL_SERVED_MODEL_NAME"],
    "packages": {name: metadata.version(name) for name in ("vllm", "transformers", "torch", "huggingface-hub")},
    "official_profile": {"source": f"https://huggingface.co/{manifest['repo_id']}/blob/{manifest['revision']}/README.md",
                         "max_model_len": 32768, "max_images": 5,
                         "processor_size": {"longest_edge": 3072000, "shortest_edge": 65536}},
    "local_profile": {"max_model_len": context, "max_num_seqs": 1, "max_images": 5,
                      "gpu_memory_utilization": utilization, "dtype": "bfloat16", "enforce_eager": True,
                      "processor_size": {"longest_edge": pixels, "shortest_edge": 65536},
                      "generation_config": "auto (pinned model generation_config.json)"},
    "profile_note": "Context and pixel budgets are conservative local overrides, not the published benchmark profile.",
}
path = Path(os.environ["GUI_OWL_RUNTIME_DIR"]) / "gui-owl-service.json"
path.write_text(json.dumps(profile, indent=2) + "\n")
print(json.dumps(profile, indent=2), flush=True)
PY
PIXEL_ARGS="$("$MODEL_PYTHON" -c 'import json, os; print(json.dumps({"size": {"longest_edge": int(os.environ["GUI_OWL_MAX_PIXELS"]), "shortest_edge": 65536}}))')"
exec "$MODEL_PYTHON" -m vllm.entrypoints.openai.api_server \
  --host 127.0.0.1 --port "$GUI_OWL_PORT" \
  --model "$GUI_OWL_MODEL_DIR" --served-model-name "$GUI_OWL_SERVED_MODEL_NAME" \
  --dtype bfloat16 --tensor-parallel-size 1 --generation-config auto \
  --gpu-memory-utilization "$GUI_OWL_GPU_MEMORY_UTILIZATION" \
  --max-model-len "$GUI_OWL_MAX_MODEL_LEN" \
  --max-num-seqs 1 --limit-mm-per-prompt '{"image":5,"video":0}' \
  --mm-processor-kwargs "$PIXEL_ARGS" \
  --enforce-eager --disable-log-requests
