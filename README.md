<div align="center">

# FPV Synthetic Vision Pipeline

基于 Blender 的无人机合成数据生成、YOLO 数据集构建与目标检测训练工具链。

Generate synthetic drone imagery in Blender, convert it to YOLO format, and train detection models.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Blender](https://img.shields.io/badge/Blender-4.x-F5792A?logo=blender&logoColor=white)
![YOLOv8](https://img.shields.io/badge/YOLOv8-Ultralytics-111F68)

</div>

## Overview / 项目简介

This repository contains a reproducible pipeline for creating long-range FPV/drone detection data. It supports procedural scene generation, configurable target scale, image composition, YOLO label generation, and Ultralytics YOLOv8 training.

本项目用于生成远距离无人机目标的合成视觉数据，可配置目标画面占比、批量渲染背景与透明目标层、自动生成 YOLO 标注，并训练 YOLOv8 检测模型。

Three aircraft pipelines are included:

- Quadcopter / 四旋翼：根目录脚本
- Fixed-wing / 固定翼：`fixedwing_project/`
- Hexacopter / 六旋翼：`hexacopter_project/`

## Preview / 效果预览

| Quadcopter | Fixed-wing | Hexacopter |
|---|---|---|
| ![Quadcopter preview](preview_quadcopter_soft_v2_00001.png) | ![Fixed-wing preview](fixedwing_project/preview_recompose_soft_00001.png) | ![Hexacopter preview](hexacopter_project/preview_10-20_00001.png) |

## Pipeline / 工作流程

```text
3D aircraft model
        ↓
Blender scene + camera sampling
        ↓
background / transparent aircraft layers
        ↓
image composition and augmentation
        ↓
YOLO images + labels + data.yaml
        ↓
YOLOv8 training
```

## Core scripts / 核心脚本

| File | Purpose |
|---|---|
| `generate_fpv_dataset.py` | Generate fixed-camera FPV clips, masks, depth, boxes, poses, and metadata in Blender |
| `build_remote_drone_reference.py` | Build and render a single long-range aircraft scene |
| `compose_remote_drone_reference.py` | Compose transparent aircraft layers over synthetic sky backgrounds |
| `batch_render_remote_drone.py` | Run Blender rendering and composition in batches |
| `prepare_yolov8_dataset.py` | Split rendered samples and generate normalized YOLO labels |
| `train_yolov8.py` | Train an Ultralytics YOLOv8 detector |
| `bind_rotor_rig.py` | Create and bind a rotor armature for the quadcopter model |

## Requirements / 环境要求

- Python 3.10+
- Blender 4.x with Python support
- A CUDA-capable GPU is recommended for training
- Python packages from `requirements.txt`

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Blender-only modules such as `bpy` and `mathutils` are provided by Blender and are not installed through pip.

## Model assets / 模型资源

The three runtime models are included through Git LFS at their default paths:

```text
assets/models/quad_fpv.glb
fixedwing_project/assets/models/fixed_wing.glb
hexacopter_project/assets/models/hexacopter_candidate.glb
```

After cloning, download the LFS objects with:

```bash
git lfs install
git lfs pull
```

The quadcopter model is distributed under CC BY 4.0 with attribution to SDC PERFORMANCE™️. The provenance and redistribution terms for the fixed-wing and candidate hexacopter models were not present in the local project archive; review [`MODEL_ASSETS.md`](MODEL_ASSETS.md) before redistributing or using them commercially.

## Quick start / 快速开始

### 1. Batch render

```bash
python3 batch_render_remote_drone.py \
  --blender /usr/bin/blender \
  --start 1 \
  --count 100 \
  --size-min-pct 10 \
  --size-max-pct 20 \
  --label 10-20% \
  --glb-model ./assets/models/quad_fpv.glb
```

### 2. Prepare a YOLOv8 dataset

```bash
python3 prepare_yolov8_dataset.py \
  --batch-dir ./remote_drone_reference_batch \
  --output-dir ./datasets/quadcopter_yolov8
```

### 3. Train

```bash
python3 train_yolov8.py \
  --data ./datasets/quadcopter_yolov8/data.yaml \
  --model yolov8n.pt \
  --epochs 100 \
  --device 0
```

See [`UBUNTU_RUN.md`](UBUNTU_RUN.md) and the variant-specific READMEs for more examples.

## Repository policy / 仓库策略

This repository tracks source code, three Git LFS runtime models, and small previews. Generated datasets, videos, weights, Blender files, HDRI textures, and packaged applications remain local. This keeps the repository reviewable and avoids accidental publication of private artifacts.

本仓库跟踪源码、三个 Git LFS 运行模型和少量预览图；数据集、视频、模型权重、Blender 工程、HDRI 贴图及打包程序仍保留在本地。

