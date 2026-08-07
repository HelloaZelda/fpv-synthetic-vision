#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

sudo apt-get update
sudo apt-get install -y python3-pip python3-venv unzip

python3 -m pip install --upgrade pip
python3 -m pip install -r "${ROOT_DIR}/requirements.txt"

if [[ -z "${BLENDER_BIN:-}" ]]; then
  if [[ -x "${HOME}/bin/blender5" ]]; then
    echo "BLENDER_BIN not set, using ${HOME}/bin/blender5"
  elif command -v blender >/dev/null 2>&1; then
    echo "BLENDER_BIN not set, using $(command -v blender)"
  else
    echo "Blender not found. Export BLENDER_BIN=/path/to/blender before running render scripts."
  fi
fi

echo "Setup complete."
