#!/usr/bin/env python3
from __future__ import annotations

import argparse
import random
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parent
DEFAULT_BATCH_DIR = ROOT / "remote_fixedwing_reference_batch"
DEFAULT_OUTPUT_DIR = ROOT / "datasets" / "fixedwing_yolov8"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp"}
INDEX_RE = re.compile(r"(\d{5})")


@dataclass(frozen=True)
class Sample:
    image_path: Path
    layer_path: Path
    stem: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a YOLOv8 dataset from rendered drone images and transparent layers.")
    parser.add_argument("--batch-dir", type=Path, default=DEFAULT_BATCH_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--image-dirs",
        nargs="*",
        default=["named_1-3pct", "named_10-20pct", "named_30-50pct"],
        help="Subdirectories under batch-dir that contain final rendered images.",
    )
    parser.add_argument(
        "--layer-dirs",
        nargs="*",
        default=["layers_1-3pct", "layers_10-20pct", "layers_30-50pct"],
        help="Subdirectories under batch-dir that contain transparent drone layers.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--train-ratio", type=float, default=0.8)
    parser.add_argument("--val-ratio", type=float, default=0.1)
    parser.add_argument("--test-ratio", type=float, default=0.1)
    parser.add_argument("--class-name", default="fixedwing")
    parser.add_argument("--dataset-name", default="")
    return parser.parse_args()


def extract_index(path: Path) -> str | None:
    match = INDEX_RE.search(path.name)
    return match.group(1) if match else None


def detect_bbox(layer_path: Path) -> tuple[float, float, float, float]:
    image = Image.open(layer_path).convert("RGBA")
    width, height = image.size
    pixels = image.load()
    x_min, y_min = width, height
    x_max, y_max = -1, -1

    for y in range(height):
        for x in range(width):
            r, g, b, a = pixels[x, y]
            if max(r, g, b, a) > 2:
                x_min = min(x_min, x)
                y_min = min(y_min, y)
                x_max = max(x_max, x)
                y_max = max(y_max, y)

    if x_max < 0 or y_max < 0:
        raise RuntimeError(f"empty layer image: {layer_path}")

    box_w = x_max - x_min + 1
    box_h = y_max - y_min + 1
    x_center = (x_min + x_max + 1) / 2 / width
    y_center = (y_min + y_max + 1) / 2 / height
    w_norm = box_w / width
    h_norm = box_h / height
    return x_center, y_center, w_norm, h_norm


def collect_samples(batch_dir: Path, image_dirs: list[str], layer_dirs: list[str]) -> list[Sample]:
    samples: list[Sample] = []
    for image_subdir, layer_subdir in zip(image_dirs, layer_dirs):
        layer_map: dict[str, Path] = {}
        layer_dir = batch_dir / layer_subdir
        if layer_dir.exists():
            for path in layer_dir.iterdir():
                if not path.is_file() or path.suffix.lower() not in IMAGE_EXTS:
                    continue
                index = extract_index(path)
                if index:
                    layer_map[index] = path

        image_dir = batch_dir / image_subdir
        if not image_dir.exists():
            continue
        for path in sorted(image_dir.iterdir()):
            if not path.is_file() or path.suffix.lower() not in IMAGE_EXTS:
                continue
            index = extract_index(path)
            if not index or index not in layer_map:
                continue
            stem = f"{image_subdir}_{path.stem}"
            samples.append(Sample(image_path=path, layer_path=layer_map[index], stem=stem))

    if not samples:
        raise RuntimeError("no matched image/layer pairs found")
    return samples


def split_samples(samples: list[Sample], seed: int, train_ratio: float, val_ratio: float) -> dict[str, list[Sample]]:
    rng = random.Random(seed)
    shuffled = samples[:]
    rng.shuffle(shuffled)

    total = len(shuffled)
    train_end = int(total * train_ratio)
    val_end = train_end + int(total * val_ratio)
    return {
        "train": shuffled[:train_end],
        "val": shuffled[train_end:val_end],
        "test": shuffled[val_end:],
    }


def write_dataset(output_dir: Path, splits: dict[str, list[Sample]], class_name: str) -> None:
    if output_dir.exists():
        shutil.rmtree(output_dir)

    for split, items in splits.items():
        (output_dir / "images" / split).mkdir(parents=True, exist_ok=True)
        (output_dir / "labels" / split).mkdir(parents=True, exist_ok=True)

        for item in items:
            image_out = output_dir / "images" / split / f"{item.stem}{item.image_path.suffix.lower()}"
            label_out = output_dir / "labels" / split / f"{item.stem}.txt"
            shutil.copy2(item.image_path, image_out)
            x_center, y_center, w_norm, h_norm = detect_bbox(item.layer_path)
            label_out.write_text(f"0 {x_center:.6f} {y_center:.6f} {w_norm:.6f} {h_norm:.6f}\n", encoding="utf-8")

    yaml_text = "\n".join(
        [
            f"path: {output_dir.as_posix()}",
            "train: images/train",
            "val: images/val",
            "test: images/test",
            "names:",
            f"  0: {class_name}",
            "",
        ]
    )
    (output_dir / "data.yaml").write_text(yaml_text, encoding="utf-8")


def main() -> None:
    args = parse_args()
    ratio_sum = args.train_ratio + args.val_ratio + args.test_ratio
    if abs(ratio_sum - 1.0) > 1e-6:
        raise ValueError("train/val/test ratios must sum to 1.0")

    output_dir = args.output_dir
    if args.dataset_name:
        output_dir = output_dir.parent / args.dataset_name

    samples = collect_samples(args.batch_dir, args.image_dirs, args.layer_dirs)
    splits = split_samples(samples, args.seed, args.train_ratio, args.val_ratio)
    write_dataset(output_dir, splits, args.class_name)

    for split, items in splits.items():
        print(f"{split}: {len(items)}")
    print(f"data_yaml={output_dir / 'data.yaml'}")


if __name__ == "__main__":
    main()
