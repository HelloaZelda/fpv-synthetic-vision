from pathlib import Path

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parent
BLEND = ROOT / "drone" / "Drone_rotor_rigged.blend"
OUT = ROOT / "drone" / "rotor_rig_preview.png"

bpy.ops.wm.open_mainfile(filepath=str(BLEND))

for obj in bpy.context.scene.objects:
    obj.select_set(False)

armature = bpy.data.objects.get("Drone_Rotor_Rig")
if armature:
    armature.show_in_front = True
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature

red = bpy.data.materials.new("Preview_Rotor_Axis_Red")
red.diffuse_color = (1.0, 0.04, 0.02, 1.0)
green = bpy.data.materials.new("Preview_Rotor_Axis_Green")
green.diffuse_color = (0.02, 0.75, 0.18, 1.0)

rotor_centers = [
    ((-0.0467, -0.0714, 0.0630), red),
    ((-0.0467, 0.1391, 0.0630), green),
    ((0.1656, -0.0714, 0.0630), green),
    ((0.1656, 0.1391, 0.0630), red),
]

for idx, (center, mat) in enumerate(rotor_centers):
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.0038, depth=0.12, location=center)
    axis = bpy.context.object
    axis.name = f"Preview_Rotor_Bone_Axis_{idx}"
    axis.data.materials.append(mat)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.009, location=(center[0], center[1], center[2] + 0.062))
    tip = bpy.context.object
    tip.name = f"Preview_Rotor_Bone_Tip_{idx}"
    tip.data.materials.append(mat)

bpy.ops.object.light_add(type="AREA", location=(0, -1.2, 1.4))
light = bpy.context.object
light.name = "Preview_Key_Light"
light.data.energy = 450
light.data.size = 1.3

bpy.ops.object.camera_add(location=(0.42, -0.68, 0.38))
camera = bpy.context.object
target = Vector((0.06, 0.035, 0.035))
direction = target - camera.location
camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
camera.data.lens = 70
camera.data.dof.use_dof = True
camera.data.dof.focus_distance = (camera.location - target).length
camera.data.dof.aperture_fstop = 8
bpy.context.scene.camera = camera

scene = bpy.context.scene
scene.frame_set(12)
scene.render.resolution_x = 1400
scene.render.resolution_y = 1000
scene.render.film_transparent = False
scene.world = scene.world or bpy.data.worlds.new("Preview_World")
scene.world.color = (0.78, 0.82, 0.86)
try:
    scene.render.engine = "BLENDER_EEVEE_NEXT"
except TypeError:
    scene.render.engine = "BLENDER_EEVEE"

scene.render.filepath = str(OUT)
bpy.ops.render.render(write_still=True)
print(f"preview={OUT}")
