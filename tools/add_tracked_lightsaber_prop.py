import json
import os
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector


REPO = Path("/Users/tokij.stroem/Projects/the-winds-of-hulda")
RECORDING = REPO / "freemocap/sessions/recording_sessions/session_imports_2026-06-05/recording_IMG_7569"
TRACKING_JSON = RECORDING / "prop_tracking_red_lightsaber.json"
BODY_NPY = RECORDING / "output_data/mediapipe_body_3d_xyz.npy"

BASE_BLEND = Path(
    os.environ.get(
        "LIGHTSABER_BASE_BLEND",
        REPO / "freemocap/sessions/modal_results/recording_IMG_7569_hulda/hulda_recording_IMG_7569.blend",
    )
)
OUT_BLEND = Path(
    os.environ.get(
        "LIGHTSABER_OUT_BLEND",
        REPO / "freemocap/sessions/modal_results/recording_IMG_7569_hulda/hulda_recording_IMG_7569_lightsaber.blend",
    )
)

LEFT_WRIST = 15
RIGHT_WRIST = 16
LEFT_SHOULDER = 11
RIGHT_SHOULDER = 12
LEFT_HIP = 23
RIGHT_HIP = 24


def make_material(name, color, emission=False):
    material = bpy.data.materials.new(name)
    material.diffuse_color = color
    if emission:
        material.use_nodes = True
        nodes = material.node_tree.nodes
        bsdf = nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = color
            bsdf.inputs["Emission Color"].default_value = color
            bsdf.inputs["Emission Strength"].default_value = 4.0
    return material


def cylinder_between(name, radius, material):
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=radius, depth=1.0, location=(0, 0, 0))
    obj = bpy.context.object
    obj.name = name
    obj.data.name = f"{name}_Mesh"
    obj.data.materials.append(material)
    return obj


def set_cylinder_transform(obj, start, end):
    start = Vector(start)
    end = Vector(end)
    direction = end - start
    length = max(direction.length, 0.001)
    center = (start + end) * 0.5
    obj.location = center
    obj.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
    obj.scale = (1.0, 1.0, length)


def main():
    bpy.ops.wm.open_mainfile(filepath=str(BASE_BLEND))
    scene = bpy.context.scene
    armature = bpy.data.objects["Armature"]
    body = np.load(BODY_NPY)
    tracking = json.loads(TRACKING_JSON.read_text())
    frames = tracking["frames"]

    scene.frame_start = 1
    scene.frame_end = len(frames)

    scene.frame_set(1)
    bpy.context.view_layer.update()
    target_left_shoulder = armature.matrix_world @ armature.pose.bones["mixamorig:LeftArm"].matrix.translation
    target_right_shoulder = armature.matrix_world @ armature.pose.bones["mixamorig:RightArm"].matrix.translation
    target_hips = armature.matrix_world @ armature.pose.bones["mixamorig:Hips"].matrix.translation
    target_shoulder_width = (target_left_shoulder - target_right_shoulder).length

    first = body[0]
    source_origin = (first[LEFT_HIP] + first[RIGHT_HIP]) * 0.5
    source_shoulder_width = np.linalg.norm(first[LEFT_SHOULDER] - first[RIGHT_SHOULDER])
    scale = target_shoulder_width / source_shoulder_width if source_shoulder_width > 0 else 1.0

    def convert_source_xz(source_xz):
        source_x, source_z = source_xz
        rel_x = (source_x - source_origin[0]) * scale
        rel_z = (source_z - source_origin[2]) * scale
        return target_hips + Vector((float(rel_x), 0.0, float(-rel_z)))

    red = make_material("Tracked_Lightsaber_Red_Emission", (1.0, 0.02, 0.0, 1.0), emission=True)
    hilt_mat = make_material("Tracked_Lightsaber_Hilt", (0.08, 0.08, 0.08, 1.0), emission=False)
    blade = cylinder_between("Tracked_Red_Lightsaber_Blade", 0.025, red)
    glow = cylinder_between("Tracked_Red_Lightsaber_Glow", 0.055, red)
    hilt = cylinder_between("Tracked_Red_Lightsaber_Hilt", 0.045, hilt_mat)
    glow.display_type = "WIRE"

    light = bpy.data.objects.new("Tracked_Red_Lightsaber_Light", bpy.data.lights.new("Tracked_Red_Lightsaber_Light", "POINT"))
    light.data.color = (1.0, 0.05, 0.0)
    light.data.energy = 120.0
    light.data.shadow_soft_size = 1.0
    scene.collection.objects.link(light)

    for frame_record in frames:
        frame = int(frame_record["frame"])
        idx = frame - 1
        side = frame_record.get("side", "right")
        wrist_index = LEFT_WRIST if side == "left" else RIGHT_WRIST
        handle_source = body[idx, wrist_index, [0, 2]]
        tip_source = np.array(frame_record["tip_source_xz"], dtype=np.float64)

        handle = convert_source_xz(handle_source)
        tip = convert_source_xz(tip_source)
        direction = tip - handle
        if direction.length < 0.35:
            if direction.length < 0.001:
                direction = Vector((0.0, 0.0, 1.0))
            tip = handle + direction.normalized() * 0.75
        elif direction.length > 1.35:
            tip = handle + direction.normalized() * 1.35

        hilt_end = handle - (tip - handle).normalized() * 0.18
        scene.frame_set(frame)
        set_cylinder_transform(blade, handle, tip)
        set_cylinder_transform(glow, handle, tip)
        set_cylinder_transform(hilt, hilt_end, handle)
        light.location = (handle + tip) * 0.5

        for obj in (blade, glow, hilt, light):
            obj.keyframe_insert(data_path="location", frame=frame)
            obj.keyframe_insert(data_path="rotation_euler", frame=frame)
            obj.keyframe_insert(data_path="scale", frame=frame)

    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    print(
        {
            "saved": str(OUT_BLEND),
            "frames": len(frames),
            "tracked": sum(1 for frame in frames if frame.get("tracked")),
            "interpolated": sum(1 for frame in frames if frame.get("interpolated")),
            "side_counts": tracking.get("side_counts"),
        }
    )


if __name__ == "__main__":
    main()
