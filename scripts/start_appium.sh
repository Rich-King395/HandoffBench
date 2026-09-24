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
APPIUM_LOG_FILE="$RUNTIME_DIR/logs/appium.log"
if [[ "${APPIUM_PORT:-4723}" != "4723" ]]; then
  APPIUM_LOG_FILE="$RUNTIME_DIR/logs/appium-${APPIUM_PORT}.log"
fi
exec "$APPIUM_BIN" --address 127.0.0.1 --port "${APPIUM_PORT:-4723}" \
  --log-timestamp --log-no-colors --log "$APPIUM_LOG_FILE" \
  "${APPIUM_EXTRA_ARGS[@]}"
