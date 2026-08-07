#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter


ROOT = Path(__file__).resolve().parent
DEFAULT_LAYER_DIR = ROOT / "remote_hexacopter_reference_batch"
DEFAULT_OUT_DIR = DEFAULT_LAYER_DIR / "named_1-3pct"
RESOLUTION = 1000


def background_group(index: int) -> int:
    return ((index - 1) // 100) + 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--layer-dir", type=str, default=str(DEFAULT_LAYER_DIR))
    parser.add_argument("--out-dir", type=str, default=str(DEFAULT_OUT_DIR))
    parser.add_argument("--label", type=str, default="1-3%")
    parser.add_argument("--platform-zh", type=str, default="hexacopter")
    return parser.parse_args()


def _build_meshgrid() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    y = np.linspace(0.0, 1.0, RESOLUTION, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, RESOLUTION, dtype=np.float32)[None, :]
    radial = np.sqrt((x - 0.5) ** 2 + (y - 0.48) ** 2)
    return x, y, radial


def _smooth_noise(rng: np.random.Generator, radius: float) -> np.ndarray:
    noise = rng.normal(0.0, 1.0, size=(RESOLUTION, RESOLUTION)).astype(np.float32)
    image = Image.fromarray(((noise - noise.min()) / (np.ptp(noise) + 1e-6) * 255.0).astype(np.uint8), "L")
    image = image.filter(ImageFilter.GaussianBlur(radius=radius))
    arr = np.asarray(image, dtype=np.float32) / 255.0
    return arr * 2.0 - 1.0


def _normalize(arr: np.ndarray) -> np.ndarray:
    arr = arr.astype(np.float32)
    arr -= arr.min()
    denom = arr.max() - arr.min()
    if denom < 1e-6:
        return np.zeros_like(arr)
    return arr / denom


def build_background(index: int) -> np.ndarray:
    rng = np.random.default_rng(4000 + index)
    _x, y, radial = _build_meshgrid()
    broad = _smooth_noise(rng, radius=rng.uniform(48.0, 92.0))
    coarse = _smooth_noise(rng, radius=rng.uniform(26.0, 46.0))
    medium = _smooth_noise(rng, radius=rng.uniform(12.0, 22.0))
    horizon = (1.0 - y) * rng.uniform(8.0, 20.0)
    vignette = radial * rng.uniform(18.0, 42.0)

    cloud_mix = 0.62 * broad + 0.28 * coarse + 0.10 * medium
    cloud_mask = _normalize(cloud_mix)
    cloud_mask = np.power(cloud_mask, rng.uniform(1.35, 1.9))

    base_tone = rng.uniform(54.0, 78.0)
    cloud_gain = rng.uniform(18.0, 30.0)
    base = base_tone + cloud_gain * cloud_mask + horizon - vignette

    base += rng.normal(0.0, rng.uniform(0.18, 0.45), size=(RESOLUTION, RESOLUTION))
    background = Image.fromarray(np.clip(base, 14.0, 156.0).astype(np.uint8), "L")
    background = background.filter(ImageFilter.GaussianBlur(radius=rng.uniform(2.0, 3.6)))
    gray = np.asarray(background, dtype=np.uint8)
    return np.dstack([gray, gray, gray]).astype(np.float32)


def load_background(index: int, layer_dir: Path) -> np.ndarray:
    bg_path = layer_dir / f"remote_drone_reference_cloud_{background_group(index):05d}_background.png"
    if not bg_path.exists():
        return build_background(index)
    bg = Image.open(bg_path).convert("L")
    bg = bg.filter(ImageFilter.GaussianBlur(0.4))
    bg = ImageEnhance.Contrast(bg).enhance(1.04)
    bg = ImageEnhance.Brightness(bg).enhance(0.88)
    gray = np.asarray(bg, dtype=np.uint8)
    return np.dstack([gray, gray, gray]).astype(np.float32)


def compose_image(index: int, layer_dir: Path, out_dir: Path, label: str, platform_zh: str) -> Path | None:
    layer_path = layer_dir / f"remote_drone_reference_{index:05d}_drone_layer.png"
    out_path = out_dir / f"Blender-{platform_zh}-绌哄ぉ鑳屾櫙-{label}-{index:05d}.png"

    layer = Image.open(layer_path).convert("RGBA")
    layer = layer.filter(ImageFilter.GaussianBlur(0.8))
    layer_rgba = np.asarray(layer, dtype=np.float32)
    rgb = layer_rgba[:, :, :3]
    alpha = layer_rgba[:, :, 3:4] / 255.0
    intensity = rgb.max(axis=2)

    if alpha.max() <= 0.01:
        print(f"skip_empty={layer_path}")
        return None

    background = load_background(index, layer_dir)
    body_mix = alpha * 0.92
    body_tone = np.full_like(background, 18.0)
    silhouette = background * (1.0 - body_mix) + body_tone * body_mix

    glow_strength = np.clip(intensity[..., None] / 255.0, 0.0, 1.0)
    glow_strength = np.power(glow_strength, 0.8)
    glow = np.clip(105.0 + glow_strength * 150.0, 0.0, 255.0)
    glow = np.repeat(glow, 3, axis=2)
    composite = np.maximum(
        silhouette,
        glow * glow_strength * alpha + silhouette * (1.0 - glow_strength * alpha),
    )

    image = Image.fromarray(np.clip(composite, 0.0, 255.0).astype(np.uint8), "RGB")
    image = image.filter(ImageFilter.GaussianBlur(0.65))
    image = ImageEnhance.Contrast(image).enhance(1.08)
    image = ImageEnhance.Brightness(image).enhance(0.84)

    out_dir.mkdir(parents=True, exist_ok=True)
    image.save(out_path)
    return out_path


def main() -> None:
    args = parse_args()
    layer_dir = Path(args.layer_dir)
    out_dir = Path(args.out_dir)
    for index in range(args.start, args.start + args.count):
        out_path = compose_image(index, layer_dir, out_dir, args.label, args.platform_zh)
        if out_path is not None:
            print(out_path)


if __name__ == "__main__":
    main()

