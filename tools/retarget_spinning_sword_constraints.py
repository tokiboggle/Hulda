import os
import zipfile

import bpy


REPO = "/Users/tokij.stroem/Projects/the-winds-of-hulda"
BASE_BLEND = os.path.join(REPO, "hulda_drawing_sword_obi_mixamo.blend")
OUT_BLEND = os.path.join(REPO, "hulda_spinning_sword_mixamo.blend")
ZIP_PATH = "/Users/tokij.stroem/Downloads/spinning_sword.zip"
FBX_PATH = os.path.join(REPO, "imports", "spinning_sword", "spinning_sword_BoyFBX.fbx")
ACTION_NAME = "Magmar_Spinning_Sword_Mixamo"


BODY_MAP = {
    "mixamorig:Hips": "Bip001 Pelvis",
    "mixamorig:Spine": "Bip001 Spine",
    "mixamorig:Spine1": "Bip001 Spine1",
    "mixamorig:Spine2": "Bip001 Spine2",
    "mixamorig:Neck": "Bip001 Neck",
    "mixamorig:Head": "Bip001 Head",
    "mixamorig:LeftShoulder": "Bip001 L Clavicle",
    "mixamorig:LeftArm": "Bip001 L UpperArm",
    "mixamorig:LeftForeArm": "Bip001 L Forearm",
    "mixamorig:LeftHand": "Bip001 L Hand",
    "mixamorig:RightShoulder": "Bip001 R Clavicle",
    "mixamorig:RightArm": "Bip001 R UpperArm",
    "mixamorig:RightForeArm": "Bip001 R Forearm",
    "mixamorig:RightHand": "Bip001 R Hand",
    "mixamorig:LeftUpLeg": "Bip001 L Thigh",
    "mixamorig:LeftLeg": "Bip001 L Calf",
    "mixamorig:LeftFoot": "Bip001 L Foot",
    "mixamorig:LeftToeBase": "Bip001 L Toe0",
    "mixamorig:RightUpLeg": "Bip001 R Thigh",
    "mixamorig:RightLeg": "Bip001 R Calf",
    "mixamorig:RightFoot": "Bip001 R Foot",
    "mixamorig:RightToeBase": "Bip001 R Toe0",
}


def ensure_import_asset():
    os.makedirs(os.path.dirname(FBX_PATH), exist_ok=True)
    if os.path.exists(FBX_PATH):
        return
    with zipfile.ZipFile(ZIP_PATH) as archive:
        archive.extractall(os.path.join(REPO, "imports"))


def action_fcurves(action):
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    curves = []
    for layer in action.layers:
        for strip in layer.strips:
            for channelbag in strip.channelbags:
                curves.extend(channelbag.fcurves)
    return curves


def clean_fingers(action):
    for fcurve in action_fcurves(action):
        is_finger = any(
            token in fcurve.data_path
            for token in ("HandThumb", "HandIndex", "HandMiddle", "HandRing", "HandPinky")
        )
        if not is_finger:
            continue
        if fcurve.data_path.endswith(".location"):
            for key in fcurve.keyframe_points:
                key.co.y = key.handle_left.y = key.handle_right.y = 0.0
            fcurve.update()
        elif fcurve.data_path.endswith(".scale"):
            for key in fcurve.keyframe_points:
                key.co.y = key.handle_left.y = key.handle_right.y = 1.0
            fcurve.update()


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


def attach_sword(hand_side):
    armature = bpy.data.objects["Armature"]
    hand = f"mixamorig:{hand_side}Hand"
    index_tip = f"mixamorig:{hand_side}HandIndex4"
    thumb_tip = f"mixamorig:{hand_side}HandThumb4"
    for obj_name, bone_name in {
        "R_GripRoot_Target": hand,
        "R_GripOrient": hand,
        "Rod_HandlePivot": hand,
        "IK_IndexTip": hand,
        "IK_ThumbTip": hand,
        "R_IndexTip_Target": index_tip,
        "R_ThumbTip_Target": thumb_tip,
    }.items():
        obj = bpy.data.objects.get(obj_name)
        if obj:
            obj.parent = armature
            obj.parent_type = "BONE"
            obj.parent_bone = bone_name
            obj.hide_viewport = obj.hide_render = False


def set_camera():
    scene = bpy.context.scene
    armature = bpy.data.objects["Armature"]
    target = bpy.data.objects.get("Character_Camera_Center")
    if target is None:
        target = bpy.data.objects.new("Character_Camera_Center", None)
        scene.collection.objects.link(target)
    target.animation_data_clear()
    for constraint in list(target.constraints):
        target.constraints.remove(constraint)
    constraint = target.constraints.new(type="COPY_LOCATION")
    constraint.target = armature
    constraint.subtarget = "mixamorig:Spine2"
    constraint.target_space = constraint.owner_space = "WORLD"

    camera = bpy.data.objects.get("Camera_Character_Follow")
    if camera is None:
        camera = bpy.data.objects.new("Camera_Character_Follow", bpy.data.cameras.new("Camera_Character_Follow"))
        scene.collection.objects.link(camera)
    camera.animation_data_clear()
    for constraint in list(camera.constraints):
        camera.constraints.remove(constraint)
    camera.parent = target
    camera.matrix_parent_inverse.identity()
    camera.location = (2.0, -3.6, 1.15)
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 2.15
    track = camera.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"
    scene.camera = camera


def main():
    ensure_import_asset()
    bpy.ops.wm.open_mainfile(filepath=BASE_BLEND)
    target_arm = bpy.data.objects["Armature"]
    before_objects = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=FBX_PATH, use_anim=True, automatic_bone_orientation=False)
    new_objects = [obj for obj in bpy.data.objects if obj not in before_objects]
    source_arm = next(obj for obj in new_objects if obj.type == "ARMATURE")
    source_action = source_arm.animation_data.action
    frame_start = int(round(source_action.frame_range[0]))
    frame_end = int(round(source_action.frame_range[1]))

    bpy.context.scene.frame_start = frame_start
    bpy.context.scene.frame_end = frame_end
    target_arm.animation_data_clear()
    target_arm.location = (0.0, 0.0, 0.0)
    target_arm.rotation_euler = (0.0, 0.0, 0.0)
    target_arm.scale = (1.0, 1.0, 1.0)

    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    target_arm.select_set(True)
    bpy.context.view_layer.objects.active = target_arm
    bpy.ops.object.mode_set(mode="POSE")

    constrained = 0
    for target_bone, source_bone in BODY_MAP.items():
        if target_bone not in target_arm.pose.bones or source_bone not in source_arm.pose.bones:
            continue
        pose_bone = target_arm.pose.bones[target_bone]
        constraint = pose_bone.constraints.new(type="COPY_ROTATION")
        constraint.name = "Retarget spinning sword"
        constraint.target = source_arm
        constraint.subtarget = source_bone
        constraint.target_space = "WORLD"
        constraint.owner_space = "WORLD"
        constraint.mix_mode = "REPLACE"
        constrained += 1

    bpy.ops.nla.bake(
        frame_start=frame_start,
        frame_end=frame_end,
        step=1,
        only_selected=False,
        visual_keying=True,
        clear_constraints=True,
        clear_parents=False,
        use_current_action=False,
        bake_types={"POSE"},
    )
    bpy.ops.object.mode_set(mode="OBJECT")
    baked_action = target_arm.animation_data.action
    baked_action.name = ACTION_NAME
    baked_action.use_fake_user = True
    clean_fingers(baked_action)

    scene = bpy.context.scene
    left_path = hand_path_length(scene, target_arm, "mixamorig:LeftHand", frame_start, frame_end)
    right_path = hand_path_length(scene, target_arm, "mixamorig:RightHand", frame_start, frame_end)
    sword_side = "Right" if right_path >= left_path else "Left"
    attach_sword(sword_side)
    set_camera()

    ref_collection = bpy.data.collections.new("Reference_Spinning_sword_FBX")
    scene.collection.children.link(ref_collection)
    for obj in new_objects:
        for collection in list(obj.users_collection):
            collection.objects.unlink(obj)
        ref_collection.objects.link(obj)
        obj.hide_viewport = obj.hide_render = True

    scene.frame_set(frame_start)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print("Saved", OUT_BLEND)
    print("Constrained bones", constrained)
    print("Action", baked_action.name, tuple(round(v, 3) for v in baked_action.frame_range))
    print("Hand path lengths", "Left", round(left_path, 3), "Right", round(right_path, 3))
    print("Sword attached to", sword_side)


if __name__ == "__main__":
    main()
