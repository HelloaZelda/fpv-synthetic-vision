# Hexacopter Project

This directory is isolated from the quadcopter pipeline.

Defaults:

- Model: `assets/models/hexacopter_candidate.glb`
- Render batch root: `remote_hexacopter_reference_batch`
- YOLO dataset root: `datasets/hexacopter_yolov8`
- YOLO run name: `hexacopter_v8`

Example render:

```bash
python3 batch_render_remote_drone.py \
  --blender ~/bin/blender5 \
  --start 1 \
  --count 100 \
  --size-min-pct 1 \
  --size-max-pct 3 \
  --label 1-3% \
  --platform-zh 六旋翼
```

Example dataset + training:

```bash
python3 prepare_yolov8_dataset.py
python3 train_yolov8.py --model yolov8n.pt --epochs 100 --device 0
```

Note:

- The source filename provided by the user contains `quadcopter`, so this project treats the asset as a candidate hexacopter model until the geometry is visually verified.
