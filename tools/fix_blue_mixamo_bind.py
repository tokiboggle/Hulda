"""Fix Alpha_Surface/Alpha_Joints binding to the 65-bone Mixamo finger rig."""
from __future__ import annotations

import sys

import bpy


BLEND_PATH = "/Users/tokij.stroem/Projects/the-winds-of-hulda/hulda_freemocap_IMG_7583_mixamo_retarget.blend"
SCREENSHOT_PATH = "/Users/tokij.stroem/Projects/the-winds-of-hulda/hulda_freemocap_IMG_7583_mixamo_retarget_frame150.png"
VERIFY_FRAME = 150
RIG_NAME = "magmar_finger_rigged"
BLUE_MESHES = ("Alpha_Surface", "Alpha_Joints")
# Blue Mixamo mannequin mesh data is ~100x; was bound via Armature.001 at 0.01 scale.
BLUE_MESH_SCALE = 0.01
HIDE_OBJECTS = (
    "recording_IMG_7583_rig",
    "skelly_mesh",
    "Mesh_0",
)
HIDE_PREFIXES = (
    "recording_IMG_7583_",
)
HIDE_SUFFIXES = (
    "_bone_mesh",
)
# FreeMoCap body marker empties (not rig/prop empties).
MARKER_EMPTY_NAMES = {
    "chest_center", "head_center", "hip_center", "left_ankle", "left_elbow", "left_heel",
    "left_hip", "left_index", "left_knee", "left_pinky", "left_shoulder", "left_thumb",
    "left_wrist", "mouth_left", "mouth_right", "neck_center", "nose", "right_ankle",
    "right_elbow", "right_ear", "right_eye", "right_eye_inner", "right_eye_outer",
    "right_foot_index", "right_heel", "right_hip", "right_index", "right_knee",
    "right_pinky", "right_shoulder", "right_thumb", "right_wrist", "trunk_center",
    "left_eye", "left_eye_inner", "left_eye_outer", "left_foot_index",
    "left_hand_index", "left_hand_middle", "left_hand_pinky", "left_hand_ring",
    "left_hand_thumb", "left_hand_wrist", "right_hand_index", "right_hand_middle",
    "right_hand_pinky", "right_hand_ring", "right_hand_thumb", "right_hand_wrist",
}


def find_rig() -> bpy.types.Object:
    rig = bpy.data.objects.get(RIG_NAME)
    if rig and rig.type == "ARMATURE":
        return rig
    arm = bpy.data.objects.get("Armature")
    if arm and arm.type == "ARMATURE" and len(arm.data.bones) == 65:
        arm.name = RIG_NAME
        return arm
    for obj in bpy.data.objects:
        if obj.type == "ARMATURE" and len(obj.data.bones) == 65:
            obj.name = RIG_NAME
            return obj
    raise RuntimeError("65-bone Mixamo finger rig not found")


def ensure_armature_modifier(mesh: bpy.types.Object, rig: bpy.types.Object) -> None:
    arm_mods = [m for m in mesh.modifiers if m.type == "ARMATURE"]
    if not arm_mods:
        mod = mesh.modifiers.new(name=RIG_NAME, type="ARMATURE")
        mod.object = rig
        return
    for mod in arm_mods:
        mod.object = rig
        mod.name = RIG_NAME


def parent_mesh_to_rig(mesh: bpy.types.Object, rig: bpy.types.Object) -> None:
    mesh.scale = (BLUE_MESH_SCALE, BLUE_MESH_SCALE, BLUE_MESH_SCALE)
    mesh.parent = rig
    mesh.parent_type = "OBJECT"
    mesh.matrix_parent_inverse = rig.matrix_world.inverted()


def should_hide(obj: bpy.types.Object) -> bool:
    if obj.name in HIDE_OBJECTS:
        return True
    if any(obj.name.startswith(prefix) for prefix in HIDE_PREFIXES):
        return True
    if any(obj.name.endswith(suffix) for suffix in HIDE_SUFFIXES):
        return True
    if obj.type == "EMPTY" and (
        obj.name in MARKER_EMPTY_NAMES
        or obj.name.startswith(("left_hand_", "right_hand_"))
    ):
        return True
    return False


def hide_clutter() -> None:
    for obj in bpy.data.objects:
        if should_hide(obj):
            obj.hide_set(True)
            obj.hide_viewport = True


def show_blue_character() -> None:
    for name in BLUE_MESHES:
        obj = bpy.data.objects.get(name)
        if obj:
            obj.hide_set(False)
            obj.hide_viewport = False


def verify_vertex_groups(mesh: bpy.types.Object, rig: bpy.types.Object) -> list[str]:
    bone_names = {b.name for b in rig.data.bones}
    return sorted(vg.name for vg in mesh.vertex_groups if vg.name not in bone_names)


def render_verification(rig: bpy.types.Object) -> None:
    bpy.context.scene.frame_set(VERIFY_FRAME)
    if rig.animation_data and rig.animation_data.action:
        bpy.context.scene.frame_start = int(rig.animation_data.action.frame_range[0])
        bpy.context.scene.frame_end = int(rig.animation_data.action.frame_range[1])

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.filepath = SCREENSHOT_PATH

    cam = bpy.data.objects.get("Camera")
    if cam is None:
        bpy.ops.object.camera_add(location=(2.5, -2.5, 1.6))
        cam = bpy.context.active_object
        cam.rotation_euler = (1.1, 0.0, 0.8)
    scene.camera = cam
    cam.location = (2.2, -2.2, 1.4)
    cam.rotation_euler = (1.15, 0.0, 0.75)

    bpy.ops.render.render(write_still=True)


def main() -> None:
    rig = find_rig()
    print(f"Using rig: {rig.name} ({len(rig.data.bones)} bones)")
    if rig.animation_data and rig.animation_data.action:
        act = rig.animation_data.action
        print(f"Action: {act.name}, frames {act.frame_range[0]}-{act.frame_range[1]}")

    for mesh_name in BLUE_MESHES:
        mesh = bpy.data.objects.get(mesh_name)
        if mesh is None:
            raise RuntimeError(f"Missing mesh: {mesh_name}")
        missing = verify_vertex_groups(mesh, rig)
        if missing:
            print(f"WARNING {mesh_name}: vertex groups without rig bones: {missing}")
        ensure_armature_modifier(mesh, rig)
        parent_mesh_to_rig(mesh, rig)
        mods = [(m.name, m.object.name if m.object else None) for m in mesh.modifiers if m.type == "ARMATURE"]
        print(f"Fixed {mesh_name}: parent={mesh.parent.name}, modifiers={mods}")

    hide_clutter()
    show_blue_character()

    bpy.ops.wm.save_mainfile(filepath=BLEND_PATH)
    print(f"Saved: {BLEND_PATH}")
    render_verification(rig)
    print(f"Screenshot: {SCREENSHOT_PATH}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
