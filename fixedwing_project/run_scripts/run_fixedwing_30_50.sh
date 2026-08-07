#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BLENDER_BIN="${BLENDER_BIN:-${HOME}/bin/blender5}"
if [[ ! -x "${BLENDER_BIN}" ]]; then
  BLENDER_BIN="$(command -v blender)"
fi

python3 "${ROOT_DIR}/batch_render_remote_drone.py" \
  --blender "${BLENDER_BIN}" \
  --start 1 \
  --count 100 \
  --size-min-pct 30 \
  --size-max-pct 50 \
  --label "30-50%" \
  --platform-zh "固定翼"
