from __future__ import annotations

from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector


REPO = Path("/Users/tokij.stroem/Projects/the-winds-of-hulda")
HULDA_BLEND = REPO / "hulda_drawing_sword_obi_mixamo.blend"
FREEMOCAP_BLEND = (
    REPO
    / "freemocap/sessions/modal_results/recording_IMG_7569_freemocap_artifacts/recording_IMG_7569_freemocap.blend"
)
OUT_BLEND = REPO / "hulda_freemocap_rig_ready.blend"

SOURCE_MIXAMO_RIG = "Armature"
DEFORM_RIG = "Hulda_FreeMoCap_Deform_Rig"
ACTION_NAME = "Hulda_FreeMoCap_Rig_Diagnostics"

BODY_MESHES = ("Mesh_0", "Alpha_Surface", "Alpha_Joints")
REFERENCE_SOURCE_RIG = "recording_IMG_7569_rig_Source_Reference"

MIXAMO_TO_FREEMOCAP_BONES = {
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
    "mixamorig:RightShoulder": "shoulder.R",
    "mixamorig:RightArm": "upper_arm.R",
    "mixamorig:RightForeArm": "forearm.R",
    "mixamorig:RightHand": "hand.R",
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
    "mixamorig:LeftUpLeg": "thigh.L",
    "mixamorig:LeftLeg": "shin.L",
    "mixamorig:LeftFoot": "foot.L",
    "mixamorig:LeftToeBase": "foot.L",
    "mixamorig:RightUpLeg": "thigh.R",
    "mixamorig:RightLeg": "shin.R",
    "mixamorig:RightFoot": "foot.R",
    "mixamorig:RightToeBase": "foot.R",
}

BONE_RENAMES = {
    "mixamorig:Hips": "pelvis",
    "mixamorig:Spine": "spine",
    "mixamorig:Spine1": "spine.001",
    "mixamorig:Spine2": "spine.002_hulda_extra",
    "mixamorig:Neck": "neck",
    "mixamorig:Head": "face",
    "mixamorig:LeftShoulder": "shoulder.L",
    "mixamorig:LeftArm": "upper_arm.L",
    "mixamorig:LeftForeArm": "forearm.L",
    "mixamorig:LeftHand": "hand.L",
    "mixamorig:LeftHandThumb1": "thumb.01.L",
    "mixamorig:LeftHandThumb2": "thumb.02.L",
    "mixamorig:LeftHandThumb3": "thumb.03.L",
    "mixamorig:LeftHandThumb4": "thumb.04.L_hulda_extra",
    "mixamorig:LeftHandIndex1": "f_index.01.L",
    "mixamorig:LeftHandIndex2": "f_index.02.L",
    "mixamorig:LeftHandIndex3": "f_index.03.L",
    "mixamorig:LeftHandIndex4": "f_index.04.L_hulda_extra",
    "mixamorig:LeftHandMiddle1": "f_middle.01.L",
    "mixamorig:LeftHandMiddle2": "f_middle.02.L",
    "mixamorig:LeftHandMiddle3": "f_middle.03.L",
    "mixamorig:LeftHandMiddle4": "f_middle.04.L_hulda_extra",
    "mixamorig:LeftHandRing1": "f_ring.01.L",
    "mixamorig:LeftHandRing2": "f_ring.02.L",
    "mixamorig:LeftHandRing3": "f_ring.03.L",
    "mixamorig:LeftHandRing4": "f_ring.04.L_hulda_extra",
    "mixamorig:LeftHandPinky1": "f_pinky.01.L",
    "mixamorig:LeftHandPinky2": "f_pinky.02.L",
    "mixamorig:LeftHandPinky3": "f_pinky.03.L",
    "mixamorig:LeftHandPinky4": "f_pinky.04.L_hulda_extra",
    "mixamorig:RightShoulder": "shoulder.R",
    "mixamorig:RightArm": "upper_arm.R",
    "mixamorig:RightForeArm": "forearm.R",
    "mixamorig:RightHand": "hand.R",
    "mixamorig:RightHandThumb1": "thumb.01.R",
    "mixamorig:RightHandThumb2": "thumb.02.R",
    "mixamorig:RightHandThumb3": "thumb.03.R",
    "mixamorig:RightHandThumb4": "thumb.04.R_hulda_extra",
    "mixamorig:RightHandIndex1": "f_index.01.R",
    "mixamorig:RightHandIndex2": "f_index.02.R",
    "mixamorig:RightHandIndex3": "f_index.03.R",
    "mixamorig:RightHandIndex4": "f_index.04.R_hulda_extra",
    "mixamorig:RightHandMiddle1": "f_middle.01.R",
    "mixamorig:RightHandMiddle2": "f_middle.02.R",
    "mixamorig:RightHandMiddle3": "f_middle.03.R",
    "mixamorig:RightHandMiddle4": "f_middle.04.R_hulda_extra",
    "mixamorig:RightHandRing1": "f_ring.01.R",
    "mixamorig:RightHandRing2": "f_ring.02.R",
    "mixamorig:RightHandRing3": "f_ring.03.R",
    "mixamorig:RightHandRing4": "f_ring.04.R_hulda_extra",
    "mixamorig:RightHandPinky1": "f_pinky.01.R",
    "mixamorig:RightHandPinky2": "f_pinky.02.R",
    "mixamorig:RightHandPinky3": "f_pinky.03.R",
    "mixamorig:RightHandPinky4": "f_pinky.04.R_hulda_extra",
    "mixamorig:LeftUpLeg": "thigh.L",
    "mixamorig:LeftLeg": "shin.L",
    "mixamorig:LeftFoot": "foot.L",
    "mixamorig:LeftToeBase": "toe.L_hulda_extra",
    "mixamorig:LeftToe_End": "toe_end.L_hulda_extra",
    "mixamorig:RightUpLeg": "thigh.R",
    "mixamorig:RightLeg": "shin.R",
    "mixamorig:RightFoot": "foot.R",
    "mixamorig:RightToeBase": "toe.R_hulda_extra",
    "mixamorig:RightToe_End": "toe_end.R_hulda_extra",
    "mixamorig:HeadTop_End": "head_top_hulda_extra",
}


def collection(name: str) -> bpy.types.Collection:
    existing = bpy.data.collections.get(name)
    if existing:
        return existing
    created = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(created)
    return created


def link_only(obj: bpy.types.Object, target: bpy.types.Collection) -> None:
    for source in list(obj.users_collection):
        source.objects.unlink(obj)
    target.objects.link(obj)


def duplicate_hulda_armature() -> bpy.types.Object:
    source = bpy.data.objects[SOURCE_MIXAMO_RIG]
    rig = source.copy()
    rig.data = source.data.copy()
    rig.name = DEFORM_RIG
    rig.data.name = f"{DEFORM_RIG}_ArmatureData"
    bpy.context.scene.collection.objects.link(rig)
    rig.animation_data_clear()
    rig.show_in_front = True
    rig["workflow_role"] = "Hulda-sized FreeMoCap-named deformation rig. Retarget FreeMoCap source motion onto this rig with rest-pose offsets."

    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for edit_bone in rig.data.edit_bones:
        edit_bone.name = f"TMP__{edit_bone.name}"
    for old_name, new_name in BONE_RENAMES.items():
        tmp_name = f"TMP__{old_name}"
        if tmp_name in rig.data.edit_bones:
            rig.data.edit_bones[tmp_name].name = new_name
    add_free_mocap_adapter_bones(rig)
    bpy.ops.object.mode_set(mode="OBJECT")

    for pose_bone in rig.pose.bones:
        pose_bone.rotation_mode = "QUATERNION"
        for constraint in list(pose_bone.constraints):
            pose_bone.constraints.remove(constraint)
    return rig


def add_bone_if_missing(
    rig: bpy.types.Object,
    name: str,
    parent_name: str,
    head: Vector,
    tail: Vector,
    connected: bool = False,
) -> None:
    bones = rig.data.edit_bones
    if name in bones:
        return
    bone = bones.new(name)
    bone.head = head
    bone.tail = tail if (tail - head).length > 0.001 else head + Vector((0.0, 0.01, 0.0))
    bone.parent = bones.get(parent_name)
    bone.use_connect = connected


def add_free_mocap_adapter_bones(rig: bpy.types.Object) -> None:
    bones = rig.data.edit_bones
    pelvis = bones["pelvis"]
    for side, sign in (("L", 1.0), ("R", -1.0)):
        thigh = bones[f"thigh.{side}"]
        hand = bones[f"hand.{side}"]
        thumb = bones[f"thumb.01.{side}"]
        index = bones[f"f_index.01.{side}"]
        middle = bones[f"f_middle.01.{side}"]
        ring = bones[f"f_ring.01.{side}"]
        pinky = bones[f"f_pinky.01.{side}"]
        foot = bones[f"foot.{side}"]

        add_bone_if_missing(rig, f"pelvis.{side}", "pelvis", pelvis.head, thigh.head, connected=False)
        thigh.parent = bones[f"pelvis.{side}"]
        thigh.use_connect = True

        add_bone_if_missing(rig, f"thumb.carpal.{side}", f"hand.{side}", hand.head, thumb.head, connected=False)
        add_bone_if_missing(rig, f"palm.01.{side}", f"hand.{side}", hand.head, index.head, connected=False)
        add_bone_if_missing(rig, f"palm.02.{side}", f"hand.{side}", hand.head, middle.head, connected=False)
        add_bone_if_missing(rig, f"palm.03.{side}", f"hand.{side}", hand.head, ring.head, connected=False)
        add_bone_if_missing(rig, f"palm.04.{side}", f"hand.{side}", hand.head, pinky.head, connected=False)

        heel_tail = foot.head + Vector((0.0, 0.05, -0.01))
        add_bone_if_missing(rig, f"heel.02.{side}", f"shin.{side}", foot.head, heel_tail, connected=False)

        for child_name, parent_name in (
            (f"thumb.01.{side}", f"thumb.carpal.{side}"),
            (f"f_index.01.{side}", f"palm.01.{side}"),
            (f"f_middle.01.{side}", f"palm.02.{side}"),
            (f"f_ring.01.{side}", f"palm.03.{side}"),
            (f"f_pinky.01.{side}", f"palm.04.{side}"),
        ):
            child = bones[child_name]
            child.parent = bones[parent_name]
            child.use_connect = False


def merge_vertex_group(obj: bpy.types.Object, source_name: str, target_name: str) -> bool:
    source = obj.vertex_groups.get(source_name)
    if source is None:
        return False
    target = obj.vertex_groups.get(target_name) or obj.vertex_groups.new(name=target_name)
    source_index = source.index
    for vertex in obj.data.vertices:
        for assignment in vertex.groups:
            if assignment.group == source_index:
                target.add([vertex.index], assignment.weight, "ADD")
                break
    obj.vertex_groups.remove(source)
    return True


def remap_body_weights(rig: bpy.types.Object) -> dict[str, dict[str, int | str]]:
    report: dict[str, dict[str, int | str]] = {}
    for name in BODY_MESHES:
        obj = bpy.data.objects.get(name)
        if obj is None:
            report[name] = {"status": "missing"}
            continue
        remapped = 0
        for source_group, target_group in MIXAMO_TO_FREEMOCAP_BONES.items():
            if merge_vertex_group(obj, source_group, target_group):
                remapped += 1
        for modifier in list(obj.modifiers):
            if modifier.type == "ARMATURE":
                modifier.object = rig
        if not any(modifier.type == "ARMATURE" for modifier in obj.modifiers):
            modifier = obj.modifiers.new("FreeMoCap Hulda Armature", "ARMATURE")
            modifier.object = rig
        obj.parent = rig
        obj.hide_viewport = False
        obj.hide_render = False
        weighted = sum(1 for vertex in obj.data.vertices if vertex.groups)
        report[name] = {
            "status": "existing_hulda_weights_remapped",
            "remapped_groups": remapped,
            "vertex_groups": len(obj.vertex_groups),
            "weighted_vertices": weighted,
            "total_vertices": len(obj.data.vertices),
        }
    return report


def hide_original_rigs(deform_rig: bpy.types.Object) -> None:
    for obj in bpy.data.objects:
        if obj.type == "ARMATURE" and obj is not deform_rig:
            obj.hide_viewport = True
            obj.hide_render = True
            obj["workflow_role"] = "Hidden source/reference armature; not the FreeMoCap deformation rig."


def keep_world_parent(obj: bpy.types.Object, parent: bpy.types.Object) -> None:
    world = obj.matrix_world.copy()
    obj.parent = parent
    obj.parent_type = "OBJECT"
    obj.parent_bone = ""
    obj.matrix_parent_inverse = parent.matrix_world.inverted()
    obj.matrix_world = world


def keep_world_bone_parent(obj: bpy.types.Object, armature: bpy.types.Object, bone_name: str) -> None:
    world = obj.matrix_world.copy()
    obj.parent = armature
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    obj.matrix_world = world


def attach_weapon_socket(rig: bpy.types.Object) -> None:
    sockets = collection("FreeMoCap_Weapon_Adapters")
    socket = bpy.data.objects.new("FMC_LeftHand_WeaponSocket", None)
    socket.empty_display_type = "ARROWS"
    socket.empty_display_size = 0.12
    bpy.context.scene.collection.objects.link(socket)
    link_only(socket, sockets)
    hand = rig.pose.bones["hand.L"]
    socket.location = rig.matrix_world @ hand.tail
    keep_world_bone_parent(socket, rig, "hand.L")
    socket["workflow_role"] = "Weapon adapter parented to FreeMoCap hand.L. Move/re-parent to hand.R for right-hand takes."

    weapon_collection = collection("Hulda_Weapon_Reference_Hidden")
    for obj in bpy.data.objects:
        if obj.name.startswith("Rod_") or obj.name.startswith("R_") or obj.name.startswith("IK_"):
            keep_world_parent(obj, socket)
            link_only(obj, weapon_collection)
            obj.hide_viewport = True
            obj.hide_render = True


def append_freemocap_reference() -> None:
    with bpy.data.libraries.load(str(FREEMOCAP_BLEND), link=False) as (data_from, data_to):
        data_to.objects = [name for name in data_from.objects if name == "recording_IMG_7569_rig"]
    ref_collection = collection("FreeMoCap_Source_Rig_Reference_Hidden")
    for obj in data_to.objects:
        if obj is None:
            continue
        obj.name = REFERENCE_SOURCE_RIG
        obj.hide_viewport = True
        obj.hide_render = True
        obj["workflow_role"] = "Hidden source rig from FreeMoCap export. Use as retarget source, not as Hulda deform rig."
        bpy.context.scene.collection.objects.link(obj)
        link_only(obj, ref_collection)


def reset_pose(rig: bpy.types.Object) -> None:
    for pose_bone in rig.pose.bones:
        pose_bone.location = (0.0, 0.0, 0.0)
        pose_bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pose_bone.scale = (1.0, 1.0, 1.0)


def rotate_pose_bone(rig: bpy.types.Object, bone_name: str, axis: str, radians: float) -> None:
    pose_bone = rig.pose.bones[bone_name]
    head = pose_bone.head.copy()
    rotation = Matrix.Rotation(radians, 4, axis)
    pose_bone.matrix = Matrix.Translation(head) @ rotation @ Matrix.Translation(-head) @ pose_bone.matrix


def rotate_pose_bone_local(rig: bpy.types.Object, bone_name: str, axis: tuple[float, float, float], radians: float) -> None:
    pose_bone = rig.pose.bones[bone_name]
    pose_bone.rotation_quaternion = Quaternion(axis, radians) @ pose_bone.rotation_quaternion


def key_pose(rig: bpy.types.Object, frame: int) -> None:
    for pose_bone in rig.pose.bones:
        pose_bone.keyframe_insert("location", frame=frame)
        pose_bone.keyframe_insert("rotation_quaternion", frame=frame)
        pose_bone.keyframe_insert("scale", frame=frame)


def make_diagnostic_action(rig: bpy.types.Object) -> None:
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 60
    rig.animation_data_create()
    action = bpy.data.actions.new(ACTION_NAME)
    action.use_fake_user = True
    rig.animation_data.action = action

    scene.frame_set(1)
    reset_pose(rig)
    key_pose(rig, 1)
    scene.timeline_markers.clear()
    scene.timeline_markers.new("Rest / Hulda FreeMoCap-named rig", frame=1)

    scene.frame_set(20)
    reset_pose(rig)
    rotate_pose_bone(rig, "upper_arm.L", "Y", -1.0)
    rotate_pose_bone(rig, "upper_arm.R", "Y", 1.0)
    bpy.context.view_layer.update()
    key_pose(rig, 20)
    scene.timeline_markers.new("Manual arms raised check", frame=20)

    scene.frame_set(40)
    reset_pose(rig)
    rotate_pose_bone(rig, "forearm.L", "Y", -1.2)
    rotate_pose_bone(rig, "forearm.R", "Y", 1.2)
    bpy.context.view_layer.update()
    key_pose(rig, 40)
    scene.timeline_markers.new("Manual elbows bent check", frame=40)

    scene.frame_set(60)
    reset_pose(rig)
    rotate_pose_bone_local(rig, "shin.L", (1.0, 0.0, 0.0), -1.1)
    rotate_pose_bone_local(rig, "shin.R", (1.0, 0.0, 0.0), -1.1)
    bpy.context.view_layer.update()
    key_pose(rig, 60)
    scene.timeline_markers.new("Manual knees bent check", frame=60)

    scene.frame_set(1)
    reset_pose(rig)


def set_camera(rig: bpy.types.Object) -> None:
    scene = bpy.context.scene
    target = bpy.data.objects.get("Character_Camera_Center")
    if target is None:
        target = bpy.data.objects.new("Character_Camera_Center", None)
        scene.collection.objects.link(target)
    target.constraints.clear()
    constraint = target.constraints.new(type="COPY_LOCATION")
    constraint.target = rig
    constraint.subtarget = "spine.001"
    constraint.target_space = constraint.owner_space = "WORLD"

    camera = bpy.data.objects.get("Camera_Character_Follow")
    if camera is None:
        camera = bpy.data.objects.new("Camera_Character_Follow", bpy.data.cameras.new("Camera_Character_Follow"))
        scene.collection.objects.link(camera)
    camera.parent = target
    camera.matrix_parent_inverse.identity()
    camera.location = (1.4, -2.8, 0.5)
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 1.15
    camera.constraints.clear()
    track = camera.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"
    scene.camera = camera


def add_readme(weight_report: dict[str, dict[str, int | str]]) -> None:
    text = bpy.data.texts.new("README_FreeMoCap_Hulda_Workflow")
    text.write(
        "Hulda FreeMoCap rig-ready file\n"
        "================================\n\n"
        "This file is a corrected rig-prep setup, not a baked FreeMoCap animation.\n"
        "Hulda_FreeMoCap_Deform_Rig is Hulda-sized and uses FreeMoCap-compatible bone names while preserving Hulda's existing deformation weights.\n"
        "The hidden FreeMoCap source rig is included only as a future retarget source/reference.\n\n"
        "Why this approach:\n"
        "- FreeMoCap's exported armature is a T-pose source/export rig driven by marker empties.\n"
        "- Binding Hulda directly to the recording-sized FreeMoCap rig with automatic weights produced detached parts.\n"
        "- This setup keeps Hulda's proven rest skeleton/weights and gives it FreeMoCap names for a proper rest-pose-aware retarget workflow.\n\n"
        "Diagnostic action frames:\n"
        "- 1: rest pose\n"
        "- 20: arms raised check\n"
        "- 40: elbows bent check\n"
        "- 60: knees bent check\n\n"
        f"Weight report: {weight_report}\n\n"
        "Still manual/next steps:\n"
        "- Retarget FreeMoCap source motion onto this rig with rest-pose offsets, Auto-Rig Pro Remap, Rigify, or equivalent.\n"
        "- Inspect shoulders, hips, wrists, fingers, robe/sleeves, and weapon socket after retargeting.\n"
        "- Keep the old Mixamo rigs hidden/reference-only; do not add direct FreeMoCap copy-rotation constraints to them.\n"
    )


def main() -> None:
    bpy.ops.wm.open_mainfile(filepath=str(HULDA_BLEND))
    rig = duplicate_hulda_armature()
    weight_report = remap_body_weights(rig)
    hide_original_rigs(rig)
    attach_weapon_socket(rig)
    append_freemocap_reference()
    make_diagnostic_action(rig)
    set_camera(rig)
    add_readme(weight_report)

    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.context.scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    print({"saved": str(OUT_BLEND), "rig": rig.name, "weight_report": weight_report})


if __name__ == "__main__":
    main()
