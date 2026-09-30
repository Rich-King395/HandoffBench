#!/usr/bin/env bash
# Start an existing independent AVD in the foreground; never reset its data.
set -euo pipefail
if (( $# < 2 || $# > 3 )) || [[ "${3:-}" != "" && "${3:-}" != '--disable-vulkan' ]]; then
  echo 'Usage: scripts/start_resumebench_emulator.sh AVD_NAME EVEN_PORT [--disable-vulkan]' >&2
  exit 2
fi
AVD_NAME="$1"
EMULATOR_PORT="$2"
if [[ ! "$AVD_NAME" =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]*$ ]]; then
  echo 'AVD_NAME must be a name, not a path, using letters, digits, underscores, dots or hyphens.' >&2
  exit 2
fi
if [[ ! "$EMULATOR_PORT" =~ ^[1-9][0-9]{3,4}$ ]] || (( EMULATOR_PORT < 5554 || EMULATOR_PORT > 5682 || EMULATOR_PORT % 2 )); then
  echo 'EVEN_PORT must be an even emulator console port between 5554 and 5682.' >&2
  exit 2
fi
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="$PROJECT_DIR/.runtime"
export ANDROID_AVD_HOME="${RESUMEBENCH_AVD_HOME:-$RUNTIME_DIR/avd}"
export ANDROID_HOME="${RESUMEBENCH_ANDROID_HOME:-$RUNTIME_DIR/android-sdk}"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
AVD_DIR="$ANDROID_AVD_HOME/$AVD_NAME.avd"
AVD_INI="$ANDROID_AVD_HOME/$AVD_NAME.ini"
EMULATOR_BIN="$ANDROID_HOME/emulator/emulator"
ADB_BIN="$ANDROID_HOME/platform-tools/adb"
if [[ ! -x "$EMULATOR_BIN" || ! -x "$ADB_BIN" ]]; then
  echo 'Android runtime is incomplete: emulator and platform-tools/adb must be executable.' >&2
  exit 2
fi
if [[ ! -f "$AVD_DIR/config.ini" || ! -f "$AVD_INI" || ! -w "$AVD_DIR" || ! -w "$AVD_DIR/config.ini" ]]; then
  echo "The existing writable AVD is missing or incomplete: $AVD_DIR" >&2
  exit 2
fi
AVD_CONFIG_ID="$(sed -n 's/^AvdId=//p' "$AVD_DIR/config.ini")"
AVD_REGISTERED_PATH="$(sed -n 's/^path=//p' "$AVD_INI")"
if [[ "$AVD_CONFIG_ID" != "$AVD_NAME" || -z "$AVD_REGISTERED_PATH" ]] || \
    [[ "$(readlink -f -- "$AVD_REGISTERED_PATH")" != "$(readlink -f -- "$AVD_DIR")" ]]; then
  echo 'AVD_NAME, config.ini AvdId and the registered .ini path must identify the same AVD.' >&2
  exit 2
fi
CONNECTED_DEVICES="$("$ADB_BIN" devices)"
if awk -v serial="emulator-$EMULATOR_PORT" '$1 == serial { found = 1 } END { exit !found }' <<< "$CONNECTED_DEVICES"; then
  echo "emulator-$EMULATOR_PORT is already registered with adb; choose an unused device port." >&2
  exit 2
fi
EMULATOR_EXTRA_ARGS=()
# Catalog clones preserve their existing renderer flags. Online baselines also
# disable Vulkan, which otherwise prevents reliable save/load on this build.
if [[ "${3:-}" == '--disable-vulkan' ]]; then
  EMULATOR_EXTRA_ARGS+=(-feature -Vulkan)
fi
mkdir -p "$RUNTIME_DIR/logs"
EMULATOR_LOG_FILE="$RUNTIME_DIR/logs/emulator-$AVD_NAME-$EMULATOR_PORT.log"
printf 'Starting %s as emulator-%s; log: %s\n' "$AVD_NAME" "$EMULATOR_PORT" "$EMULATOR_LOG_FILE" >&2
# Baseline loading belongs to the trial runner, never automatic Quick Boot.
exec "$EMULATOR_BIN" -avd "$AVD_NAME" -port "$EMULATOR_PORT" \
  -no-window -no-audio -gpu lavapipe -memory 2048 -cores 4 \
  -no-boot-anim -no-snapshot-load -no-snapshot-save \
  "${EMULATOR_EXTRA_ARGS[@]}" >>"$EMULATOR_LOG_FILE" 2>&1
