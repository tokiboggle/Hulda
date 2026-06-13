import os
import zipfile

import bpy


REPO = "/Users/tokij.stroem/Projects/the-winds-of-hulda"
BASE_BLEND = os.path.join(REPO, "hulda_drawing_sword_obi_mixamo.blend")
OUT_BLEND = os.path.join(REPO, "hulda_spinning_sword_mixamo.blend")
ZIP_PATH = "/Users/tokij.stroem/Downloads/spinning_sword.zip"
EXTRACT_ROOT = os.path.join(REPO, "imports")
FBX_PATH = os.path.join(EXTRACT_ROOT, "spinning_sword", "spinning_sword_BoyFBX.fbx")
ACTION_NAME = "Magmar_Spinning_Sword_Mixamo"


def action_fcurves(action):
    if hasattr(action, "fcurves"):
        return list(action.fcurves)

    curves = []
    for layer in action.layers:
        for strip in layer.strips:
            for channelbag in strip.channelbags:
                curves.extend(channelbag.fcurves)
    return curves


def ensure_import_asset():
    os.makedirs(EXTRACT_ROOT, exist_ok=True)
    if os.path.exists(FBX_PATH):
        return

    with zipfile.ZipFile(ZIP_PATH) as archive:
        archive.extractall(EXTRACT_ROOT)


def remap_action_bone_paths(action, imported_armature, target_armature):
    target_bones = {bone.name for bone in target_armature.data.bones}
    biped_to_mixamo = {
        "Bip001 Pelvis": "mixamorig:Hips",
        "Bip001 Spine": "mixamorig:Spine",
        "Bip001 Spine1": "mixamorig:Spine1",
        "Bip001 Spine2": "mixamorig:Spine2",
        "Bip001 Neck": "mixamorig:Neck",
        "Bip001 Head": "mixamorig:Head",
        "Bip001 L Clavicle": "mixamorig:LeftShoulder",
        "Bip001 L UpperArm": "mixamorig:LeftArm",
        "Bip001 L Forearm": "mixamorig:LeftForeArm",
        "Bip001 L Hand": "mixamorig:LeftHand",
        "Bip001 R Clavicle": "mixamorig:RightShoulder",
        "Bip001 R UpperArm": "mixamorig:RightArm",
        "Bip001 R Forearm": "mixamorig:RightForeArm",
        "Bip001 R Hand": "mixamorig:RightHand",
        "Bip001 L Thigh": "mixamorig:LeftUpLeg",
        "Bip001 L Calf": "mixamorig:LeftLeg",
        "Bip001 L Foot": "mixamorig:LeftFoot",
        "Bip001 L Toe0": "mixamorig:LeftToeBase",
        "Bip001 R Thigh": "mixamorig:RightUpLeg",
        "Bip001 R Calf": "mixamorig:RightLeg",
        "Bip001 R Foot": "mixamorig:RightFoot",
        "Bip001 R Toe0": "mixamorig:RightToeBase",
    }
    finger_names = {
        "Finger0": "Thumb",
        "Finger1": "Index",
        "Finger2": "Middle",
        "Finger3": "Ring",
        "Finger4": "Pinky",
    }

    for side_short, side_long in (("L", "Left"), ("R", "Right")):
        for biped_finger, mixamo_finger in finger_names.items():
            biped_to_mixamo[f"Bip001 {side_short} {biped_finger}"] = (
                f"mixamorig:{side_long}Hand{mixamo_finger}1"
            )
            biped_to_mixamo[f"Bip001 {side_short} {biped_finger}1"] = (
                f"mixamorig:{side_long}Hand{mixamo_finger}2"
            )
            biped_to_mixamo[f"Bip001 {side_short} {biped_finger}2"] = (
                f"mixamorig:{side_long}Hand{mixamo_finger}3"
            )

    mapping = {}

    for bone in imported_armature.data.bones:
        source = bone.name
        if source in biped_to_mixamo and biped_to_mixamo[source] in target_bones:
            mapping[source] = biped_to_mixamo[source]
        elif source in target_bones:
            mapping[source] = source
        elif f"mixamorig:{source}" in target_bones:
            mapping[source] = f"mixamorig:{source}"
        elif source.startswith("mixamorig:") and source.split(":", 1)[1] in target_bones:
            mapping[source] = source.split(":", 1)[1]

    for fcurve in action_fcurves(action):
        for source, target in mapping.items():
            source_path = f'pose.bones["{source}"]'
            if source_path in fcurve.data_path:
                fcurve.data_path = fcurve.data_path.replace(source_path, f'pose.bones["{target}"]')
                break
        if fcurve.group:
            fcurve.group.name = mapping.get(fcurve.group.name, fcurve.group.name)

    return mapping


def clean_finger_channels(action):
    zeroed_location = 0
    reset_scale = 0

    for fcurve in action_fcurves(action):
        is_finger = any(
            token in fcurve.data_path
            for token in ("HandThumb", "HandIndex", "HandMiddle", "HandRing", "HandPinky")
        )
        if not is_finger:
            continue

        if fcurve.data_path.endswith(".location"):
            for key in fcurve.keyframe_points:
                key.co.y = 0.0
                key.handle_left.y = 0.0
                key.handle_right.y = 0.0
            fcurve.update()
            zeroed_location += 1
        elif fcurve.data_path.endswith(".scale"):
            for key in fcurve.keyframe_points:
                key.co.y = 1.0
                key.handle_left.y = 1.0
                key.handle_right.y = 1.0
            fcurve.update()
            reset_scale += 1

    return zeroed_location, reset_scale


def remove_object_transform_channels(action):
    removed = 0
    if hasattr(action, "fcurves"):
        for fcurve in list(action.fcurves):
            if not fcurve.data_path.startswith("pose.bones"):
                action.fcurves.remove(fcurve)
                removed += 1
        return removed

    for layer in action.layers:
        for strip in layer.strips:
            for channelbag in strip.channelbags:
                for fcurve in list(channelbag.fcurves):
                    if not fcurve.data_path.startswith("pose.bones"):
                        channelbag.fcurves.remove(fcurve)
                        removed += 1
    return removed


def scale_pose_location_channels(action, factor):
    scaled = 0
    for fcurve in action_fcurves(action):
        if not fcurve.data_path.startswith("pose.bones"):
            continue
        if not fcurve.data_path.endswith(".location"):
            continue
        for key in fcurve.keyframe_points:
            key.co.y *= factor
            key.handle_left.y *= factor
            key.handle_right.y *= factor
        fcurve.update()
        scaled += 1
    return scaled


def bone_world(armature, bone_name):
    return armature.matrix_world @ armature.pose.bones[bone_name].matrix.translation


def hand_path_length(scene, armature, bone_name, frame_start, frame_end):
    total = 0.0
    previous = None
    for frame in range(frame_start, frame_end + 1, 4):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        current = bone_world(armature, bone_name)
        if previous is not None:
            total += (current - previous).length
        previous = current
    return total


def attach_sword_to_hand(hand_side):
    armature = bpy.data.objects["Armature"]
    hand = f"mixamorig:{hand_side}Hand"
    index_tip = f"mixamorig:{hand_side}HandIndex4"
    thumb_tip = f"mixamorig:{hand_side}HandThumb4"

    bone_map = {
        "R_GripRoot_Target": hand,
        "R_GripOrient": hand,
        "Rod_HandlePivot": hand,
        "IK_IndexTip": hand,
        "IK_ThumbTip": hand,
        "R_IndexTip_Target": index_tip,
        "R_ThumbTip_Target": thumb_tip,
    }

    for obj_name, bone_name in bone_map.items():
        obj = bpy.data.objects.get(obj_name)
        if not obj:
            continue
        obj.parent = armature
        obj.parent_type = "BONE"
        obj.parent_bone = bone_name
        obj.hide_viewport = False
        obj.hide_render = False

    rod = bpy.data.objects.get("Rod_PinchRoot")
    if rod:
        rod.hide_viewport = False
        rod.hide_render = False
        for constraint in rod.constraints:
            constraint.influence = 1.0
            if constraint.type == "COPY_LOCATION":
                constraint.target = bpy.data.objects.get("R_GripRoot_Target")
            elif constraint.type == "COPY_ROTATION":
                constraint.target = bpy.data.objects.get("R_GripCorrect")


def set_follow_camera():
    scene = bpy.context.scene
    armature = bpy.data.objects["Armature"]

    target = bpy.data.objects.get("Character_Camera_Center")
    if target is None:
        target = bpy.data.objects.new("Character_Camera_Center", None)
        scene.collection.objects.link(target)
    target.animation_data_clear()
    for constraint in list(target.constraints):
        target.constraints.remove(constraint)
    target.empty_display_type = "SPHERE"
    target.empty_display_size = 0.2

    copy_location = target.constraints.new(type="COPY_LOCATION")
    copy_location.name = "Follow character center"
    copy_location.target = armature
    copy_location.subtarget = "mixamorig:Spine2"
    copy_location.target_space = "WORLD"
    copy_location.owner_space = "WORLD"

    camera = bpy.data.objects.get("Camera_Character_Follow")
    if camera is None:
        camera_data = bpy.data.cameras.new("Camera_Character_Follow")
        camera = bpy.data.objects.new("Camera_Character_Follow", camera_data)
        scene.collection.objects.link(camera)
    camera.animation_data_clear()
    for constraint in list(camera.constraints):
        camera.constraints.remove(constraint)

    camera.parent = target
    camera.matrix_parent_inverse.identity()
    camera.location = (2.0, -3.6, 1.15)
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 2.15
    camera.data.clip_start = 0.01
    camera.data.clip_end = 1000.0

    track = camera.constraints.new(type="TRACK_TO")
    track.name = "Look at character center"
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    scene.camera = camera


def main():
    ensure_import_asset()
    bpy.ops.wm.open_mainfile(filepath=BASE_BLEND)

    target_armature = bpy.data.objects["Armature"]
    before_objects = set(bpy.data.objects)

    try:
        bpy.ops.preferences.addon_enable(module="io_scene_fbx")
    except Exception:
        pass

    bpy.ops.import_scene.fbx(filepath=FBX_PATH, use_anim=True, automatic_bone_orientation=False)

    new_objects = [obj for obj in bpy.data.objects if obj not in before_objects]
    imported_armatures = [obj for obj in new_objects if obj.type == "ARMATURE"]
    if not imported_armatures:
        raise RuntimeError("FBX import did not create an armature")

    imported_armature = imported_armatures[0]
    imported_action = (
        imported_armature.animation_data.action
        if imported_armature.animation_data and imported_armature.animation_data.action
        else None
    )
    if imported_action is None:
        raise RuntimeError("FBX import did not create an action")

    if bpy.data.actions.get(ACTION_NAME):
        bpy.data.actions.remove(bpy.data.actions[ACTION_NAME])
    imported_action.name = ACTION_NAME
    imported_action.use_fake_user = True

    mapping = remap_action_bone_paths(imported_action, imported_armature, target_armature)
    removed_object_curves = remove_object_transform_channels(imported_action)
    scaled_pose_locations = scale_pose_location_channels(imported_action, 0.01)
    zeroed_location, reset_scale = clean_finger_channels(imported_action)

    target_armature.animation_data_create()
    target_armature.location = (0.0, 0.0, 0.0)
    target_armature.rotation_euler = (0.0, 0.0, 0.0)
    target_armature.scale = (1.0, 1.0, 1.0)
    target_armature.animation_data.action = imported_action

    scene = bpy.context.scene
    frame_start = int(round(imported_action.frame_range[0]))
    frame_end = int(round(imported_action.frame_range[1]))
    scene.frame_start = frame_start
    scene.frame_end = frame_end

    left_path = hand_path_length(scene, target_armature, "mixamorig:LeftHand", frame_start, frame_end)
    right_path = hand_path_length(scene, target_armature, "mixamorig:RightHand", frame_start, frame_end)
    sword_side = "Right" if right_path >= left_path else "Left"
    attach_sword_to_hand(sword_side)
    set_follow_camera()

    reference_collection = bpy.data.collections.new("Reference_Spinning_sword_FBX")
    scene.collection.children.link(reference_collection)
    for obj in new_objects:
        for collection in list(obj.users_collection):
            collection.objects.unlink(obj)
        reference_collection.objects.link(obj)
        obj.hide_viewport = True
        obj.hide_render = True

    for frame in (frame_start, (frame_start + frame_end) // 2, frame_end):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        rod = bpy.data.objects["Rod_PinchRoot"].matrix_world.translation
        hand = bone_world(target_armature, f"mixamorig:{sword_side}Hand")
        print(
            "FRAME",
            frame,
            "sword_side",
            sword_side,
            "rod_to_hand",
            round((rod - hand).length, 3),
        )

    scene.frame_set(frame_start)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print("Saved", OUT_BLEND)
    print("Action", imported_action.name, tuple(round(v, 3) for v in imported_action.frame_range))
    print("Mapped bones", len(mapping), "of", len(imported_armature.data.bones))
    print("Removed object transform curves", removed_object_curves)
    print("Scaled pose location curves", scaled_pose_locations)
    print("Hand path lengths", "Left", round(left_path, 3), "Right", round(right_path, 3))
    print("Sword attached to", sword_side)
    print("Cleaned finger curves", zeroed_location, reset_scale)


if __name__ == "__main__":
    main()
