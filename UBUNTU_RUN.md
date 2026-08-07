# Ubuntu Run

Files:

- `build_remote_drone_reference.py`: single-image Blender scene generator.
- `compose_remote_drone_reference.py`: compose drone layer to final grayscale sky image.
- `batch_render_remote_drone.py`: batch render + compose wrapper.
- `assets/models/quad_fpv.glb`: quadcopter model used by the scripts.

Example commands:

```bash
cd /path/to/fpv

python3 batch_render_remote_drone.py \
  --blender /usr/bin/blender \
  --start 1 \
  --count 100 \
  --size-min-pct 10 \
  --size-max-pct 20 \
  --label 10-20%
```

```bash
cd /path/to/fpv

python3 batch_render_remote_drone.py \
  --blender /usr/bin/blender \
  --start 1 \
  --count 100 \
  --size-min-pct 30 \
  --size-max-pct 50 \
  --label 30-50%
```

Single image:

```bash
cd /path/to/fpv

/usr/bin/blender -b --python build_remote_drone_reference.py -- \
  --index 1 \
  --size-min-pct 10 \
  --size-max-pct 20 \
  --layer-dir ./remote_drone_reference_batch/layers_10-20pct \
  --glb-model ./assets/models/quad_fpv.glb \
  --save-blend
```
