import os

import bpy


REPO = "/Users/tokij.stroem/Projects/the-winds-of-hulda"
BASE_BLEND = os.environ.get("FMC_BASE_BLEND", os.path.join(REPO, "hulda_drawing_sword_obi_mixamo.blend"))
BVH_PATH = os.environ.get("FMC_BVH_PATH", os.path.join(
    REPO,
    "freemocap",
    "sessions",
    "modal_results",
    "recording_13_26_39_gmt_2",
    "recording_13_26_39_gmt_2",
    "3d_models",
    "recording_13_26_39_gmt_2.bvh",
))
OUT_BLEND = os.environ.get("FMC_OUT_BLEND", os.path.join(REPO, "hulda_freemocap_recording_13_26_39.blend"))
ACTION_NAME = os.environ.get("FMC_ACTION_NAME", "Hulda_FreeMoCap_Recording_13_26_39")


BODY_MAP = {
    "mixamorig:Hips": "pelvis",
    "mixamorig:Spine": "spine",
    "mixamorig:Spine1": "spine.001",
    "mixamorig:Spine2": "spine.001",
    "mixamorig:Neck": "neck",
    "mixamorig:Head": "face",
    "mixamorig:LeftShoulder": "shoulder.L",
    "mixamorig:LeftArm": "upper_arm.L",
    "mixamorig:LeftForeArm": "forearm.L",
    "mixamorig:LeftHand": "hand.L",
    "mixamorig:RightShoulder": "shoulder.R",
    "mixamorig:RightArm": "upper_arm.R",
    "mixamorig:RightForeArm": "forearm.R",
    "mixamorig:RightHand": "hand.R",
    "mixamorig:LeftUpLeg": "thigh.L",
    "mixamorig:LeftLeg": "shin.L",
    "mixamorig:LeftFoot": "foot.L",
    "mixamorig:RightUpLeg": "thigh.R",
    "mixamorig:RightLeg": "shin.R",
    "mixamorig:RightFoot": "foot.R",
}


FINGER_MAP = {
    "mixamorig:LeftHandThumb1": "thumb.01.L",
    "mixamorig:LeftHandThumb2": "thumb.02.L",
    "mixamorig:LeftHandThumb3": "thumb.03.L",
    "mixamorig:LeftHandIndex1": "f_index.01.L",
    "mixamorig:LeftHandIndex2": "f_index.02.L",
    "mixamorig:LeftHandIndex3": "f_index.03.L",
    "mixamorig:LeftHandMiddle1": "f_middle.01.L",
    "mixamorig:LeftHandMiddle2": "f_middle.02.L",
    "mixamorig:LeftHandMiddle3": "f_middle.03.L",
    "mixamorig:LeftHandRing1": "f_ring.01.L",
    "mixamorig:LeftHandRing2": "f_ring.02.L",
    "mixamorig:LeftHandRing3": "f_ring.03.L",
    "mixamorig:LeftHandPinky1": "f_pinky.01.L",
    "mixamorig:LeftHandPinky2": "f_pinky.02.L",
    "mixamorig:LeftHandPinky3": "f_pinky.03.L",
    "mixamorig:RightHandThumb1": "thumb.01.R",
    "mixamorig:RightHandThumb2": "thumb.02.R",
    "mixamorig:RightHandThumb3": "thumb.03.R",
    "mixamorig:RightHandIndex1": "f_index.01.R",
    "mixamorig:RightHandIndex2": "f_index.02.R",
    "mixamorig:RightHandIndex3": "f_index.03.R",
    "mixamorig:RightHandMiddle1": "f_middle.01.R",
    "mixamorig:RightHandMiddle2": "f_middle.02.R",
    "mixamorig:RightHandMiddle3": "f_middle.03.R",
    "mixamorig:RightHandRing1": "f_ring.01.R",
    "mixamorig:RightHandRing2": "f_ring.02.R",
    "mixamorig:RightHandRing3": "f_ring.03.R",
    "mixamorig:RightHandPinky1": "f_pinky.01.R",
    "mixamorig:RightHandPinky2": "f_pinky.02.R",
    "mixamorig:RightHandPinky3": "f_pinky.03.R",
}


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


def bone_distance(armature, first, second):
    return (bone_world(armature, first) - bone_world(armature, second)).length


def hand_path_length(scene, armature, bone_name, frame_start, frame_end):
    total = 0.0
    previous = None
    for frame in range(frame_start, frame_end + 1, 10):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        current = bone_world(armature, bone_name)
        if previous is not None:
            total += (current - previous).length
        previous = current
    return total


def attach_weapon_to_hand(hand_side):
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

    for name in ("Rod_PinchRoot", "R_GripCorrect"):
        obj = bpy.data.objects.get(name)
        if obj:
            obj.hide_viewport = obj.hide_render = False
            for constraint in obj.constraints:
                constraint.influence = 1.0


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
        camera = bpy.data.objects.new(
            "Camera_Character_Follow", bpy.data.cameras.new("Camera_Character_Follow")
        )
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


def import_freemocap_bvh():
    before_objects = set(bpy.data.objects)
    before_actions = set(bpy.data.actions)
    bpy.ops.import_anim.bvh(
        filepath=BVH_PATH,
        global_scale=1.0,
        rotate_mode="NATIVE",
        axis_forward="-Z",
        axis_up="Y",
    )
    new_objects = [obj for obj in bpy.data.objects if obj not in before_objects]
    new_actions = [action for action in bpy.data.actions if action not in before_actions]
    source_armatures = [obj for obj in new_objects if obj.type == "ARMATURE"]
    if not source_armatures:
        raise RuntimeError("BVH import did not create an armature")
    source_armature = source_armatures[0]
    if source_armature.animation_data and source_armature.animation_data.action:
        source_action = source_armature.animation_data.action
    elif new_actions:
        source_action = new_actions[0]
    else:
        raise RuntimeError("BVH import did not create an action")
    return source_armature, source_action, new_objects


def main():
    bpy.ops.wm.open_mainfile(filepath=BASE_BLEND)
    target_armature = bpy.data.objects["Armature"]
    scene = bpy.context.scene

    source_armature, source_action, imported_objects = import_freemocap_bvh()
    frame_start = int(round(source_action.frame_range[0]))
    frame_end = int(round(source_action.frame_range[1]))
    scene.frame_start = frame_start
    scene.frame_end = frame_end

    scene.frame_set(frame_start)
    bpy.context.view_layer.update()
    target_scale = bone_distance(target_armature, "mixamorig:LeftArm", "mixamorig:LeftHand")
    source_scale = bone_distance(source_armature, "upper_arm.L", "hand.L")
    if source_scale > 0:
        source_armature.scale = (target_scale / source_scale,) * 3
        bpy.context.view_layer.update()

    target_armature.animation_data_clear()
    target_armature.location = (0.0, 0.0, 0.0)
    target_armature.rotation_euler = (0.0, 0.0, 0.0)
    target_armature.scale = (1.0, 1.0, 1.0)

    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    target_armature.select_set(True)
    bpy.context.view_layer.objects.active = target_armature
    bpy.ops.object.mode_set(mode="POSE")

    constrained = 0
    for target_bone, source_bone in {**BODY_MAP, **FINGER_MAP}.items():
        if target_bone not in target_armature.pose.bones or source_bone not in source_armature.pose.bones:
            continue
        pose_bone = target_armature.pose.bones[target_bone]
        constraint = pose_bone.constraints.new(type="COPY_ROTATION")
        constraint.name = "Retarget FreeMoCap"
        constraint.target = source_armature
        constraint.subtarget = source_bone
        constraint.target_space = "WORLD"
        constraint.owner_space = "WORLD"
        constraint.mix_mode = "REPLACE"
        constrained += 1

    hips = target_armature.pose.bones["mixamorig:Hips"]
    copy_location = hips.constraints.new(type="COPY_LOCATION")
    copy_location.name = "Retarget FreeMoCap root"
    copy_location.target = source_armature
    copy_location.subtarget = "pelvis"
    copy_location.target_space = "WORLD"
    copy_location.owner_space = "WORLD"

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

    baked_action = target_armature.animation_data.action
    baked_action.name = ACTION_NAME
    baked_action.use_fake_user = True
    clean_fingers(baked_action)

    left_path = hand_path_length(scene, target_armature, "mixamorig:LeftHand", frame_start, frame_end)
    right_path = hand_path_length(scene, target_armature, "mixamorig:RightHand", frame_start, frame_end)
    weapon_side = "Right" if right_path >= left_path else "Left"
    attach_weapon_to_hand(weapon_side)
    set_camera()

    ref_collection = bpy.data.collections.new("Reference_FreeMoCap_BVH")
    scene.collection.children.link(ref_collection)
    for obj in imported_objects:
        for collection in list(obj.users_collection):
            collection.objects.unlink(obj)
        ref_collection.objects.link(obj)
        obj.hide_viewport = obj.hide_render = True

    scene.timeline_markers.clear()
    scene.timeline_markers.new("FreeMoCap Recording 13:26:39", frame=frame_start)
    scene.frame_set(frame_start)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print("Saved", OUT_BLEND)
    print("Action", baked_action.name, tuple(round(v, 3) for v in baked_action.frame_range))
    print("Constrained bones", constrained)
    print("Source scale", tuple(round(v, 4) for v in source_armature.scale))
    print("Hand path lengths", "Left", round(left_path, 3), "Right", round(right_path, 3))
    print("Weapon attached to", weapon_side)


if __name__ == "__main__":
    main()
