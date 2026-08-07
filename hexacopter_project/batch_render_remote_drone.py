#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BUILD_SCRIPT = ROOT / "build_remote_drone_reference.py"
COMPOSE_SCRIPT = ROOT / "compose_remote_drone_reference.py"
DEFAULT_GLB = ROOT / "assets" / "models" / "hexacopter_candidate.glb"
DEFAULT_LAYER_ROOT = ROOT / "remote_hexacopter_reference_batch"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--blender", required=True, help="Path to blender executable.")
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--size-min-pct", type=float, required=True)
    parser.add_argument("--size-max-pct", type=float, required=True)
    parser.add_argument("--label", required=True, help="Output label, e.g. 1-3% or 10-20%.")
    parser.add_argument("--glb-model", type=str, default=str(DEFAULT_GLB))
    parser.add_argument("--platform-zh", default="六旋翼")
    parser.add_argument("--layer-dir", type=str, default="")
    parser.add_argument("--out-dir", type=str, default="")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    layer_dir = Path(args.layer_dir) if args.layer_dir else DEFAULT_LAYER_ROOT / f"layers_{args.label.replace('%', 'pct')}"
    out_dir = Path(args.out_dir) if args.out_dir else DEFAULT_LAYER_ROOT / f"named_{args.label.replace('%', 'pct')}"

    blender_path = Path(args.blender)
    if not blender_path.exists():
        raise FileNotFoundError(f"blender not found: {blender_path}")

    for index in range(args.start, args.start + args.count):
        cmd = [
            str(blender_path),
            "-b",
            "--python",
            str(BUILD_SCRIPT),
            "--",
            "--index",
            str(index),
            "--size-min-pct",
            str(args.size_min_pct),
            "--size-max-pct",
            str(args.size_max_pct),
            "--layer-dir",
            str(layer_dir),
            "--glb-model",
            str(args.glb_model),
        ]
        print("render", index, flush=True)
        subprocess.run(cmd, check=True)

    compose_cmd = [
        sys.executable,
        str(COMPOSE_SCRIPT),
        "--start",
        str(args.start),
        "--count",
        str(args.count),
        "--layer-dir",
        str(layer_dir),
        "--out-dir",
        str(out_dir),
        "--label",
        args.label,
        "--platform-zh",
        args.platform_zh,
    ]
    subprocess.run(compose_cmd, check=True)
    print(f"layer_dir={layer_dir}")
    print(f"out_dir={out_dir}")


if __name__ == "__main__":
    main()
