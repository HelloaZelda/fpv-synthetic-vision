from __future__ import annotations

import math
from pathlib import Path

import bpy
from mathutils import Vector

import io_scene_fbx.import_fbx as import_fbx


ROOT = Path(__file__).resolve().parent
FBX = ROOT / "drone" / "source" / "Drone.fbx"
OUT_BLEND = ROOT / "drone" / "Drone_rotor_rigged.blend"
OUT_FBX = ROOT / "drone" / "source" / "Drone_rotor_rigged.fbx"

ROTOR_BONES = [
    ("rotor_left_rear", Vector((-0.0467, -0.0714, 0.0630)), -1),
    ("rotor_left_front", Vector((-0.0467, 0.1391, 0.0630)), 1),
    ("rotor_right_rear", Vector((0.1656, -0.0714, 0.0630)), 1),
    ("rotor_right_front", Vector((0.1656, 0.1391, 0.0630)), -1),
]

PROPELLER_MESHES = {
    "polySurface40": "rotor_left_rear",
    "polySurface45": "rotor_left_front",
    "polySurface47": "rotor_right_rear",
    "polySurface36": "rotor_right_front",
}

def skip_incompatible_light(_fbx_tmpl, _fbx_obj, _settings):
    return None


def import_drone() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    import_fbx.blen_read_light = skip_incompatible_light
    bpy.ops.import_scene.fbx(filepath=str(FBX), use_anim=False)


def create_rotor_armature() -> bpy.types.Object:
    bpy.ops.object.armature_add(enter_editmode=True, align="WORLD", location=(0, 0, 0))
    armature = bpy.context.object
    armature.name = "Drone_Rotor_Rig"
    armature.data.name = "Drone_Rotor_Armature"
    armature.show_in_front = True
    armature.data.display_type = "BBONE"

    bones = armature.data.edit_bones
    root = bones[0]
    root.name = "root"
    root.head = (0.06, 0.035, -0.04)
    root.tail = (0.06, 0.035, 0.11)

    for bone_name, center, _spin in ROTOR_BONES:
        bone = bones.new(bone_name)
        bone.head = center
        bone.tail = center + Vector((0, 0, 0.045))
        bone.parent = root
        bone.use_connect = False

    bpy.ops.object.mode_set(mode="OBJECT")
    return armature


def bind_object_to_bone(obj: bpy.types.Object, armature: bpy.types.Object, bone_name: str) -> None:
    world = obj.matrix_world.copy()
    obj.parent = armature
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    obj.matrix_world = world


def bind_rotors(armature: bpy.types.Object) -> None:
    for mesh_name, bone_name in PROPELLER_MESHES.items():
        obj = bpy.data.objects.get(mesh_name)
        if obj and obj.type == "MESH":
            bind_object_to_bone(obj, armature, bone_name)
            obj["rotor_binding"] = "spinning_propeller"


def animate_propeller_bones(armature: bpy.types.Object) -> None:
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 60
    bpy.context.view_layer.objects.active = armature
    armature.select_set(True)
    bpy.ops.object.mode_set(mode="POSE")

    for bone_name, _center, spin in ROTOR_BONES:
        pose_bone = armature.pose.bones[bone_name]
        pose_bone.rotation_mode = "XYZ"
        pose_bone.rotation_euler = (0, 0, 0)
        pose_bone.keyframe_insert(data_path="rotation_euler", frame=1)
        pose_bone.rotation_euler.y = spin * math.radians(360 * 12)
        pose_bone.keyframe_insert(data_path="rotation_euler", frame=60)

    bpy.ops.object.mode_set(mode="OBJECT")


def add_labels() -> None:
    for bone_name, center, _spin in ROTOR_BONES:
        empty = bpy.data.objects.new(f"{bone_name}_axis_marker", None)
        bpy.context.scene.collection.objects.link(empty)
        empty.empty_display_type = "SINGLE_ARROW"
        empty.empty_display_size = 0.035
        empty.location = center


def save_outputs() -> None:
    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    OUT_FBX.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.fbx(
        filepath=str(OUT_FBX),
        use_selection=False,
        add_leaf_bones=False,
        bake_anim=True,
        bake_anim_use_all_bones=True,
        bake_anim_use_nla_strips=False,
        bake_anim_use_all_actions=False,
        axis_forward="-Z",
        axis_up="Y",
    )


def main() -> None:
    import_drone()
    armature = create_rotor_armature()
    bind_rotors(armature)
    animate_propeller_bones(armature)
    add_labels()
    save_outputs()
    print(f"Saved {OUT_BLEND}")
    print(f"Saved {OUT_FBX}")


if __name__ == "__main__":
    main()
