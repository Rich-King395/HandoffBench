#!/usr/bin/env bash
set -euo pipefail

# Prepared commands for eight isolated experiments. Start each command in its
# own tmux window/process after the corresponding emulator and Appium service
# is ready.

RB_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ADB="$RB_ROOT/.runtime/android-sdk/platform-tools/adb"
PYTHON="$RB_ROOT/.runtime/appium-venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  echo "Missing project runtime Python: $PYTHON" >&2
  exit 2
fi

run() {
  local name="$1" agent="$2" mode="$3" device="$4" appium="$5" baseline="$6"
  exec "$PYTHON" "$RB_ROOT/scripts/run_resumebench_batch.py" \
    --all --modes "$mode" --scenario-policy first \
    --agent "$agent" --max-decisions 30 \
    --device "$device" --adb "$ADB" --appium-url "$appium" \
    --environment-baseline "$RB_ROOT/$baseline" \
    --environment-verification light \
    --output-dir "$RB_ROOT/results/${name}_177tasks_30steps_$(date -u +%Y%m%dT%H%M%SZ)"
}

# Qwen MAX
# run qwen_max_no_takeover qwen no_takeover emulator-5556 http://127.0.0.1:4725 .runtime/environment-baselines/full-worker1-v1.json
# run qwen_max_takeover qwen takeover emulator-5560 http://127.0.0.1:4729 .runtime/environment-baselines/full-worker2-v1.json

# GPT-5.6 Luna
# run gpt_luna_no_takeover openai no_takeover emulator-5564 http://127.0.0.1:4733 .runtime/environment-baselines/full-worker3-v3.json
# run gpt_luna_takeover openai takeover emulator-5566 http://127.0.0.1:4735 .runtime/environment-baselines/full-worker4-v3.json

# Claude Opus 5
# run claude_opus5_no_takeover claude no_takeover emulator-5568 http://127.0.0.1:4737 .runtime/environment-baselines/full-worker5-v1.json
# run claude_opus5_takeover claude takeover emulator-5570 http://127.0.0.1:4739 .runtime/environment-baselines/full-worker6-v1.json

# DeepSeek Flash
# run deepseek_flash_no_takeover deepseek no_takeover emulator-5572 http://127.0.0.1:4741 .runtime/environment-baselines/full-worker7-v1.json
# run deepseek_flash_takeover deepseek takeover emulator-5574 http://127.0.0.1:4743 .runtime/environment-baselines/full-worker8-v1.json
