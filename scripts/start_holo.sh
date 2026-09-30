#!/usr/bin/env bash
# Foreground loopback service using the independent Holo environment.
# Never installs packages, replaces another service, or selects a device implicitly.
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
HOLO_ROOT="${HOLO_DEPLOYMENT_ROOT:-$PROJECT_DIR/../../local-models/holo3.1-4b}"
HOLO_ARGUMENTS=("$@")
# Select the matching venv even when the runtime root is supplied as a CLI option.
while (($#)); do
    case "$1" in
        --deployment-root)
            if (($# < 2)) || [[ -z "$2" || "$2" == --* ]]; then
                printf '%s\n' '--deployment-root requires a directory.' >&2
                exit 2
            fi
            HOLO_ROOT="$2"
            shift 2
            ;;
        --deployment-root=*) HOLO_ROOT="${1#*=}"; shift ;;
        *) shift ;;
    esac
done
if [[ ! -d "$HOLO_ROOT" ]]; then
    printf 'Missing Holo deployment directory: %s\n' "$HOLO_ROOT" >&2
    exit 1
fi
HOLO_ROOT="$(cd -- "$HOLO_ROOT" && pwd)"
if [[ ! -x "$HOLO_ROOT/venv/bin/python" || ! -f "$HOLO_ROOT/model-manifest.json" ]]; then
    printf '%s\n' 'Missing dedicated venv/bin/python or model-manifest.json in HOLO_DEPLOYMENT_ROOT.' >&2
    exit 1
fi
export HOLO_DEPLOYMENT_ROOT="$HOLO_ROOT"
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0}"
export PYTHONUNBUFFERED=1
export PYTHONNOUSERSITE=1
export PYTHONDONTWRITEBYTECODE=1
# Runtime sets all cache paths below this root and verifies every pinned SHA256
# before importing Torch. Use a dedicated tmux session if persistence is needed.
exec "$HOLO_ROOT/venv/bin/python" "$PROJECT_DIR/scripts/serve_holo.py" \
    "${HOLO_ARGUMENTS[@]}" --deployment-root "$HOLO_ROOT"
