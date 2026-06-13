from pathlib import Path

import bpy
from mathutils import Matrix


REPO = Path("/Users/tokij.stroem/Projects/the-winds-of-hulda")
FREEMOCAP_BLEND = REPO / "freemocap/sessions/modal_results/recording_IMG_7569_freemocap_artifacts/recording_IMG_7569_freemocap.blend"
HULDA_BLEND = REPO / "hulda_drawing_sword_obi_mixamo.blend"
OUT_BLEND = REPO / "hulda_freemocap_native_rig_ready.blend"


MIXAMO_TO_FREEMOCAP = {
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
    "mixamorig:LeftToeBase": "foot.L",
    "mixamorig:RightUpLeg": "thigh.R",
    "mixamorig:RightLeg": "shin.R",
    "mixamorig:RightFoot": "foot.R",
    "mixamorig:RightToeBase": "foot.R",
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


HULDA_OBJECT_PREFIXES = (
    "Mesh_0",
    "Alpha_Surface",
    "Alpha_Joints",
    "Rod_",
    "R_",
    "IK_",
)


def load_hulda_objects():
    with bpy.data.libraries.load(str(HULDA_BLEND), link=False) as (data_from, data_to):
        wanted = [
            name
            for name in data_from.objects
            if name in {"Armature", "Armature.001"}
            or name.startswith(HULDA_OBJECT_PREFIXES)
        ]
        data_to.objects = wanted

    imported = [obj for obj in data_to.objects if obj is not None]
    collection = bpy.data.collections.new("Hulda_Mesh_And_Weapon_On_FreeMoCap_Rig")
    bpy.context.scene.collection.children.link(collection)
    for obj in imported:
        collection.objects.link(obj)
    return imported


def bone_world(armature, bone_name):
    return armature.matrix_world @ armature.data.bones[bone_name].head_local


def fit_imported_objects(imported, source_armature, target_armature):
    source_left = bone_world(source_armature, "mixamorig:LeftArm")
    source_right = bone_world(source_armature, "mixamorig:RightArm")
    source_hips = bone_world(source_armature, "mixamorig:Hips")
    target_left = bone_world(target_armature, "upper_arm.L")
    target_right = bone_world(target_armature, "upper_arm.R")
    target_hips = bone_world(target_armature, "pelvis")

    source_width = (source_left - source_right).length
    target_width = (target_left - target_right).length
    scale = target_width / source_width if source_width else 1.0
    transform = Matrix.Translation(target_hips) @ Matrix.Scale(scale, 4) @ Matrix.Translation(-source_hips)

    for obj in imported:
        obj.matrix_world = transform @ obj.matrix_world
    return scale


def merge_vertex_group(obj, source_name, target_name):
    source_group = obj.vertex_groups.get(source_name)
    if source_group is None:
        return False
    target_group = obj.vertex_groups.get(target_name)
    if target_group is None:
        target_group = obj.vertex_groups.new(name=target_name)

    source_index = source_group.index
    for vertex in obj.data.vertices:
        for group in vertex.groups:
            if group.group == source_index:
                target_group.add([vertex.index], group.weight, "ADD")
                break

    obj.vertex_groups.remove(source_group)
    return True


def remap_mesh_to_freemocap(mesh_obj, target_armature):
    remapped = 0
    for source_name, target_name in MIXAMO_TO_FREEMOCAP.items():
        if target_name not in target_armature.data.bones:
            continue
        if merge_vertex_group(mesh_obj, source_name, target_name):
            remapped += 1

    for modifier in list(mesh_obj.modifiers):
        if modifier.type == "ARMATURE":
            mesh_obj.modifiers.remove(modifier)
    modifier = mesh_obj.modifiers.new("FreeMoCap Native Armature", "ARMATURE")
    modifier.object = target_armature
    mesh_obj.parent = target_armature
    mesh_obj["freemocap_vertex_groups_remapped"] = remapped
    return remapped


def attach_weapon_helpers(target_armature):
    for obj_name, bone_name in {
        "R_GripRoot_Target": "hand.R",
        "R_GripOrient": "hand.R",
        "Rod_HandlePivot": "hand.R",
        "IK_IndexTip": "hand.R",
        "IK_ThumbTip": "hand.R",
        "R_IndexTip_Target": "f_index.03.R",
        "R_ThumbTip_Target": "thumb.03.R",
    }.items():
        obj = bpy.data.objects.get(obj_name)
        if not obj or bone_name not in target_armature.data.bones:
            continue
        obj.parent = target_armature
        obj.parent_type = "BONE"
        obj.parent_bone = bone_name
        obj.hide_viewport = obj.hide_render = False


def add_readme(remap_counts, fit_scale):
    text = bpy.data.texts.new("README_FreeMoCap_Native_Hulda_Rig")
    text.write(
        "FreeMoCap-native Hulda rig setup\\n"
        "================================\\n\\n"
        "This file uses the FreeMoCap exported armature as the character animation rig.\\n"
        "Hulda mesh vertex groups were remapped from mixamorig:* names to FreeMoCap bone names.\\n"
        "This is intended as a better starting point than retargeting FreeMoCap motion onto the Mixamo rig.\\n\\n"
        f"Fit scale applied from Hulda Mixamo rest rig to FreeMoCap rig: {fit_scale:.4f}\\n"
        f"Vertex group remap counts: {remap_counts}\\n\\n"
        "Manual cleanup checklist:\\n"
        "1. Inspect mesh deformation in pose/rest around shoulders, hips, wrists, and fingers.\\n"
        "2. Use Weight Paint on Mesh_0 / Alpha_Surface / Alpha_Joints against recording_IMG_7569_rig.\\n"
        "3. Keep FreeMoCap bone names; future recordings can reuse this rig/bone naming.\\n"
        "4. Parent weapon grip helpers to hand.R or hand.L depending on the performance.\\n"
    )


def main():
    bpy.ops.wm.open_mainfile(filepath=str(FREEMOCAP_BLEND))
    target_armature = bpy.data.objects["recording_IMG_7569_rig"]
    imported = load_hulda_objects()
    source_armature = bpy.data.objects.get("Armature")
    if source_armature is None:
        raise RuntimeError("Could not import Hulda source Armature for fitting")

    fit_scale = fit_imported_objects(imported, source_armature, target_armature)
    remap_counts = {}
    for mesh_name in ("Mesh_0", "Alpha_Surface", "Alpha_Joints"):
        mesh_obj = bpy.data.objects.get(mesh_name)
        if mesh_obj:
            remap_counts[mesh_name] = remap_mesh_to_freemocap(mesh_obj, target_armature)

    source_armature.name = "Reference_Mixamo_Armature_Hidden"
    source_armature.hide_viewport = source_armature.hide_render = True
    source_armature["purpose"] = "Reference only: original Hulda Mixamo rig used for fit/remap."
    source_armature_2 = bpy.data.objects.get("Armature.001")
    if source_armature_2:
        source_armature_2.name = "Reference_Mixamo_Armature_001_Hidden"
        source_armature_2.hide_viewport = source_armature_2.hide_render = True

    target_armature.name = "Hulda_FreeMoCap_Native_Rig"
    target_armature["rig_source"] = "FreeMoCap Blender export recording_IMG_7569_rig"
    target_armature["character_mesh"] = "Hulda mesh remapped from Mixamo vertex groups"
    attach_weapon_helpers(target_armature)
    add_readme(remap_counts=remap_counts, fit_scale=fit_scale)

    bpy.context.scene.frame_set(bpy.context.scene.frame_start)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    print(
        {
            "saved": str(OUT_BLEND),
            "rig": target_armature.name,
            "fit_scale": fit_scale,
            "remap_counts": remap_counts,
            "bones": len(target_armature.data.bones),
        }
    )


if __name__ == "__main__":
    main()
