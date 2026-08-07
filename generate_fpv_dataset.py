#!/usr/bin/env python3
"""
Synthetic fixed-camera FPV dataset generator for Blender.

Run from Blender:
  blender -b --python generate_fpv_dataset.py -- --clips 10 --frames 120 --out output

Outputs per clip:
  rgb.mp4
  masks/frame_000001.png
  depth/frame_000001.exr        when --depth is set
  bbox_yolo.txt                 frame,class,cx,cy,w,h
  pose.csv                      frame,x,y,z,roll,pitch,yaw
  metadata.json
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Vector


DRONE_COLLECTION = "FPV_DRONE"
WORLD_COLLECTION = "WORLD_GEOMETRY"
CLASS_ID = 0
ASSET_HDRI_DIR = Path(__file__).resolve().parent / "assets" / "hdri"
HDRI_8K_PATH = ASSET_HDRI_DIR / "cloud_layers_8k.hdr"
HDRI_4K_PATH = ASSET_HDRI_DIR / "cloud_layers_4k.hdr"
DEFAULT_HDRI_PATH = (
    HDRI_8K_PATH
    if HDRI_8K_PATH.exists() and HDRI_8K_PATH.stat().st_size > 100_000_000
    else HDRI_4K_PATH
)
DEFAULT_MODEL_PATH = (
    Path(__file__).resolve().parent
    / "assets"
    / "models"
    / "3D-Drone-Threejs"
    / "assets"
    / "drone"
    / "scene.gltf"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--clips", type=int, default=5)
    parser.add_argument("--frames", type=int, default=120)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--out", type=Path, default=Path("output"))
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--resolution-x", type=int, default=1920)
    parser.add_argument("--resolution-y", type=int, default=1080)
    parser.add_argument("--depth", action="store_true")
    parser.add_argument("--model", type=Path, default=None, help="Optional OBJ/FBX/GLB drone model path. If omitted, a custom FPV quad is generated.")
    parser.add_argument("--target-size", type=float, default=4.0, help="Largest FPV model dimension in Blender units.")
    parser.add_argument("--physics", action="store_true", help="Use a physics integrator instead of random waypoint interpolation.")
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    return parser.parse_args(argv)


def clean_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    for collection in list(bpy.data.collections):
        bpy.data.collections.remove(collection)


def make_collection(name: str) -> bpy.types.Collection:
    collection = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(collection)
    return collection


def link_to_collection(obj: bpy.types.Object, collection: bpy.types.Collection) -> None:
    for existing in obj.users_collection:
        existing.objects.unlink(obj)
    collection.objects.link(obj)


def make_mat(name: str, color: tuple[float, float, float, float], emission: bool = False) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = color
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    bsdf = nodes.get("Principled BSDF")
    if bsdf:
        if emission:
            bsdf.inputs["Emission Color"].default_value = color
            bsdf.inputs["Emission Strength"].default_value = 1.0
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = 0.55
    return mat


def setup_render(args: argparse.Namespace) -> None:
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = args.frames
    scene.render.fps = args.fps
    scene.render.resolution_x = args.resolution_x
    scene.render.resolution_y = args.resolution_y
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except TypeError:
        scene.render.engine = "BLENDER_EEVEE"
    if hasattr(scene, "eevee"):
        for attr, value in [("taa_render_samples", 64), ("taa_samples", 32), ("use_motion_blur", False)]:
            try:
                setattr(scene.eevee, attr, value)
            except Exception:
                pass
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium High Contrast"
    scene.render.use_motion_blur = False
    scene.render.image_settings.file_format = "PNG"


def setup_camera() -> bpy.types.Object:
    bpy.ops.object.camera_add(location=(0.0, -120.0, 95.0))
    camera = bpy.context.object
    camera.name = "Fixed_Dataset_Sky_Camera"
    target = Vector((0.0, 120.0, 215.0))
    direction = target - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = 28.0
    camera.data.sensor_width = 32.0
    bpy.context.scene.camera = camera
    return camera


def setup_lighting() -> None:
    elevation = math.radians(random.uniform(10.0, 80.0))
    azimuth = math.radians(random.uniform(0.0, 360.0))
    bpy.ops.object.light_add(type="SUN", location=(0, 0, 80))
    sun = bpy.context.object
    sun.name = "Randomized_Sun"
    sun.rotation_euler = Euler((math.pi / 2 - elevation, 0.0, azimuth), "XYZ")
    sun.data.energy = random.uniform(1.5, 8.0)

    world = bpy.context.scene.world or bpy.data.worlds.new("World")
    bpy.context.scene.world = world
    if DEFAULT_HDRI_PATH.exists():
        world.name = "World_HDRI_cloud_layers_4k_sky"
        world.use_nodes = True
        nodes = world.node_tree.nodes
        links = world.node_tree.links
        nodes.clear()
        coord = nodes.new(type="ShaderNodeTexCoord")
        mapping = nodes.new(type="ShaderNodeMapping")
        mapping.inputs["Rotation"].default_value[2] = random.uniform(0.0, math.tau)
        env = nodes.new(type="ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(str(DEFAULT_HDRI_PATH), check_existing=True)
        env.projection = "EQUIRECTANGULAR"
        background = nodes.new(type="ShaderNodeBackground")
        background.inputs["Strength"].default_value = random.uniform(0.75, 1.15)
        output = nodes.new(type="ShaderNodeOutputWorld")
        links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
        links.new(mapping.outputs["Vector"], env.inputs["Vector"])
        links.new(env.outputs["Color"], background.inputs["Color"])
        links.new(background.outputs["Background"], output.inputs["Surface"])
    else:
        world.color = random.choice(
            [
                (0.55, 0.72, 1.0),
                (0.70, 0.76, 0.82),
                (1.0, 0.62, 0.36),
                (0.48, 0.60, 0.75),
            ]
        )


def create_sky(world_collection: bpy.types.Collection) -> None:
    if DEFAULT_HDRI_PATH.exists():
        return

    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=2000, location=(0, 0, 0))
    sky = bpy.context.object
    sky.name = "Sky_Dome"
    sky.scale.z = 0.6
    mat = make_mat("Sky_Emission", random.choice([(0.35, 0.62, 1, 1), (0.55, 0.68, 0.78, 1), (0.95, 0.55, 0.32, 1)]), True)
    sky.data.materials.append(mat)
    sky.color = mat.diffuse_color
    link_to_collection(sky, world_collection)

    cloud_mat = bpy.data.materials.new("Cloud_Noise_Material")
    cloud_mat.diffuse_color = (1, 1, 1, 0.45)
    cloud_mat.use_nodes = True
    nodes = cloud_mat.node_tree.nodes
    bsdf = nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (1, 1, 1, random.uniform(0.25, 0.75))
        bsdf.inputs["Alpha"].default_value = random.uniform(0.18, 0.42)
        bsdf.inputs["Roughness"].default_value = 1.0
    cloud_mat.blend_method = "BLEND"

    for idx in range(random.randint(16, 32)):
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=24,
            ring_count=12,
            radius=1,
            location=(random.uniform(-420, 420), random.uniform(80, 620), random.uniform(105, 180)),
        )
        cloud = bpy.context.object
        cloud.name = f"Procedural_Cloud_Puff_{idx:03d}"
        cloud.scale = (random.uniform(18, 55), random.uniform(6, 18), random.uniform(2, 5))
        cloud.data.materials.append(cloud_mat)
        cloud.color = cloud_mat.diffuse_color
        link_to_collection(cloud, world_collection)
        cloud.keyframe_insert(data_path="location", frame=1)
        cloud.location.x += random.uniform(-8, 8)
        cloud.location.y += random.uniform(-4, 12)
        cloud.keyframe_insert(data_path="location", frame=bpy.context.scene.frame_end)

    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 760, 210))
    backdrop = bpy.context.object
    backdrop.name = "Sky_Blue_Backdrop_For_Viewport"
    backdrop.dimensions = (1600, 6, 420)
    backdrop.data.materials.append(mat)
    backdrop.color = mat.diffuse_color
    link_to_collection(backdrop, world_collection)


def create_ground(world_collection: bpy.types.Collection) -> None:
    # Sky-only dataset mode: no ground or scenery, so HDRI fills the entire camera frame.
    if DEFAULT_HDRI_PATH.exists():
        return

    style = random.choice(["farmland", "mountain", "city", "sea"])
    colors = {
        "farmland": [(0.20, 0.42, 0.17, 1), (0.42, 0.36, 0.18, 1)],
        "mountain": [(0.22, 0.30, 0.24, 1), (0.36, 0.36, 0.34, 1)],
        "city": [(0.33, 0.35, 0.36, 1), (0.20, 0.21, 0.23, 1)],
        "sea": [(0.04, 0.22, 0.36, 1), (0.05, 0.32, 0.48, 1)],
    }
    bpy.ops.mesh.primitive_plane_add(size=1400, location=(0, 180, 0))
    ground = bpy.context.object
    ground.name = f"Ground_{style}"
    ground_mat = make_mat("Ground_Material", random.choice(colors[style]))
    ground.data.materials.append(ground_mat)
    ground.color = ground_mat.diffuse_color
    link_to_collection(ground, world_collection)

    if style in {"farmland", "city"}:
        count = 80 if style == "city" else 45
        for idx in range(count):
            bpy.ops.mesh.primitive_cube_add(
                size=1,
                location=(random.uniform(-300, 300), random.uniform(-10, 560), random.uniform(1, 18)),
            )
            obj = bpy.context.object
            obj.name = f"{style}_prop_{idx:03d}"
            obj.dimensions = (
                random.uniform(4, 18),
                random.uniform(4, 18),
                random.uniform(3, 36) if style == "city" else random.uniform(2, 8),
            )
            prop_mat = make_mat(f"{style}_mat_{idx:03d}", random.choice(colors[style]))
            obj.data.materials.append(prop_mat)
            obj.color = prop_mat.diffuse_color
            link_to_collection(obj, world_collection)


def mesh_bounds(objects: list[bpy.types.Object]) -> tuple[Vector, Vector] | None:
    points = []
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        if obj.type != "MESH":
            continue
        eval_obj = obj.evaluated_get(depsgraph)
        points.extend(eval_obj.matrix_world @ Vector(corner) for corner in eval_obj.bound_box)
    if not points:
        return None
    minimum = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    maximum = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return minimum, maximum


def import_drone_model(path: Path, drone_collection: bpy.types.Collection, target_size: float) -> bpy.types.Object | None:
    if not path or not path.exists():
        return None
    suffix = path.suffix.lower()
    before = set(bpy.context.scene.objects)
    if suffix == ".obj":
        bpy.ops.wm.obj_import(filepath=str(path))
    elif suffix in {".fbx"}:
        bpy.ops.import_scene.fbx(filepath=str(path))
    elif suffix in {".glb", ".gltf"}:
        bpy.ops.import_scene.gltf(filepath=str(path))
    else:
        return None
    imported = [obj for obj in bpy.context.scene.objects if obj not in before]
    root = bpy.data.objects.new("FPV_Drone", None)
    drone_collection.objects.link(root)

    holder = bpy.data.objects.new("FPV_Drone_Imported_Model", None)
    drone_collection.objects.link(holder)
    holder.parent = root
    holder.empty_display_size = 0.08

    # Parent only top-level imported objects; this preserves nested glTF transforms.
    imported_set = set(imported)
    top_level = [obj for obj in imported if obj.parent not in imported_set]
    for obj in top_level:
        obj.parent = holder
    for obj in imported:
        link_to_collection(obj, drone_collection)

    bounds = mesh_bounds(imported)
    if bounds:
        minimum, maximum = bounds
        size = maximum - minimum
        max_dimension = max(size.x, size.y, size.z)
        scale_factor = target_size / max_dimension if max_dimension > 0 else 1.0
        holder.scale = (scale_factor, scale_factor, scale_factor)
    for obj in imported:
        obj.hide_render = False
        obj.hide_viewport = False
        if obj.type == "EMPTY":
            obj.empty_display_size = 0.04
    root.scale = (1.0, 1.0, 1.0)
    return root


def create_procedural_drone(drone_collection: bpy.types.Collection) -> bpy.types.Object:
    root = bpy.data.objects.new("FPV_Drone", None)
    drone_collection.objects.link(root)
    root.scale = (1.1, 1.1, 1.1)
    carbon_mat = make_mat("FPV_Carbon_Black", (0.018, 0.018, 0.02, 1))
    accent_mat = make_mat("FPV_Red_Anodized", random.choice([(0.9, 0.03, 0.015, 1), (0.1, 0.22, 0.9, 1), (0.85, 0.85, 0.08, 1)]))
    prop_mat = make_mat("FPV_Large_Smoke_Props", (0.015, 0.015, 0.018, 0.62))
    lens_mat = make_mat("FPV_Blue_Camera_Lens", (0.02, 0.08, 0.18, 1), True)
    strap_mat = make_mat("FPV_Battery_Strap", (0.02, 0.45, 0.16, 1))
    antenna_mat = make_mat("FPV_Antenna_Yellow", (1.0, 0.78, 0.05, 1), True)

    def attach(obj: bpy.types.Object, parent: bpy.types.Object = root) -> bpy.types.Object:
        obj.parent = parent
        link_to_collection(obj, drone_collection)
        return obj

    bpy.ops.mesh.primitive_cube_add(size=1)
    body = bpy.context.object
    body.name = "FPV_Custom_Carbon_Frame_Body"
    body.dimensions = (1.15, 0.82, 0.16)
    body.data.materials.append(carbon_mat)
    body.color = carbon_mat.diffuse_color
    attach(body)

    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.34))
    battery = bpy.context.object
    battery.name = "FPV_Custom_Top_Battery"
    battery.dimensions = (0.82, 1.18, 0.36)
    battery.data.materials.append(make_mat("FPV_Battery_Dark", (0.06, 0.06, 0.065, 1)))
    attach(battery)

    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.58))
    strap = bpy.context.object
    strap.name = "FPV_Custom_Battery_Strap"
    strap.dimensions = (0.92, 0.12, 0.08)
    strap.data.materials.append(strap_mat)
    attach(strap)

    for idx, angle in enumerate([45, 135, 225, 315]):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, -0.02))
        arm = bpy.context.object
        arm.name = f"FPV_Custom_Long_X_Arm_{idx}"
        arm.dimensions = (3.6, 0.16, 0.10)
        arm.rotation_euler.z = math.radians(angle)
        arm.data.materials.append(carbon_mat)
        attach(arm)

    prop_roots: list[bpy.types.Object] = []
    for idx, (x, y, spin) in enumerate([(1.28, 1.28, 1), (-1.28, 1.28, -1), (-1.28, -1.28, 1), (1.28, -1.28, -1)]):
        bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=0.22, depth=0.30, location=(x, y, 0.18))
        motor = bpy.context.object
        motor.name = f"FPV_Custom_Brushless_Motor_{idx}"
        motor.data.materials.append(accent_mat)
        attach(motor)

        prop_root = bpy.data.objects.new(f"FPV_Custom_Spinning_Prop_Root_{idx}", None)
        drone_collection.objects.link(prop_root)
        prop_root.parent = root
        prop_root.location = (x, y, 0.39)
        prop_roots.append(prop_root)
        for blade_idx, rot in enumerate([0, 180]):
            prop_radius = 1.05
            bpy.ops.mesh.primitive_cube_add(size=1, location=(x + prop_radius * 0.46, y, 0.39))
            blade = bpy.context.object
            blade.name = f"FPV_Custom_Large_Prop_Blade_{idx}_{blade_idx}"
            blade.dimensions = (prop_radius * 0.98, 0.24, 0.032)
            blade.rotation_euler.z = math.radians(rot + 8)
            blade.data.materials.append(prop_mat)
            attach(blade, prop_root)

    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.62, 0.18))
    cam_box = bpy.context.object
    cam_box.name = "FPV_Custom_Front_Camera_Box"
    cam_box.dimensions = (0.42, 0.28, 0.30)
    cam_box.data.materials.append(carbon_mat)
    attach(cam_box)

    bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=0.16, depth=0.08, location=(0, 0.79, 0.18), rotation=(math.radians(90), 0, 0))
    lens = bpy.context.object
    lens.name = "FPV_Custom_Blue_Camera_Lens"
    lens.data.materials.append(lens_mat)
    attach(lens)

    for x, zrot in [(-0.28, -25), (0.28, 25)]:
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.018, depth=0.85, location=(x, -0.58, 0.45), rotation=(math.radians(70), 0, math.radians(zrot)))
        antenna = bpy.context.object
        antenna.name = "FPV_Custom_Receiver_Antenna"
        antenna.data.materials.append(antenna_mat)
        attach(antenna)

    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.035, depth=1.05, location=(0, -0.72, 0.78), rotation=(math.radians(28), 0, 0))
    vtx = bpy.context.object
    vtx.name = "FPV_Custom_Rear_VTX_Antenna"
    vtx.data.materials.append(antenna_mat)
    attach(vtx)

    scene = bpy.context.scene
    for prop_root, spin in zip(prop_roots, [1, -1, 1, -1]):
        prop_root.rotation_euler = (0, 0, 0)
        prop_root.keyframe_insert(data_path="rotation_euler", frame=scene.frame_start)
        prop_root.rotation_euler.z = spin * math.radians(360 * 22)
        prop_root.keyframe_insert(data_path="rotation_euler", frame=scene.frame_end)

    return root


def random_waypoints(frames: int) -> list[tuple[int, Vector]]:
    keyframes = [1]
    while keyframes[-1] < frames:
        keyframes.append(min(frames, keyframes[-1] + random.randint(9, 28)))

    points: list[Vector] = []
    last = Vector((random.uniform(-32, 32), random.uniform(78, 110), random.uniform(198, 226)))
    points.append(last)
    for _ in range(1, len(keyframes)):
        if random.random() < 0.32:
            candidate = Vector((random.uniform(-40, 40), random.uniform(78, 228), random.uniform(198, 238)))
        else:
            step = Vector((random.uniform(-38, 38), random.uniform(10, 34), random.uniform(-24, 24)))
            candidate = last + step
            candidate.x = max(-42, min(42, candidate.x))
            candidate.y = max(78, min(228, candidate.y))
            candidate.z = max(192, min(242, candidate.z))
        points.append(candidate)
        last = candidate
    return list(zip(keyframes, points))


def clamp_vector(value: Vector, minimum: Vector, maximum: Vector) -> Vector:
    return Vector(
        (
            max(minimum.x, min(maximum.x, value.x)),
            max(minimum.y, min(maximum.y, value.y)),
            max(minimum.z, min(maximum.z, value.z)),
        )
    )


def physics_trajectory(frames: int, fps: int) -> tuple[list[dict[str, object]], dict[str, object]]:
    dt = 1.0 / fps
    mass_kg = random.uniform(0.55, 0.9)
    drag_area = random.uniform(0.018, 0.034)
    air_density = random.uniform(1.05, 1.23)
    drag_cd = random.uniform(0.9, 1.25)
    max_accel = random.uniform(18.0, 32.0)
    gravity = Vector((0.0, 0.0, -9.81))
    bounds_min = Vector((-52.0, 62.0, 184.0))
    bounds_max = Vector((52.0, 250.0, 252.0))

    pos = Vector((random.uniform(-30, 30), random.uniform(82, 112), random.uniform(202, 230)))
    vel = Vector((random.uniform(-10, 10), random.uniform(15, 28), random.uniform(-3, 3)))
    target = Vector((random.uniform(-42, 42), random.uniform(165, 238), random.uniform(200, 242)))
    yaw_noise = 0.0
    states: list[dict[str, object]] = []

    for frame in range(1, frames + 1):
        if frame == 1 or frame % random.randint(18, 34) == 0:
            target = Vector((random.uniform(-46, 46), random.uniform(72, 248), random.uniform(192, 248)))
            yaw_noise = random.uniform(math.radians(-18), math.radians(18))

        to_target = target - pos
        desired_vel = to_target.normalized() * random.uniform(20.0, 46.0) if to_target.length > 0.001 else Vector((0, 24, 0))
        accel_cmd = (desired_vel - vel) * random.uniform(1.1, 2.2)

        # Soft boundary force keeps the aircraft inside the fixed camera frustum without teleporting.
        center = (bounds_min + bounds_max) * 0.5
        for axis in range(3):
            if pos[axis] < bounds_min[axis]:
                accel_cmd[axis] += (bounds_min[axis] - pos[axis]) * 3.2
            elif pos[axis] > bounds_max[axis]:
                accel_cmd[axis] -= (pos[axis] - bounds_max[axis]) * 3.2
        accel_cmd += (center - pos) * 0.025

        if accel_cmd.length > max_accel:
            accel_cmd = accel_cmd.normalized() * max_accel

        speed = vel.length
        drag_force = -vel.normalized() * (0.5 * air_density * drag_cd * drag_area * speed * speed) if speed > 0.001 else Vector()
        accel = accel_cmd + gravity + drag_force / mass_kg
        vel += accel * dt
        if vel.length > 58.0:
            vel = vel.normalized() * 58.0
        pos += vel * dt
        pos = clamp_vector(pos, bounds_min - Vector((8, 8, 8)), bounds_max + Vector((8, 8, 8)))

        direction = vel if vel.length > 0.001 else Vector((0, 1, 0))
        rotation = direction.to_track_quat("Y", "Z").to_euler()
        lateral_g = accel_cmd.x / 9.81
        vertical_g = accel_cmd.z / 9.81
        rotation.rotate(Euler((max(-1.15, min(1.15, -lateral_g * 0.28)), max(-0.65, min(0.65, vertical_g * 0.18)), yaw_noise), "XYZ"))

        states.append(
            {
                "frame": frame,
                "position": pos.copy(),
                "velocity_mps": vel.copy(),
                "acceleration_mps2": accel.copy(),
                "rotation": rotation,
            }
        )

    metadata = {
        "trajectory": "physics_integrated",
        "mass_kg": round(mass_kg, 4),
        "drag_area_m2": round(drag_area, 5),
        "air_density_kg_m3": round(air_density, 4),
        "drag_cd": round(drag_cd, 4),
        "max_accel_mps2": round(max_accel, 3),
        "bounds_m": {
            "min": [float(v) for v in bounds_min],
            "max": [float(v) for v in bounds_max],
        },
        "states": [
            {
                "frame": int(s["frame"]),
                "position": [round(float(v), 4) for v in s["position"]],
                "velocity_mps": [round(float(v), 4) for v in s["velocity_mps"]],
                "acceleration_mps2": [round(float(v), 4) for v in s["acceleration_mps2"]],
            }
            for s in states
        ],
    }
    return states, metadata


def animate_drone(drone: bpy.types.Object, frames: int, fps: int, use_physics: bool = False) -> dict[str, object]:
    if use_physics:
        states, metadata = physics_trajectory(frames, fps)
        for state in states:
            frame = int(state["frame"])
            drone.location = state["position"]
            drone.rotation_euler = state["rotation"]
            drone.keyframe_insert(data_path="location", frame=frame)
            drone.keyframe_insert(data_path="rotation_euler", frame=frame)
        return metadata

    route = random_waypoints(frames)
    for idx, (frame, loc) in enumerate(route):
        drone.location = loc
        if idx < len(route) - 1:
            direction = route[idx + 1][1] - loc
        else:
            direction = loc - route[idx - 1][1]
        if direction.length < 0.001:
            direction = Vector((0, 1, 0))
        rotation = direction.to_track_quat("Y", "Z").to_euler()
        rotation.rotate(
            Euler(
                (
                    random.uniform(math.radians(-75), math.radians(75)),
                    random.uniform(math.radians(-38), math.radians(38)),
                    random.uniform(math.radians(-35), math.radians(35)),
                ),
                "XYZ",
            )
        )
        drone.rotation_euler = rotation
        drone.keyframe_insert(data_path="location", frame=frame)
        drone.keyframe_insert(data_path="rotation_euler", frame=frame)
    return {
        "trajectory": "fully_random_waypoints",
        "waypoint_count": len(route),
        "waypoints": [
            {"frame": frame, "xyz": [round(float(value), 4) for value in loc]}
            for frame, loc in route
        ],
    }


def drone_mesh_objects(drone: bpy.types.Object) -> list[bpy.types.Object]:
    return [obj for obj in drone.children_recursive if obj.type == "MESH"]


def projected_bbox(scene: bpy.types.Scene, camera: bpy.types.Object, drone: bpy.types.Object) -> tuple[float, float, float, float] | None:
    coords = []
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in drone_mesh_objects(drone):
        eval_obj = obj.evaluated_get(depsgraph)
        for corner in eval_obj.bound_box:
            world = eval_obj.matrix_world @ Vector(corner)
            ndc = world_to_camera_view(scene, camera, world)
            if ndc.z > 0:
                coords.append((ndc.x, ndc.y))
    if not coords:
        return None
    min_x = max(0.0, min(x for x, _ in coords))
    max_x = min(1.0, max(x for x, _ in coords))
    min_y = max(0.0, min(y for _, y in coords))
    max_y = min(1.0, max(y for _, y in coords))
    if min_x >= max_x or min_y >= max_y:
        return None
    cx = (min_x + max_x) / 2
    cy = 1.0 - (min_y + max_y) / 2
    return cx, cy, max_x - min_x, max_y - min_y


def write_annotations(clip_dir: Path, scene: bpy.types.Scene, camera: bpy.types.Object, drone: bpy.types.Object) -> None:
    with (clip_dir / "bbox_yolo.txt").open("w", newline="") as bbox_file, (clip_dir / "pose.csv").open("w", newline="") as pose_file:
        bbox_writer = csv.writer(bbox_file)
        pose_writer = csv.writer(pose_file)
        bbox_writer.writerow(["frame", "class", "cx", "cy", "w", "h"])
        pose_writer.writerow(["frame", "x", "y", "z", "roll", "pitch", "yaw"])
        for frame in range(scene.frame_start, scene.frame_end + 1):
            scene.frame_set(frame)
            bbox = projected_bbox(scene, camera, drone)
            if bbox:
                bbox_writer.writerow([frame, CLASS_ID, *[f"{v:.8f}" for v in bbox]])
            roll, pitch, yaw = [math.degrees(v) for v in drone.rotation_euler]
            pose_writer.writerow([frame, f"{drone.location.x:.5f}", f"{drone.location.y:.5f}", f"{drone.location.z:.5f}", f"{roll:.5f}", f"{pitch:.5f}", f"{yaw:.5f}"])


def configure_rgb_video(clip_dir: Path) -> None:
    scene = bpy.context.scene
    scene.render.filepath = str(clip_dir / "rgb.mp4")
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"


def render_masks(clip_dir: Path, drone: bpy.types.Object) -> None:
    scene = bpy.context.scene
    mask_dir = clip_dir / "masks"
    mask_dir.mkdir(exist_ok=True)
    original_materials = {obj.name: list(obj.data.materials) for obj in bpy.context.scene.objects if obj.type == "MESH"}
    white = make_mat("MASK_WHITE", (1, 1, 1, 1), True)
    black = make_mat("MASK_BLACK", (0, 0, 0, 1), True)
    drone_names = {obj.name for obj in drone_mesh_objects(drone)}

    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        obj.data.materials.clear()
        obj.data.materials.append(white if obj.name in drone_names else black)

    for frame in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(frame)
        scene.render.filepath = str(mask_dir / f"frame_{frame:06d}.png")
        bpy.ops.render.render(write_still=True)

    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        obj.data.materials.clear()
        for mat in original_materials.get(obj.name, []):
            obj.data.materials.append(mat)


def render_depth(clip_dir: Path) -> None:
    scene = bpy.context.scene
    depth_dir = clip_dir / "depth"
    depth_dir.mkdir(exist_ok=True)
    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()
    render_layers = tree.nodes.new(type="CompositorNodeRLayers")
    output = tree.nodes.new(type="CompositorNodeOutputFile")
    output.base_path = str(depth_dir)
    output.file_slots[0].path = "frame_######"
    output.format.file_format = "OPEN_EXR"
    tree.links.new(render_layers.outputs["Depth"], output.inputs[0])
    scene.render.image_settings.file_format = "OPEN_EXR"
    for frame in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(frame)
        bpy.ops.render.render(write_still=False)
    scene.use_nodes = False


def build_clip(args: argparse.Namespace, clip_idx: int) -> None:
    clean_scene()
    setup_render(args)
    world_collection = make_collection(WORLD_COLLECTION)
    drone_collection = make_collection(DRONE_COLLECTION)
    camera = setup_camera()
    setup_lighting()
    create_sky(world_collection)
    create_ground(world_collection)
    model_path = args.model
    drone = import_drone_model(model_path, drone_collection, args.target_size) or create_procedural_drone(drone_collection)
    metadata = animate_drone(drone, args.frames, args.fps, args.physics)

    clip_dir = args.out / f"clip_{clip_idx:05d}"
    clip_dir.mkdir(parents=True, exist_ok=True)
    with (clip_dir / "metadata.json").open("w") as f:
        json.dump(metadata, f, indent=2)

    write_annotations(clip_dir, bpy.context.scene, camera, drone)
    configure_rgb_video(clip_dir)
    bpy.ops.render.render(animation=True)
    render_masks(clip_dir, drone)
    if args.depth:
        render_depth(clip_dir)


def main() -> None:
    args = parse_args()
    if args.seed is not None:
        random.seed(args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    for clip_idx in range(args.clips):
        build_clip(args, clip_idx)


if __name__ == "__main__":
    main()
