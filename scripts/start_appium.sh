#!/usr/bin/env bash
# Foreground server, bound to localhost. Ctrl-C stops it; no device session is opened.
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="$PROJECT_DIR/.runtime"
export PATH="$RUNTIME_DIR/node-v22.23.2-linux-x64/bin:$PATH"
export APPIUM_HOME="$RUNTIME_DIR/appium-home"
export ANDROID_HOME="${RESUMEBENCH_ANDROID_HOME:-$RUNTIME_DIR/android-sdk}"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
if [[ -z "${JAVA_HOME:-}" ]]; then
  JAVA_BIN="$(command -v javac || command -v java)"
  export JAVA_HOME="$(dirname -- "$(dirname -- "$(readlink -f -- "$JAVA_BIN")")")"
fi
APPIUM_BIN="$RUNTIME_DIR/appium-server/node_modules/.bin/appium"
if [[ ! -x "$APPIUM_BIN" || ! -x "$ANDROID_HOME/platform-tools/adb" ]]; then
  echo 'Appium runtime is incomplete; run scripts/setup_appium.sh first.' >&2
  exit 2
fi
mkdir -p "$RUNTIME_DIR/logs"
APPIUM_EXTRA_ARGS=()
# The environment snapshot backend must discover and close sessions belonging
# to its target serial before restoring. Keep this local capability opt-in.
if [[ "${APPIUM_SESSION_DISCOVERY:-0}" == "1" ]]; then
  APPIUM_EXTRA_ARGS+=(--allow-insecure '*:session_discovery')
fi
# Each parallel service can provide defaults for all of its device sessions.
# Client capabilities still take precedence over these Appium defaults.
APPIUM_DEFAULT_CAPABILITIES=()
if [[ -n "${APPIUM_SYSTEM_PORT:-}" ]]; then
  if [[ ! "$APPIUM_SYSTEM_PORT" =~ ^[1-9][0-9]{0,4}$ ]] || (( APPIUM_SYSTEM_PORT > 65535 )); then
    echo 'APPIUM_SYSTEM_PORT must be an integer between 1 and 65535.' >&2
    exit 2
  fi
  APPIUM_DEFAULT_CAPABILITIES+=("\"appium:systemPort\":$APPIUM_SYSTEM_PORT")
fi
if [[ -n "${APPIUM_DEVICE_UDID:-}" ]]; then
  if [[ ! "$APPIUM_DEVICE_UDID" =~ ^[a-zA-Z0-9][a-zA-Z0-9._:-]*$ ]]; then
    echo 'APPIUM_DEVICE_UDID must be an adb serial containing only letters, digits, dots, underscores, colons or hyphens.' >&2
    exit 2
  fi
  APPIUM_DEFAULT_CAPABILITIES+=("\"appium:udid\":\"$APPIUM_DEVICE_UDID\"")
fi
if (( ${#APPIUM_DEFAULT_CAPABILITIES[@]} )); then
  APPIUM_CAPABILITIES_JSON="$(IFS=,; printf '{%s}' "${APPIUM_DEFAULT_CAPABILITIES[*]}")"
  APPIUM_EXTRA_ARGS+=(--default-capabilities "$APPIUM_CAPABILITIES_JSON")
fi
APPIUM_LOG_FILE="$RUNTIME_DIR/logs/appium.log"
if [[ "${APPIUM_PORT:-4723}" != "4723" ]]; then
  APPIUM_LOG_FILE="$RUNTIME_DIR/logs/appium-${APPIUM_PORT}.log"
fi
exec "$APPIUM_BIN" --address 127.0.0.1 --port "${APPIUM_PORT:-4723}" \
  --log-timestamp --log-no-colors --log "$APPIUM_LOG_FILE" \
  "${APPIUM_EXTRA_ARGS[@]}"
