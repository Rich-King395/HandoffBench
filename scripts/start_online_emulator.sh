#!/usr/bin/env bash
# Start the already-created online-task AVD; no data reset or baseline creation.
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export ANDROID_AVD_HOME="$PROJECT_DIR/.runtime/avd"
export ANDROID_HOME="$PROJECT_DIR/.runtime/android-sdk"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
AVD_NAME=ResumeBench_Online_API31
if [[ ! -f "$ANDROID_AVD_HOME/$AVD_NAME.avd/config.ini" || ! -x "$ANDROID_HOME/emulator/emulator" ]]; then
  echo 'The calibrated online AVD is missing. See resumebench/docs/guides/ENVIRONMENT_RESET.md.' >&2
  exit 2
fi
# Vulkan-based applications prevent reliable save/load on this emulator build.
# Baseline loading belongs to the trial runner, never automatic Quick Boot.
exec "$ANDROID_HOME/emulator/emulator" -avd "$AVD_NAME" -port 5558 \
  -no-window -no-audio -gpu lavapipe -memory 2048 -cores 4 \
  -no-boot-anim -no-snapshot-load -no-snapshot-save -feature -Vulkan
