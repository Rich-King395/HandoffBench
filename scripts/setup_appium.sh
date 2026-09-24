#!/usr/bin/env bash
# Linux x86_64 project-local Appium environment. Does not start a device session.
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="$PROJECT_DIR/.runtime"
NODE_VERSION="22.23.2"
NODE_SHA256="d60acfe00a2932254bb0ad20e01b0d74397a0875595de719654b214f4b03f307"
APPIUM_VERSION="3.7.0"
UIA2_VERSION="8.7.0"
BUILD_TOOLS_SHA1="2cfaa0bbb2336e9ec18ed3ecea84fa2e2af607bc"
if [[ "$(uname -s)" != Linux || "$(uname -m)" != x86_64 ]]; then
  echo 'This bootstrap supports Linux x86_64 only.' >&2
  exit 2
fi
BASE_PYTHON="${RESUMEBENCH_PYTHON:-$(command -v python || command -v python3)}"
# Reuse this checkout's SDK overlay when present; otherwise use the standard
# Linux SDK location. A fresh clone must not depend on a sibling research repo.
SDK_DEFAULT="$PROJECT_DIR/.runtime/android-sdk"
if [[ ! -x "$SDK_DEFAULT/platform-tools/adb" ]]; then
  SDK_DEFAULT="$HOME/Android/Sdk"
fi
SDK_SOURCE="${RESUMEBENCH_ANDROID_SDK:-${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$SDK_DEFAULT}}}"
if [[ ! -x "$SDK_SOURCE/platform-tools/adb" ]]; then
  echo 'Set RESUMEBENCH_ANDROID_SDK to an existing Android SDK containing platform-tools/adb.' >&2
  exit 2
fi
"$BASE_PYTHON" -c 'import sys; assert (3, 10) <= sys.version_info < (3, 13), "Use Python 3.10-3.12 for the unified requirements including vLLM"'
mkdir -p "$RUNTIME_DIR/downloads" "$RUNTIME_DIR/appium-server" "$RUNTIME_DIR/appium-home"
NODE_ARCHIVE="node-v$NODE_VERSION-linux-x64.tar.xz"
if [[ ! -f "$RUNTIME_DIR/downloads/$NODE_ARCHIVE" ]]; then
  curl --fail --location --retry 3 --output "$RUNTIME_DIR/downloads/$NODE_ARCHIVE" "https://nodejs.org/dist/v$NODE_VERSION/$NODE_ARCHIVE"
fi
printf '%s  %s\n' "$NODE_SHA256" "$RUNTIME_DIR/downloads/$NODE_ARCHIVE" | sha256sum --check --status
if [[ ! -x "$RUNTIME_DIR/node-v$NODE_VERSION-linux-x64/bin/node" ]]; then
  tar -xJf "$RUNTIME_DIR/downloads/$NODE_ARCHIVE" -C "$RUNTIME_DIR"
fi
export PATH="$RUNTIME_DIR/node-v$NODE_VERSION-linux-x64/bin:$PATH"
export APPIUM_HOME="$RUNTIME_DIR/appium-home"
"$BASE_PYTHON" - "$RUNTIME_DIR/appium-server/package.json" "$APPIUM_VERSION" <<'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
expected = {'name': 'resumebench-appium-runtime', 'private': True, 'version': '1.0.0', 'dependencies': {'appium': sys.argv[2]}}
if not p.exists() or json.loads(p.read_text()) != expected:
    p.write_text(json.dumps(expected, indent=2) + '\n')
PY
npm install --prefix "$RUNTIME_DIR/appium-server" --no-audit --no-fund
APPIUM_BIN="$RUNTIME_DIR/appium-server/node_modules/.bin/appium"
if ! "$APPIUM_BIN" driver list --installed --json 2>/dev/null | "$BASE_PYTHON" -c 'import json,sys; d=json.load(sys.stdin); sys.exit(d.get("uiautomator2", {}).get("version") != sys.argv[1])' "$UIA2_VERSION"; then
  "$APPIUM_BIN" driver install "uiautomator2@$UIA2_VERSION"
fi
if [[ ! -f "$RUNTIME_DIR/downloads/build-tools_r35_linux.zip" ]]; then
  curl --fail --location --retry 3 --output "$RUNTIME_DIR/downloads/build-tools_r35_linux.zip" https://dl.google.com/android/repository/build-tools_r35_linux.zip
fi
printf '%s  %s\n' "$BUILD_TOOLS_SHA1" "$RUNTIME_DIR/downloads/build-tools_r35_linux.zip" | sha1sum --check --status
"$BASE_PYTHON" - "$SDK_SOURCE" "$RUNTIME_DIR" <<'PY'
import pathlib, shutil, sys, zipfile
source = pathlib.Path(sys.argv[1]).resolve()
runtime = pathlib.Path(sys.argv[2])
overlay = runtime / 'android-sdk'
overlay.mkdir(exist_ok=True)
for name in ('platform-tools', 'emulator', 'cmdline-tools', 'licenses', 'system-images', 'platforms'):
    target = overlay / name
    if (source / name).exists() and not target.exists() and not target.is_symlink():
        target.symlink_to(source / name, target_is_directory=True)
tools = overlay / 'build-tools' / '35.0.0'
if not (tools / 'aapt').exists():
    staging = runtime / 'build-tools-extract'
    staging.mkdir(exist_ok=True)
    with zipfile.ZipFile(runtime / 'downloads' / 'build-tools_r35_linux.zip') as archive:
        for member in archive.infolist():
            destination = (staging / member.filename).resolve()
            if not destination.is_relative_to(staging.resolve()):
                raise ValueError('Unsafe SDK archive path')
            archive.extract(member, staging)
            mode = member.external_attr >> 16
            if mode:
                destination.chmod(mode & 0o777)
    tools.parent.mkdir(exist_ok=True)
    shutil.move(str(staging / 'android-15'), tools)
    staging.rmdir()
PY
if [[ ! -x "$RUNTIME_DIR/appium-venv/bin/python" ]]; then
  "$BASE_PYTHON" -m venv "$RUNTIME_DIR/appium-venv"
fi
"$RUNTIME_DIR/appium-venv/bin/python" -m pip install -r "$PROJECT_DIR/requirements.txt"
"$RUNTIME_DIR/appium-venv/bin/python" -m pip freeze --local > "$RUNTIME_DIR/appium-python.lock.txt"
printf '\nInstalled Appium %s / UiAutomator2 %s.\n' "$APPIUM_VERSION" "$UIA2_VERSION"
printf 'Start server: %s/scripts/start_appium.sh\n' "$PROJECT_DIR"
printf 'Run ResumeBench: %s/.runtime/appium-venv/bin/python main.py ...\n' "$PROJECT_DIR"
