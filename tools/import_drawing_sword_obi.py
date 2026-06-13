import os
import zipfile

import bpy


REPO = "/Users/tokij.stroem/Projects/the-winds-of-hulda"
SOURCE_BLEND = os.path.join(REPO, "hulda_grip_locked.blend")
OUT_BLEND = os.path.join(REPO, "hulda_drawing_sword_obi_mixamo.blend")
ZIP_PATH = "/Users/tokij.stroem/Downloads/Drawing_sword_Obi_Ani.zip"
EXTRACT_ROOT = os.path.join(REPO, "imports")
FBX_PATH = os.path.join(
    EXTRACT_ROOT,
    "Drawing_sword_Obi_Ani",
    "Drawing_sword_Obi_Ani_Mixamo.fbx",
)


def ensure_import_asset() -> None:
    os.makedirs(EXTRACT_ROOT, exist_ok=True)
    if os.path.exists(FBX_PATH):
        return

    print(f"Extracting {ZIP_PATH}")
    with zipfile.ZipFile(ZIP_PATH) as archive:
        archive.extractall(EXTRACT_ROOT)


def import_fbx_animation():
    try:
        bpy.ops.preferences.addon_enable(module="io_scene_fbx")
    except Exception as exc:
        print(f"FBX add-on enable note: {exc}")

    target_arm = bpy.data.objects.get("Armature")
    if target_arm is None or target_arm.type != "ARMATURE":
        raise RuntimeError("Could not find target Armature in base scene")

    bpy.ops.object.select_all(action="DESELECT")
    target_arm.select_set(True)
    bpy.context.view_layer.objects.active = target_arm
    if bpy.ops.object.mode_set.poll():
        bpy.ops.object.mode_set(mode="OBJECT")

    before_objects = set(bpy.data.objects)
    before_actions = set(bpy.data.actions)

    print(f"Importing {FBX_PATH}")
    bpy.ops.import_scene.fbx(
        filepath=FBX_PATH,
        use_anim=True,
        automatic_bone_orientation=False,
    )

    new_objects = [obj for obj in bpy.data.objects if obj not in before_objects]
    new_actions = [act for act in bpy.data.actions if act not in before_actions]
    imported_arms = [obj for obj in new_objects if obj.type == "ARMATURE"]

    print("Imported objects:", [(obj.name, obj.type) for obj in new_objects])
    print(
        "Imported actions:",
        [(act.name, tuple(round(v, 3) for v in act.frame_range)) for act in new_actions],
    )

    if not imported_arms:
        raise RuntimeError("FBX import did not create an armature")

    imported_arm = imported_arms[0]
    imported_action = (
        imported_arm.animation_data.action
        if imported_arm.animation_data and imported_arm.animation_data.action
        else None
    )
    if imported_action is None and new_actions:
        imported_action = new_actions[0]
    if imported_action is None:
        raise RuntimeError("FBX import did not create an animation action")

    target_bones = {bone.name for bone in target_arm.data.bones}
    import_bones = {bone.name for bone in imported_arm.data.bones}
    common = sorted(target_bones & import_bones)
    missing_on_target = sorted(import_bones - target_bones)

    print(f"Imported armature: {imported_arm.name}, bones={len(import_bones)}")
    print(f"Compatible bones: {len(common)} of {len(import_bones)}")
    if missing_on_target:
        print("Imported bones not on target:", missing_on_target[:25])
    if len(common) < 20:
        raise RuntimeError("Too few matching bones to safely assign the imported action")

    imported_action.name = "Magmar_Drawing_Sword_Obi_Mixamo"
    imported_action.use_fake_user = True

    target_arm.animation_data_create()
    target_arm.animation_data.action = imported_action
    target_arm["source_animation_fbx"] = FBX_PATH
    target_arm["source_animation_zip"] = ZIP_PATH

    ref_collection = bpy.data.collections.new("Reference_Drawing_sword_Obi_Ani_FBX")
    bpy.context.scene.collection.children.link(ref_collection)
    for obj in new_objects:
        for coll in list(obj.users_collection):
            coll.objects.unlink(obj)
        ref_collection.objects.link(obj)
        obj.hide_viewport = True
        obj.hide_render = True

    # The visible sword is already driven by right-hand helper targets in this scene.
    for name in [
        "Rod_PinchRoot",
        "R_GripCorrect",
        "R_GripOrient",
        "R_GripRoot_Target",
        "Rod_HandlePivot",
    ]:
        obj = bpy.data.objects.get(name)
        if obj is None:
            continue
        obj.hide_viewport = False
        obj.hide_render = False
        for constraint in obj.constraints:
            constraint.influence = 1.0

    scene = bpy.context.scene
    start = int(round(imported_action.frame_range[0]))
    end = int(round(imported_action.frame_range[1]))
    scene.frame_start = start
    scene.frame_end = end
    scene.frame_set(start)
    scene.timeline_markers.clear()
    scene.timeline_markers.new("Magmar Drawing Sword Obi - Mixamo", frame=start)

    bpy.ops.object.select_all(action="DESELECT")
    target_arm.select_set(True)
    bpy.context.view_layer.objects.active = target_arm

    print(f"Assigned action: {imported_action.name} {tuple(imported_action.frame_range)}")


def main() -> None:
    print(f"Opening base scene: {SOURCE_BLEND}")
    bpy.ops.wm.open_mainfile(filepath=SOURCE_BLEND)
    ensure_import_asset()
    import_fbx_animation()
    print(f"Saving playable scene: {OUT_BLEND}")
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print(f"Done: {OUT_BLEND}")


if __name__ == "__main__":
    main()
