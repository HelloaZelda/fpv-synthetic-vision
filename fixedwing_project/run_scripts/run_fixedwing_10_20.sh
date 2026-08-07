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
  --size-min-pct 10 \
  --size-max-pct 20 \
  --label "10-20%" \
  --platform-zh "固定翼"
