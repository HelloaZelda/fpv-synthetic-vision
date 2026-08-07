# Fixed-Wing Ubuntu Project

This project is an Ubuntu-ready Blender pipeline for the fixed-wing model.

## Included

- `build_remote_drone_reference.py`
- `compose_remote_drone_reference.py`
- `batch_render_remote_drone.py`
- `prepare_yolov8_dataset.py`
- `train_yolov8.py`
- `assets/models/fixed_wing.glb`
- `run_scripts/run_fixedwing_1_3.sh`
- `run_scripts/run_fixedwing_10_20.sh`
- `run_scripts/run_fixedwing_30_50.sh`

## Ubuntu setup

```bash
cd ~/fixedwing_project
bash setup_ubuntu.sh
export BLENDER_BIN=~/bin/blender5
chmod +x run_scripts/*.sh
```

## Render

```bash
bash run_scripts/run_fixedwing_1_3.sh
bash run_scripts/run_fixedwing_10_20.sh
bash run_scripts/run_fixedwing_30_50.sh
```

## Output

- Layers: `remote_fixedwing_reference_batch/layers_*`
- Final images: `remote_fixedwing_reference_batch/named_*`

## Dataset and training

```bash
python3 prepare_yolov8_dataset.py
python3 train_yolov8.py
```
