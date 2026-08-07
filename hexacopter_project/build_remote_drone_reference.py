#!/usr/bin/env python3
"""
Build and render a square long-range multirotor sky scene in Blender.

Usage:
  blender -b --python build_remote_drone_reference.py
"""

from __future__ import annotations

import argparse
from pathlib import Path
import math
import random
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector


ROOT = Path(__file__).resolve().parent
GLB_MODEL_PATH = ROOT / "assets" / "models" / "hexacopter_candidate.glb"
OUT_DIR = ROOT / "remote_hexacopter_reference_batch"

RESOLUTION = 1000


def background_group(index: int) -> int:
    return ((index - 1) // 100) + 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", type=int, default=1)
    parser.add_argument("--size-min-pct", type=float, default=1.0)
    parser.add_argument("--size-max-pct", type=float, default=3.0)
    parser.add_argument("--layer-dir", type=str, default=str(OUT_DIR))
    parser.add_argument("--glb-model", type=str, default=str(GLB_MODEL_PATH))
    parser.add_argument("--save-blend", action="store_true")
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    return parser.parse_args(argv)


def output_paths(index: int, layer_dir: Path) -> tuple[Path, Path]:
    layer_dir.mkdir(parents=True, exist_ok=True)
    return (
        layer_dir / f"remote_drone_reference_{index:05d}.blend",
        layer_dir / f"remote_drone_reference_cloud_{background_group(index):05d}_background.png",
        layer_dir / f"remote_drone_reference_{index:05d}_drone_layer.png",
    )


def sample_screen_zone(
    rng: random.Random,
    edge_margin: float,
) -> tuple[tuple[float, float], tuple[float, float]]:
    inner_low = min(max(edge_margin, 0.04), 0.42)
    inner_high = max(min(1.0 - edge_margin, 0.96), 0.58)
    mid_low = max(0.5 - max(0.12, 0.22 - edge_margin * 0.25), inner_low)
    mid_high = min(0.5 + max(0.12, 0.22 - edge_margin * 0.25), inner_high)
    edge_span = min(0.18, max(0.08, 0.28 - edge_margin))

    zone = rng.choices(
        population=[
            "upper_left",
            "upper_right",
            "lower_left",
            "lower_right",
            "mid_left",
            "mid_right",
            "upper_mid",
            "lower_mid",
            "center",
        ],
        weights=[14, 14, 14, 14, 8, 8, 7, 7, 14],
        k=1,
    )[0]

    screen_ranges: dict[str, tuple[tuple[float, float], tuple[float, float]]] = {
        "upper_left": ((inner_low, min(inner_low + edge_span, inner_high)), (max(inner_high - edge_span, inner_low), inner_high)),
        "upper_right": ((max(inner_high - edge_span, inner_low), inner_high), (max(inner_high - edge_span, inner_low), inner_high)),
        "lower_left": ((inner_low, min(inner_low + edge_span, inner_high)), (inner_low, min(inner_low + edge_span, inner_high))),
        "lower_right": ((max(inner_high - edge_span, inner_low), inner_high), (inner_low, min(inner_low + edge_span, inner_high))),
        "mid_left": ((inner_low, min(inner_low + edge_span, inner_high)), (mid_low, mid_high)),
        "mid_right": ((max(inner_high - edge_span, inner_low), inner_high), (mid_low, mid_high)),
        "upper_mid": ((mid_low, mid_high), (max(inner_high - edge_span, inner_low), inner_high)),
        "lower_mid": ((mid_low, mid_high), (inner_low, min(inner_low + edge_span, inner_high))),
        "center": ((mid_low, mid_high), (mid_low, mid_high)),
    }
    return screen_ranges[zone]


def sample_drone_transform(
    rng: random.Random,
    size_min_pct: float,
    size_max_pct: float,
) -> tuple[tuple[float, float, float], tuple[float, float, float], float]:
    size_mid_pct = (size_min_pct + size_max_pct) * 0.5
    location = (
        rng.uniform(-96.0, 96.0),
        rng.uniform(-34.0, 34.0),
        rng.uniform(58.0, 238.0),
    )

    rotation = (
        math.radians(34.0 + rng.uniform(-28.0, 28.0)),
        math.radians(-22.0 + rng.uniform(-28.0, 28.0)),
        math.radians(36.0 + rng.uniform(-42.0, 42.0)),
    )
    if size_mid_pct <= 4.0:
        scale_min, scale_max = 2.2, 7.5
    elif size_mid_pct <= 20.0:
        scale_min, scale_max = 9.0, 28.0
    else:
        scale_min, scale_max = 20.0, 68.0
    scale = math.exp(rng.uniform(math.log(scale_min), math.log(scale_max)))
    return location, rotation, scale


def projected_bbox(
    camera: bpy.types.Object,
    mesh_objects: list[bpy.types.Object],
) -> tuple[float, float, float, float] | None:
    xs: list[float] = []
    ys: list[float] = []
    for obj in mesh_objects:
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            screen = world_to_camera_view(bpy.context.scene, camera, world)
            if screen.z <= 0.0:
                continue
            xs.append(screen.x)
            ys.append(screen.y)
    if not xs or not ys:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def purge_scene() -> None:
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh, do_unlink=True)
    for camera in list(bpy.data.cameras):
        bpy.data.cameras.remove(camera, do_unlink=True)
    for light in list(bpy.data.lights):
        bpy.data.lights.remove(light, do_unlink=True)


def append_drone(
    index: int,
    camera: bpy.types.Object,
    size_min_pct: float,
    size_max_pct: float,
    glb_model_path: Path,
) -> bpy.types.Object:
    rng = random.Random(7300 + index)
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0.0, 0.0, 0.0))
    controller = bpy.context.object
    controller.name = "Drone_Controller"
    drone_mat = bpy.data.materials.new("Drone_Silhouette")
    drone_mat.use_nodes = True
    bsdf = drone_mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.06, 0.06, 0.065, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.85
        bsdf.inputs["Specular IOR Level"].default_value = 0.1

    hotspot_mat = bpy.data.materials.new("Drone_Hotspot")
    hotspot_mat.use_nodes = True
    hotspot_nodes = hotspot_mat.node_tree.nodes
    hotspot_bsdf = hotspot_nodes.get("Principled BSDF")
    if hotspot_bsdf:
        hotspot_bsdf.inputs["Base Color"].default_value = (0.94, 0.94, 0.94, 1.0)
        hotspot_bsdf.inputs["Emission Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        hotspot_bsdf.inputs["Emission Strength"].default_value = 15.0
        hotspot_bsdf.inputs["Roughness"].default_value = 0.2

    imported_before = set(bpy.data.objects.keys())
    bpy.ops.import_scene.gltf(filepath=str(glb_model_path))
    imported_objects = [bpy.data.objects[name] for name in bpy.data.objects.keys() if name not in imported_before]
    mesh_objects = [obj for obj in imported_objects if obj.type == "MESH"]

    mins = Vector((1e9, 1e9, 1e9))
    maxs = Vector((-1e9, -1e9, -1e9))
    for obj in mesh_objects:
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            mins.x = min(mins.x, world.x)
            mins.y = min(mins.y, world.y)
            mins.z = min(mins.z, world.z)
            maxs.x = max(maxs.x, world.x)
            maxs.y = max(maxs.y, world.y)
            maxs.z = max(maxs.z, world.z)
    center = (mins + maxs) * 0.5

    for obj in imported_objects:
        world_matrix = obj.matrix_world.copy()
        obj.parent = controller
        obj.matrix_parent_inverse = controller.matrix_world.inverted()
        obj.matrix_world = world_matrix
        obj.location -= center
        if obj.type == "MESH":
            if not obj.data.materials:
                obj.data.materials.append(drone_mat)

    hotspot_anchor = Vector((0.01, 0.02, 0.02))

    # Small emissive hotspot and thin flare bars mimic distant IR/camera bloom.
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=16,
        ring_count=8,
        radius=0.03 + rng.uniform(-0.004, 0.004),
        location=(
            hotspot_anchor.x,
            hotspot_anchor.y,
            hotspot_anchor.z + rng.uniform(-0.01, 0.01),
        ),
    )
    hotspot = bpy.context.object
    hotspot.parent = controller
    hotspot.data.materials.clear()
    hotspot.data.materials.append(hotspot_mat)
    hotspot.scale = (
        1.15 + rng.uniform(-0.15, 0.15),
        1.15 + rng.uniform(-0.15, 0.15),
        0.9 + rng.uniform(-0.1, 0.1),
    )

    flare_specs = [
        (
            (hotspot_anchor.x, hotspot_anchor.y, hotspot_anchor.z - 0.004),
            (0.22 + rng.uniform(-0.03, 0.03), 0.004, 0.004),
            math.radians(rng.uniform(-6.0, 6.0)),
        ),
        (
            (hotspot_anchor.x, hotspot_anchor.y, hotspot_anchor.z - 0.002),
            (0.008, 0.09 + rng.uniform(-0.015, 0.015), 0.004),
            math.radians(90.0 + rng.uniform(-8.0, 8.0)),
        ),
    ]
    for location, scale, angle in flare_specs:
        bpy.ops.mesh.primitive_cube_add(location=location, rotation=(0.0, 0.0, angle))
        flare = bpy.context.object
        flare.parent = controller
        flare.data.materials.clear()
        flare.data.materials.append(hotspot_mat)
        flare.scale = scale

    size_bias = 1.05 if size_max_pct <= 20.0 else 1.10
    target_size_min = (size_min_pct / 100.0) * size_bias
    target_size_max = (size_max_pct / 100.0) * size_bias
    edge_margin = min(0.38, target_size_max * 0.7 + 0.04)
    desired_x, desired_y = sample_screen_zone(rng, edge_margin)
    target_x = (desired_x[0] + desired_x[1]) * 0.5
    target_y = (desired_y[0] + desired_y[1]) * 0.5
    best_score = float("inf")
    best_transform: tuple[tuple[float, float, float], tuple[float, float, float], float] | None = None

    candidate_meshes = [child for child in controller.children_recursive if child.type == "MESH"]

    for _ in range(160):
        location, rotation, scale = sample_drone_transform(rng, size_min_pct, size_max_pct)
        controller.location = location
        controller.rotation_euler = rotation
        controller.scale = (scale, scale, scale)
        bpy.context.view_layer.update()
        bbox = projected_bbox(camera, candidate_meshes)
        if bbox is None:
            continue
        x0, y0, x1, y1 = bbox
        box_w = x1 - x0
        box_h = y1 - y0
        box_size = max(box_w, box_h)
        center_x = (x0 + x1) * 0.5
        center_y = (y0 + y1) * 0.5
        visible = x1 >= 0.0 and x0 <= 1.0 and y1 >= 0.0 and y0 <= 1.0
        size_mid = (target_size_min + target_size_max) * 0.5
        size_score = abs(box_size - size_mid) * 4.5
        pos_score = abs(center_x - target_x) + abs(center_y - target_y)
        score = pos_score + size_score
        if visible and score < best_score:
            best_score = score
            best_transform = (location, rotation, scale)
        if (
            visible
            and desired_x[0] <= center_x <= desired_x[1]
            and desired_y[0] <= center_y <= desired_y[1]
            and target_size_min <= box_size <= target_size_max
        ):
            best_transform = (location, rotation, scale)
            break

    if best_transform is None:
        best_transform = sample_drone_transform(rng, size_min_pct, size_max_pct)

    location, rotation, scale = best_transform
    controller.location = location
    controller.rotation_euler = rotation
    controller.scale = (scale, scale, scale)
    return controller


def tint_drone_materials() -> None:
    gray = (0.18, 0.18, 0.19, 1.0)
    for mat in bpy.data.materials:
        if mat.name == "Drone_Hotspot":
            continue
        if not mat.use_nodes:
            mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if not bsdf:
            continue
        bsdf.inputs["Base Color"].default_value = gray
        bsdf.inputs["Roughness"].default_value = 0.72
        bsdf.inputs["Specular IOR Level"].default_value = 0.22


def create_camera() -> bpy.types.Object:
    bpy.ops.object.camera_add(location=(0.0, -300.0, 80.0))
    camera = bpy.context.object
    camera.name = "Camera_REMOTE_REFERENCE_1000"
    target = Vector((0.0, 0.0, 145.0))
    direction = target - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = 120.0
    camera.data.sensor_width = 36.0
    camera.data.dof.use_dof = True
    camera.data.dof.focus_distance = (camera.location - target).length
    camera.data.dof.aperture_fstop = 11.0
    bpy.context.scene.camera = camera
    return camera


def create_sky_plane(camera: bpy.types.Object) -> bpy.types.Object:
    return camera


def create_fill_light() -> None:
    bpy.ops.object.light_add(type="SUN", location=(0.0, -200.0, 250.0))
    light = bpy.context.object
    light.rotation_euler = (math.radians(55.0), math.radians(0.0), math.radians(-20.0))
    light.data.energy = 1.15
    light.data.angle = math.radians(10.0)


def setup_world(index: int) -> None:
    rng = random.Random(5200 + index)
    world = bpy.context.scene.world or bpy.data.worlds.new("World")
    bpy.context.scene.world = world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    bg = nodes.get("Background")
    if bg:
        base = rng.uniform(0.58, 0.72)
        bg.inputs["Color"].default_value = (base, base, base + rng.uniform(0.01, 0.03), 1.0)
        bg.inputs["Strength"].default_value = rng.uniform(0.55, 0.9)


def create_cloud_material(name: str, rng: random.Random, opacity: float) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "NONE"
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    mix_shader = nodes.new("ShaderNodeMixShader")
    transparent = nodes.new("ShaderNodeBsdfTransparent")
    principled = nodes.new("ShaderNodeBsdfPrincipled")
    texcoord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    broad_noise = nodes.new("ShaderNodeTexNoise")
    detail_noise = nodes.new("ShaderNodeTexNoise")
    breakup_noise = nodes.new("ShaderNodeTexNoise")
    mix_primary = nodes.new("ShaderNodeMixRGB")
    mix_secondary = nodes.new("ShaderNodeMixRGB")
    color_ramp = nodes.new("ShaderNodeValToRGB")
    alpha_ramp = nodes.new("ShaderNodeValToRGB")
    alpha_bw = nodes.new("ShaderNodeRGBToBW")
    alpha_mul = nodes.new("ShaderNodeMath")

    output.location = (900, 0)
    mix_shader.location = (700, 0)
    principled.location = (480, -100)
    transparent.location = (480, 90)
    alpha_mul.location = (500, 130)
    alpha_bw.location = (300, 130)
    color_ramp.location = (260, -120)
    alpha_ramp.location = (260, 120)
    mix_secondary.location = (60, 0)
    mix_primary.location = (-140, -10)
    broad_noise.location = (-560, 100)
    detail_noise.location = (-560, -50)
    breakup_noise.location = (-560, -220)
    mapping.location = (-790, 0)
    texcoord.location = (-980, 0)

    links.new(mix_shader.outputs["Shader"], output.inputs["Surface"])
    links.new(transparent.outputs["BSDF"], mix_shader.inputs[1])
    links.new(principled.outputs["BSDF"], mix_shader.inputs[2])
    links.new(alpha_mul.outputs["Value"], mix_shader.inputs["Fac"])
    links.new(alpha_ramp.outputs["Color"], alpha_bw.inputs["Color"])
    links.new(alpha_bw.outputs["Val"], alpha_mul.inputs[0])
    links.new(color_ramp.outputs["Color"], principled.inputs["Base Color"])
    links.new(texcoord.outputs["UV"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], broad_noise.inputs["Vector"])
    links.new(mapping.outputs["Vector"], detail_noise.inputs["Vector"])
    links.new(mapping.outputs["Vector"], breakup_noise.inputs["Vector"])
    links.new(broad_noise.outputs["Fac"], mix_primary.inputs["Color1"])
    links.new(detail_noise.outputs["Fac"], mix_primary.inputs["Color2"])
    links.new(mix_primary.outputs["Color"], mix_secondary.inputs["Color1"])
    links.new(breakup_noise.outputs["Fac"], mix_secondary.inputs["Color2"])
    links.new(mix_secondary.outputs["Color"], color_ramp.inputs["Fac"])
    links.new(mix_secondary.outputs["Color"], alpha_ramp.inputs["Fac"])

    mapping.inputs["Scale"].default_value = (
        rng.uniform(1.8, 3.1),
        rng.uniform(1.2, 2.4),
        1.0,
    )
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, rng.uniform(-0.8, 0.8))

    for node, scale, detail, roughness, distortion in (
        (broad_noise, rng.uniform(3.0, 4.8), 4.0, 0.55, 0.08),
        (detail_noise, rng.uniform(10.0, 16.0), 10.0, 0.52, 0.16),
        (breakup_noise, rng.uniform(5.0, 8.0), 2.0, 0.45, 0.04),
    ):
        node.noise_dimensions = "4D"
        node.inputs["Scale"].default_value = scale
        node.inputs["Detail"].default_value = detail
        node.inputs["Roughness"].default_value = roughness
        node.inputs["Distortion"].default_value = distortion
        node.inputs["W"].default_value = rng.uniform(-6.0, 6.0)

    mix_primary.blend_type = "MULTIPLY"
    mix_primary.inputs["Fac"].default_value = 0.45
    mix_secondary.blend_type = "SCREEN"
    mix_secondary.inputs["Fac"].default_value = 0.18

    dark = rng.uniform(0.48, 0.58)
    mid = rng.uniform(0.66, 0.76)
    high = rng.uniform(0.84, 0.93)
    color_ramp.color_ramp.elements[0].position = 0.34
    color_ramp.color_ramp.elements[0].color = (dark, dark, dark + 0.01, 1.0)
    color_ramp.color_ramp.elements[1].position = 0.72
    color_ramp.color_ramp.elements[1].color = (high, high, high + 0.02, 1.0)
    color_ramp.color_ramp.elements.new(0.54).color = (mid, mid, mid + 0.01, 1.0)

    alpha_ramp.color_ramp.elements[0].position = 0.43
    alpha_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    alpha_ramp.color_ramp.elements[1].position = 0.76
    alpha_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    alpha_ramp.color_ramp.elements.new(0.59).color = (0.72, 0.72, 0.72, 1.0)

    alpha_mul.operation = "MULTIPLY"
    alpha_mul.inputs[1].default_value = opacity

    principled.inputs["Roughness"].default_value = 1.0
    principled.inputs["Specular IOR Level"].default_value = 0.0
    principled.inputs["Emission Strength"].default_value = 0.02
    return mat


def create_cloud_background(index: int, camera: bpy.types.Object) -> list[bpy.types.Object]:
    rng = random.Random(9100 + index)
    cam_quat = camera.matrix_world.to_quaternion()
    forward = cam_quat @ Vector((0.0, 0.0, -1.0))
    right = cam_quat @ Vector((1.0, 0.0, 0.0))
    up = cam_quat @ Vector((0.0, 1.0, 0.0))

    layers = [
        (650.0, 0.0, -22.0, 520.0, 180.0, 0.82),
        (760.0, -130.0, 82.0, 360.0, 128.0, 0.74),
        (780.0, 150.0, 102.0, 320.0, 120.0, 0.68),
        (880.0, 0.0, 158.0, 760.0, 220.0, 0.62),
        (980.0, -210.0, -138.0, 480.0, 150.0, 0.56),
    ]

    cloud_planes: list[bpy.types.Object] = []
    for layer_id, (distance, offset_x, offset_y, width, height, opacity) in enumerate(layers, start=1):
        center = (
            camera.location
            + forward * rng.uniform(distance * 0.92, distance * 1.08)
            + right * rng.uniform(offset_x - 35.0, offset_x + 35.0)
            + up * rng.uniform(offset_y - 24.0, offset_y + 24.0)
        )
        bpy.ops.mesh.primitive_plane_add(size=1.0, location=center)
        plane = bpy.context.object
        plane.name = f"CloudPlane_{layer_id:02d}"
        plane.rotation_euler = (camera.location - plane.location).to_track_quat("Z", "Y").to_euler()
        plane.scale = (
            rng.uniform(width * 0.88, width * 1.12),
            rng.uniform(height * 0.86, height * 1.14),
            1.0,
        )
        plane.data.materials.clear()
        plane.data.materials.append(create_cloud_material(plane.name + "_Mat", rng, opacity))
        cloud_planes.append(plane)
    return cloud_planes


def set_object_visibility(obj: bpy.types.Object, visible: bool) -> None:
    obj.hide_render = not visible
    for child in obj.children_recursive:
        child.hide_render = not visible


def set_cloud_visibility(cloud_planes: list[bpy.types.Object], visible: bool) -> None:
    for plane in cloud_planes:
        plane.hide_render = not visible


def configure_cycles_device() -> str:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 96
    scene.cycles.preview_samples = 32
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.cycles.transparent_max_bounces = 4

    cycles_addon = bpy.context.preferences.addons.get("cycles")
    if cycles_addon is None:
        print("cycles_device=CPU (cycles addon missing)")
        return "CPU"

    prefs = cycles_addon.preferences
    for device_type in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            prefs.compute_device_type = device_type
            prefs.get_devices()
        except Exception:
            continue

        devices = list(getattr(prefs, "devices", []))
        gpu_found = False
        for device in devices:
            is_cpu = getattr(device, "type", "") == "CPU"
            device.use = not is_cpu
            gpu_found = gpu_found or not is_cpu
            print(f"cycles_probe name={device.name} type={device.type} use={device.use}")

        if gpu_found:
            scene.cycles.device = "GPU"
            print(f"cycles_device={device_type}")
            return device_type

    print("cycles_device=CPU")
    return "CPU"


def setup_render(out_render: Path) -> None:
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 1
    scene.frame_set(1)
    scene.render.resolution_x = RESOLUTION
    scene.render.resolution_y = RESOLUTION
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(out_render)
    scene.render.film_transparent = True
    scene.render.use_motion_blur = False
    configure_cycles_device()
    try:
        scene.view_settings.view_transform = "Filmic"
    except TypeError:
        scene.view_settings.view_transform = "Standard"
    try:
        scene.view_settings.look = "None"
    except TypeError:
        pass
    scene.view_settings.exposure = 0.25
    scene.view_settings.gamma = 0.95


def main() -> None:
    args = parse_args()
    layer_dir = Path(args.layer_dir)
    glb_model_path = Path(args.glb_model)
    if not glb_model_path.exists():
        raise FileNotFoundError(f"glb model not found: {glb_model_path}")
    out_blend, out_background, out_render = output_paths(args.index, layer_dir)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    purge_scene()
    setup_render(out_render)
    setup_world(args.index)
    camera = create_camera()
    drone = append_drone(args.index, camera, args.size_min_pct, args.size_max_pct, glb_model_path)
    tint_drone_materials()
    create_sky_plane(camera)
    cloud_planes = create_cloud_background(args.index, camera)
    create_fill_light()
    bpy.context.view_layer.update()
    if args.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))
    if not out_background.exists():
        set_object_visibility(drone, False)
        set_cloud_visibility(cloud_planes, True)
        bpy.context.scene.render.filepath = str(out_background)
        bpy.context.scene.render.film_transparent = False
        bpy.ops.render.render(write_still=True)
    set_object_visibility(drone, True)
    set_cloud_visibility(cloud_planes, False)
    bpy.context.scene.render.filepath = str(out_render)
    bpy.context.scene.render.film_transparent = True
    bpy.ops.render.render(write_still=True)
    if args.save_blend:
        print(f"blend={out_blend}")
    print(f"render_background={out_background}")
    print(f"render_layer={out_render}")


if __name__ == "__main__":
    main()

