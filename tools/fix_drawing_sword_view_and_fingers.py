import math
import os

import bpy
from mathutils import Vector


REPO = "/Users/tokij.stroem/Projects/the-winds-of-hulda"
BLEND = os.path.join(REPO, "hulda_drawing_sword_obi_mixamo.blend")
BACKUP_BLEND = os.path.join(REPO, "hulda_drawing_sword_obi_mixamo_unfixed.blend")

FINGER_NAMES = [
    f"mixamorig:{side}Hand{finger}{joint}"
    for side in ("Left", "Right")
    for finger in ("Thumb", "Index", "Middle", "Ring", "Pinky")
    for joint in (1, 2, 3, 4)
]

FRAME_STEP = 4


def action_fcurves(action):
    if hasattr(action, "fcurves"):
        return list(action.fcurves)

    curves = []
    for layer in action.layers:
        for strip in layer.strips:
            for channelbag in strip.channelbags:
                curves.extend(channelbag.fcurves)
    return curves


def zero_bad_finger_transforms(action):
    zeroed_location = 0
    reset_scale = 0

    for fcurve in action_fcurves(action):
        data_path = fcurve.data_path
        is_finger = any(f'pose.bones["{name}"]' in data_path for name in FINGER_NAMES)
        if not is_finger:
            continue

        if data_path.endswith(".location"):
            for key in fcurve.keyframe_points:
                key.co.y = 0.0
                key.handle_left.y = 0.0
                key.handle_right.y = 0.0
            fcurve.update()
            zeroed_location += 1

        if data_path.endswith(".scale"):
            for key in fcurve.keyframe_points:
                key.co.y = 1.0
                key.handle_left.y = 1.0
                key.handle_right.y = 1.0
            fcurve.update()
            reset_scale += 1

    return zeroed_location, reset_scale


def look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def bone_world(armature, bone_name):
    return armature.matrix_world @ armature.pose.bones[bone_name].matrix.translation


def collect_animation_points(scene, armature):
    points = []
    sample_bones = [
        "mixamorig:Hips",
        "mixamorig:Spine2",
        "mixamorig:Head",
        "mixamorig:LeftHand",
        "mixamorig:RightHand",
        "mixamorig:LeftFoot",
        "mixamorig:RightFoot",
        "mixamorig:LeftToeBase",
        "mixamorig:RightToeBase",
    ]
    sword_objects = [
        obj
        for obj in bpy.data.objects
        if obj.name.startswith("Rod_") and obj.type in {"MESH", "CURVE", "EMPTY"}
    ]

    for frame in range(scene.frame_start, scene.frame_end + 1, FRAME_STEP):
        scene.frame_set(frame)
        for bone_name in sample_bones:
            if bone_name in armature.pose.bones:
                points.append(bone_world(armature, bone_name))
        for obj in sword_objects:
            points.append(obj.matrix_world.translation.copy())
            if hasattr(obj, "bound_box"):
                for corner in obj.bound_box:
                    points.append(obj.matrix_world @ Vector(corner))

    scene.frame_set(scene.frame_start)
    return points


def ensure_overview_camera(scene, armature):
    points = collect_animation_points(scene, armature)
    if not points:
        raise RuntimeError("Could not collect animation points for camera framing")

    min_v = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    max_v = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    center = (min_v + max_v) * 0.5

    camera = bpy.data.objects.get("Camera_Animation_Overview")
    if camera is None:
        camera_data = bpy.data.cameras.new("Camera_Animation_Overview")
        camera = bpy.data.objects.new("Camera_Animation_Overview", camera_data)
        scene.collection.objects.link(camera)

    camera.animation_data_clear()
    camera.constraints.clear()
    camera.data.type = "ORTHO"
    camera.data.clip_end = 1000.0
    camera.location = center + Vector((5.0, -8.0, 4.2))
    look_at(camera, center + Vector((0.0, 0.0, 0.35)))

    aspect = scene.render.resolution_x / scene.render.resolution_y
    max_x = 0.0
    max_y = 0.0
    inv = camera.matrix_world.inverted()
    for point in points:
        local = inv @ point
        max_x = max(max_x, abs(local.x))
        max_y = max(max_y, abs(local.y))

    camera.data.ortho_scale = max(max_y * 2.0, (max_x * 2.0) / aspect) * 1.18
    scene.camera = camera

    return camera, center, min_v, max_v


def set_linear_interpolation(obj):
    if not obj.animation_data or not obj.animation_data.action:
        return

    for fcurve in action_fcurves(obj.animation_data.action):
        for key in fcurve.keyframe_points:
            key.interpolation = "LINEAR"


def ensure_follow_camera(scene, armature):
    target = bpy.data.objects.get("Camera_Follow_Target")
    if target is None:
        target = bpy.data.objects.new("Camera_Follow_Target", None)
        scene.collection.objects.link(target)

    camera = bpy.data.objects.get("Camera_Animation_Follow")
    if camera is None:
        camera_data = bpy.data.cameras.new("Camera_Animation_Follow")
        camera = bpy.data.objects.new("Camera_Animation_Follow", camera_data)
        scene.collection.objects.link(camera)

    target.animation_data_clear()
    camera.animation_data_clear()
    camera.constraints.clear()
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 3.2
    camera.data.clip_end = 1000.0

    offset = Vector((3.2, -5.2, 2.5))
    for frame in range(scene.frame_start, scene.frame_end + 1, FRAME_STEP):
        scene.frame_set(frame)
        hips = bone_world(armature, "mixamorig:Hips")
        spine = bone_world(armature, "mixamorig:Spine2")
        right_hand = bone_world(armature, "mixamorig:RightHand")
        follow_point = (hips * 0.45) + (spine * 0.45) + (right_hand * 0.10)
        follow_point.z += 0.35

        target.location = follow_point
        camera.location = follow_point + offset
        look_at(camera, follow_point + Vector((0.0, 0.0, 0.15)))
        target.keyframe_insert(data_path="location", frame=frame)
        camera.keyframe_insert(data_path="location", frame=frame)
        camera.keyframe_insert(data_path="rotation_euler", frame=frame)

    set_linear_interpolation(target)
    set_linear_interpolation(camera)
    scene.camera = camera
    scene.frame_set(scene.frame_start)

    return camera, target


def main():
    print(f"Opening {BLEND}")
    bpy.ops.wm.open_mainfile(filepath=BLEND)

    if not os.path.exists(BACKUP_BLEND):
        print(f"Writing one-time backup {BACKUP_BLEND}")
        bpy.ops.wm.save_as_mainfile(filepath=BACKUP_BLEND)
        bpy.ops.wm.open_mainfile(filepath=BLEND)

    scene = bpy.context.scene
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.frame_start = 1
    scene.frame_end = 223

    armature = bpy.data.objects["Armature"]
    action = armature.animation_data.action
    zeroed_location, reset_scale = zero_bad_finger_transforms(action)
    print(f"Zeroed finger location curves: {zeroed_location}")
    print(f"Reset finger scale curves: {reset_scale}")

    overview_camera, center, min_v, max_v = ensure_overview_camera(scene, armature)
    follow_camera, follow_target = ensure_follow_camera(scene, armature)
    print("Overview camera:", overview_camera.name)
    print("Active follow camera:", follow_camera.name)
    print("Follow camera ortho scale:", round(follow_camera.data.ortho_scale, 4))
    print("Animation bounds min:", tuple(round(v, 4) for v in min_v))
    print("Animation bounds max:", tuple(round(v, 4) for v in max_v))

    scene.frame_set(scene.frame_start)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
    print(f"Saved fixed file: {BLEND}")


if __name__ == "__main__":
    main()
