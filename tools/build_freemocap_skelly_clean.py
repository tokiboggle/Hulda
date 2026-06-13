"""Bake FreeMoCap addon output into a clean upright production rig (headless only).

Usage (headless):
  blender --background --python tools/build_freemocap_skelly_clean.py -- \
      --recording recording_IMG_7569

  blender --background --python tools/build_freemocap_skelly_clean.py -- \
      --recording recording_IMG_7583 --out /abs/path/hulda_clean.blend

  blender --background --python tools/build_freemocap_skelly_clean.py -- \
      --recording recording_IMG_7569 --verify

  ./bin/hulda freemocap-build-clean recording_IMG_7569
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

REPO = Path(__file__).resolve().parents[1]
DEFAULT_RECORDING = "recording_IMG_7569"
DEFAULT_FRAME_END = 150
DEFAULT_OUT = REPO / "hulda_freemocap_skelly_clean.blend"

MESH_NAME = "skelly_mesh"

FRAME_START = 0
TARGET_HEIGHT_M = 1.7

SOURCE_BLEND: Path
OUT_BLEND: Path
ORIGIN_NAME: str
RIG_NAME: str
ACTION_NAME: str
FRAME_END: int


def keep_objects() -> set[str]:
    return {RIG_NAME, MESH_NAME, "ground_plane", "Light", "Camera"}

FINGER_CHECK_BONES = ("f_index.01.R", "f_middle.02.L", "thumb.02.R")
BODY_FINGER_CHECK_BONES = ("forearm.R", "f_index.01.R")
FACE_VERTEX_GROUP_PREFIX = "face"

# Head stabilization: single-cam mocap can't recover head facing/size, so the
# addon's `face` bone is tucked downward and oversized at every frame. Freeze it
# to the neck-relative rest orientation (correct upright roll), auto-shrink it so
# the face-weighted skull spans TARGET_HEAD_HEIGHT_M (world meters, crown-to-chin),
# then yaw it so the face look-axis aligns with body forward.
HEAD_FREEZE_FRAME = 40
TARGET_HEAD_HEIGHT_M = 0.25


def recording_paths(recording: str, modal_results: Path | None = None) -> tuple[Path, Path, str, str, str, str]:
    """Return source blend, output blend, and object/action names for a recording."""
    base = modal_results or (REPO / "freemocap/sessions/modal_results" / recording)
    source_blend = base / f"{recording}_freemocap.blend"
    if not source_blend.exists():
        alt = base / recording / f"{recording}_freemocap.blend"
        if alt.exists():
            source_blend = alt
        else:
            raise FileNotFoundError(f"FreeMoCap blend not found for {recording}: {source_blend}")
    short = recording.replace("recording_", "")
    if recording == DEFAULT_RECORDING:
        out_blend = DEFAULT_OUT
    else:
        out_blend = REPO / f"hulda_freemocap_{short}_skelly_clean.blend"
    origin_name = f"{recording}_origin"
    rig_name = f"{recording}_rig"
    action_name = f"Hulda_FreeMoCap_{short.replace('_', '')}"
    return source_blend, out_blend, origin_name, rig_name, action_name, recording


def action_fcurves(action: bpy.types.Action) -> list:
    if action is None:
        return []
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    curves = []
    for layer in action.layers:
        for strip in layer.strips:
            for channelbag in strip.channelbags:
                curves.extend(channelbag.fcurves)
    return curves


def bone_head_world(armature: bpy.types.Object, bone_name: str) -> Vector:
    pose_bone = armature.pose.bones[bone_name]
    return armature.matrix_world @ pose_bone.head


def update_scene() -> bpy.types.Depsgraph:
    bpy.context.view_layer.update()
    return bpy.context.evaluated_depsgraph_get()


def measure_standing_height(armature: bpy.types.Object, depsgraph: bpy.types.Depsgraph) -> tuple[float, float]:
    max_face_z = -math.inf
    min_foot_z = math.inf
    for frame in range(FRAME_START, FRAME_END + 1, 5):
        bpy.context.scene.frame_set(frame)
        bpy.context.view_layer.update()
        eval_rig = armature.evaluated_get(depsgraph)
        face_z = (eval_rig.matrix_world @ eval_rig.pose.bones["face"].matrix).translation.z
        foot_l_z = (eval_rig.matrix_world @ eval_rig.pose.bones["foot.L"].matrix).translation.z
        foot_r_z = (eval_rig.matrix_world @ eval_rig.pose.bones["foot.R"].matrix).translation.z
        max_face_z = max(max_face_z, face_z)
        min_foot_z = min(min_foot_z, foot_l_z, foot_r_z)
    return max_face_z - min_foot_z, min_foot_z


def sanity_check_upright(armature: bpy.types.Object, frame: int = 75) -> dict:
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()
    face_z = bone_head_world(armature, "face").z
    pelvis_z = bone_head_world(armature, "pelvis").z
    foot_r_z = bone_head_world(armature, "foot.R").z
    ok = face_z > pelvis_z > foot_r_z
    result = {
        "frame": frame,
        "face_z": round(face_z, 6),
        "pelvis_z": round(pelvis_z, 6),
        "foot_R_z": round(foot_r_z, 6),
        "upright_ok": ok,
    }
    print(f"Upright sanity check @ frame {frame}: {result}")
    if not ok:
        raise RuntimeError(f"Upright sanity check failed at frame {frame}")
    return result


def bake_pose_action(armature: bpy.types.Object) -> bpy.types.Action:
    bpy.ops.object.select_all(action="DESELECT")
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.select_all(action="SELECT")
    bpy.ops.nla.bake(
        frame_start=FRAME_START,
        frame_end=FRAME_END,
        step=1,
        only_selected=False,
        visual_keying=True,
        clear_constraints=True,
        clear_parents=False,
        use_current_action=False,
        bake_types={"POSE"},
    )
    bpy.ops.object.mode_set(mode="OBJECT")

    if armature.animation_data is None or armature.animation_data.action is None:
        raise RuntimeError("Bake did not produce an action on the rig")

    action = armature.animation_data.action
    action.name = ACTION_NAME
    action.use_fake_user = True
    return action


def detach_rig_from_origin(armature: bpy.types.Object) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")


def normalize_scale_and_ground(armature: bpy.types.Object) -> dict:
    depsgraph = update_scene()
    height, _ = measure_standing_height(armature, depsgraph)
    if height <= 0:
        raise RuntimeError(f"Invalid standing height measurement: {height}")

    factor = TARGET_HEIGHT_M / height
    armature.scale = (factor, factor, factor)
    bpy.context.view_layer.update()
    depsgraph = update_scene()

    _, min_foot_z = measure_standing_height(armature, depsgraph)
    armature.location.z -= min_foot_z
    bpy.context.view_layer.update()
    depsgraph = update_scene()

    final_height, final_min_foot_z = measure_standing_height(armature, depsgraph)
    return {
        "measured_height_before": round(height, 6),
        "scale_factor": round(factor, 6),
        "rig_scale": tuple(round(v, 6) for v in armature.scale),
        "min_foot_z_after": round(final_min_foot_z, 6),
        "standing_height_after": round(final_height, 6),
    }


def should_delete_object(obj: bpy.types.Object) -> bool:
    if obj.name in keep_objects():
        return False
    if "_bone_mesh" in obj.name:
        return True
    if obj.name in {"center_of_mass", "center_of_mass_mesh", "Camera_000_synchronized_mediapipe"}:
        return True
    return obj.type == "EMPTY"


def delete_debug_objects() -> list[str]:
    doomed = [obj for obj in list(bpy.data.objects) if should_delete_object(obj)]
    removed: list[str] = []
    for obj in doomed:
        removed.append(obj.name)
        bpy.data.objects.remove(obj, do_unlink=True)
    return removed


def purge_orphans() -> None:
    for _ in range(3):
        try:
            bpy.ops.outliner.orphans_purge(
                do_local_ids=True,
                do_linked_ids=True,
                do_recursive=True,
            )
        except RuntimeError:
            break


def _action_fcurve_containers(action: bpy.types.Action) -> list:
    """Return the fcurve collections (legacy and layered/slotted actions) so we
    can remove channels in place."""
    if hasattr(action, "fcurves") and len(action.fcurves):
        return [action.fcurves]
    containers = []
    for layer in action.layers:
        for strip in layer.strips:
            for channelbag in strip.channelbags:
                containers.append(channelbag.fcurves)
    return containers


def face_group_indices(mesh_obj: bpy.types.Object) -> set[int]:
    """Vertex-group indices for the face-weighted skull (groups named `face*`)."""
    return {
        vg.index
        for vg in mesh_obj.vertex_groups
        if vg.name.startswith(FACE_VERTEX_GROUP_PREFIX)
    }


def face_vert_world_zs(mesh_obj: bpy.types.Object, depsgraph: bpy.types.Depsgraph) -> list[float]:
    """World-space Z of every vertex whose dominant weight is a `face*` group."""
    face_groups = face_group_indices(mesh_obj)
    eval_obj = mesh_obj.evaluated_get(depsgraph)
    eval_mesh = eval_obj.to_mesh()
    world = eval_obj.matrix_world
    zs: list[float] = []
    try:
        for index, vertex in enumerate(mesh_obj.data.vertices):
            if not vertex.groups:
                continue
            dominant = max(vertex.groups, key=lambda g: g.weight)
            if dominant.group in face_groups:
                zs.append((world @ eval_mesh.vertices[index].co).z)
    finally:
        eval_obj.to_mesh_clear()
    return zs


def measure_head_world_height(mesh_obj: bpy.types.Object, depsgraph: bpy.types.Depsgraph) -> float:
    """World-space crown-to-chin Z-span of the evaluated face-weighted skull."""
    zs = face_vert_world_zs(mesh_obj, depsgraph)
    if not zs:
        return 0.0
    return max(zs) - min(zs)


def stabilize_head(rig: bpy.types.Object) -> dict:
    """Freeze the `face` bone: strip its baked channels, reset to the neck-relative
    rest orientation (correct upright roll), auto-shrink it so the face-weighted
    skull spans TARGET_HEAD_HEIGHT_M in world Z, then yaw about world Z so the face
    look-axis aligns with body forward.

    Must run AFTER scale-normalization/grounding so ``rig.matrix_world`` already
    includes the +90 X upright rotation and the normalization scale.
    """
    mesh_obj = bpy.data.objects[MESH_NAME]
    pose_bone = rig.pose.bones["face"]
    action = rig.animation_data.action

    removed = 0
    for fcurves in _action_fcurve_containers(action):
        for fcurve in list(fcurves):
            if fcurve.data_path.startswith('pose.bones["face"]'):
                fcurves.remove(fcurve)
                removed += 1

    scene = bpy.context.scene
    scene.frame_set(HEAD_FREEZE_FRAME)
    bpy.context.view_layer.update()

    # Rest orientation relative to the neck = correct upright roll.
    pose_bone.rotation_mode = "QUATERNION"
    pose_bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
    pose_bone.location = (0.0, 0.0, 0.0)

    # Target-driven shrink: measure the head world height at local scale 1.0, then
    # scale so the skull spans TARGET_HEAD_HEIGHT_M. The world-Z yaw below preserves
    # this uniform local scale.
    pose_bone.scale = (1.0, 1.0, 1.0)
    depsgraph = update_scene()
    height_at_scale_1 = measure_head_world_height(mesh_obj, depsgraph)
    if height_at_scale_1 <= 0.0:
        raise RuntimeError(f"Invalid head height measurement: {height_at_scale_1}")
    head_scale = TARGET_HEAD_HEIGHT_M / height_at_scale_1
    pose_bone.scale = (head_scale, head_scale, head_scale)
    bpy.context.view_layer.update()

    # Yaw about world Z so the face look-axis aligns with body forward (shoulder line).
    up = Vector((0.0, 0.0, 1.0))
    upper_l = rig.matrix_world @ rig.pose.bones["upper_arm.L"].head
    upper_r = rig.matrix_world @ rig.pose.bones["upper_arm.R"].head
    shoulder_line = upper_l - upper_r
    shoulder_line.z = 0.0
    fwd = shoulder_line.cross(up)
    fwd.z = 0.0
    fwd.normalize()
    look = (rig.matrix_world @ pose_bone.tail) - (rig.matrix_world @ pose_bone.head)
    look.z = 0.0
    look.normalize()
    yaw = math.atan2(
        look.x * fwd.y - look.y * fwd.x,
        look.x * fwd.x + look.y * fwd.y,
    )
    world_mat = rig.matrix_world @ pose_bone.matrix
    head = world_mat.translation.copy()
    rot_z = Matrix.Rotation(yaw, 4, "Z")
    new_world_mat = Matrix.Translation(head) @ rot_z @ Matrix.Translation(-head) @ world_mat
    pose_bone.matrix = rig.matrix_world.inverted() @ new_world_mat
    bpy.context.view_layer.update()

    final_world = rig.matrix_world @ pose_bone.matrix
    final_look = (rig.matrix_world @ pose_bone.tail) - (rig.matrix_world @ pose_bone.head)
    final_look.z = 0.0
    final_look.normalize()
    z_axis = final_world.to_3x3().col[2]
    height_after = measure_head_world_height(mesh_obj, update_scene())
    return {
        "face_fcurves_removed": removed,
        "frozen_at_frame": HEAD_FREEZE_FRAME,
        "target_head_height_m": TARGET_HEAD_HEIGHT_M,
        "head_height_at_scale_1_m": round(height_at_scale_1, 4),
        "computed_head_scale": round(head_scale, 6),
        "head_height_after_m": round(height_after, 4),
        "body_forward": tuple(round(c, 4) for c in fwd),
        "yaw_degrees": round(math.degrees(yaw), 4),
        "face_look_dir": tuple(round(c, 4) for c in final_look),
        "face_z_axis_z": round(z_axis.z, 4),
        "face_pose_bone_scale": tuple(round(c, 4) for c in pose_bone.scale),
    }


def build_clean_file() -> dict:
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE_BLEND))

    origin = bpy.data.objects[ORIGIN_NAME]
    rig = bpy.data.objects[RIG_NAME]

    origin.rotation_euler.x += math.radians(90)
    bpy.context.view_layer.update()
    upright = sanity_check_upright(rig, frame=75)

    action = bake_pose_action(rig)
    detach_rig_from_origin(rig)
    scale_info = normalize_scale_and_ground(rig)

    # Head stabilization runs after normalization so the rig world matrix already
    # carries the +90 X rotation and the normalization scale, and before stripping
    # debug objects / saving.
    head_info = stabilize_head(rig)

    deleted_names = delete_debug_objects()
    purge_orphans()

    bpy.context.scene.frame_start = FRAME_START
    bpy.context.scene.frame_end = FRAME_END
    bpy.context.scene.frame_set(FRAME_START)

    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND), copy=True)

    return {
        "saved": str(OUT_BLEND),
        "action": action.name,
        "frame_range": [FRAME_START, FRAME_END],
        "upright_check": upright,
        "scale_info": scale_info,
        "head_stabilization": head_info,
        "deleted_objects": deleted_names,
        "remaining_objects": sorted(obj.name for obj in bpy.data.objects),
    }


def bone_has_keyframes(action: bpy.types.Action, bone_name: str) -> bool:
    token = f'pose.bones["{bone_name}"]'
    for fcurve in action_fcurves(action):
        if token in fcurve.data_path and fcurve.keyframe_points:
            return True
    return False


def keyed_bone_names(action: bpy.types.Action) -> set[str]:
    keyed: set[str] = set()
    for fcurve in action_fcurves(action):
        if 'pose.bones["' not in fcurve.data_path:
            continue
        start = fcurve.data_path.index('pose.bones["') + len('pose.bones["')
        end = fcurve.data_path.index('"]', start)
        if fcurve.keyframe_points:
            keyed.add(fcurve.data_path[start:end])
    return keyed


def face_look_and_zaxis(armature: bpy.types.Object) -> tuple[Vector, float]:
    """Return the face bone's horizontal world look-direction (head->tail) and the
    Z component of its world-matrix Z-axis column (positive == upright)."""
    pose_bone = armature.pose.bones["face"]
    world_mat = armature.matrix_world @ pose_bone.matrix
    look = (armature.matrix_world @ pose_bone.tail) - (armature.matrix_world @ pose_bone.head)
    look.z = 0.0
    look.normalize()
    z_axis_z = world_mat.to_3x3().col[2].z
    return look, z_axis_z


def skull_upright_check(rig: bpy.types.Object, mesh_obj: bpy.types.Object, frame: int) -> dict:
    """Convention-independent upright proof: face-weighted skull verts should sit
    ABOVE the neck joint (crown up), regardless of the face bone's local Z-axis
    sign convention. Also reports the head world height (crown-to-chin Z-span)."""
    bpy.context.scene.frame_set(frame)
    depsgraph = update_scene()
    neck_z = (rig.matrix_world @ rig.pose.bones["neck"].head).z
    zs = face_vert_world_zs(mesh_obj, depsgraph)

    if not zs:
        return {"frame": frame, "face_weighted_verts": 0, "upright": False}
    crown_z = max(zs)
    chin_z = min(zs)
    frac_above = sum(1 for z in zs if z > neck_z) / len(zs)
    crown_above_neck = crown_z - neck_z
    return {
        "frame": frame,
        "face_weighted_verts": len(zs),
        "neck_z": round(neck_z, 4),
        "chin_z": round(chin_z, 4),
        "crown_z": round(crown_z, 4),
        "head_height_m": round(crown_z - chin_z, 4),
        "crown_above_neck_by": round(crown_above_neck, 4),
        "frac_verts_above_neck": round(frac_above, 3),
        "upright": crown_above_neck > 0.0 and frac_above > 0.5,
    }


def max_abs_local_vert_coord(mesh_obj: bpy.types.Object, frames: tuple[int, ...]) -> float:
    max_abs = 0.0
    for frame in frames:
        bpy.context.scene.frame_set(frame)
        depsgraph = update_scene()
        eval_obj = mesh_obj.evaluated_get(depsgraph)
        eval_mesh = eval_obj.to_mesh()
        try:
            for vertex in eval_mesh.vertices:
                for coord in vertex.co:
                    max_abs = max(max_abs, abs(coord))
        finally:
            eval_obj.to_mesh_clear()
    return max_abs


def verify_output() -> dict:
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.wm.open_mainfile(filepath=str(OUT_BLEND))

    rig = bpy.data.objects[RIG_NAME]
    mesh_obj = bpy.data.objects[MESH_NAME]
    action = rig.animation_data.action if rig.animation_data else None
    keyed = keyed_bone_names(action) if action else set()

    depsgraph = update_scene()
    standing_height, min_foot_z = measure_standing_height(rig, depsgraph)

    finger_checks = {bone: bone in keyed for bone in FINGER_CHECK_BONES}
    body_finger_checks = {bone: bone in keyed for bone in BODY_FINGER_CHECK_BONES}

    body_forward = Vector((0.0, -1.0, 0.0))
    face_dir_frames = (0, 40, 150)
    face_checks = {}
    for frame in face_dir_frames:
        bpy.context.scene.frame_set(frame)
        bpy.context.view_layer.update()
        look, z_axis_z = face_look_and_zaxis(rig)
        dot = look.dot(body_forward)
        face_checks[str(frame)] = {
            "look_dir": tuple(round(c, 4) for c in look),
            "dot_body_forward": round(dot, 4),
            "look_aligned": dot > 0.9,
            "z_axis_z": round(z_axis_z, 4),
            "z_axis_z_positive": z_axis_z > 0.0,
        }

    face_pose_bone = rig.pose.bones["face"]

    # Authoritative, convention-independent uprightness proof (crown above neck).
    skull_upright = skull_upright_check(rig, mesh_obj, frame=40)
    head_height_m = skull_upright.get("head_height_m", 0.0)
    head_to_standing_ratio = (
        round(head_height_m / standing_height, 4) if standing_height else None
    )

    mesh_check_frames = (0, 40, 75, 150)
    max_abs_coord = max_abs_local_vert_coord(mesh_obj, mesh_check_frames)

    summary = {
        "objects": [
            {"name": obj.name, "type": obj.type}
            for obj in sorted(bpy.data.objects, key=lambda o: o.name)
        ],
        "armature_bone_count": len(rig.data.bones),
        "action_name": action.name if action else None,
        "action_frame_range": [action.frame_range[0], action.frame_range[1]] if action else None,
        "keyed_bone_count": len(keyed),
        "face_has_keyframes": "face" in keyed,
        "finger_keyframe_checks": finger_checks,
        "body_finger_keyframe_checks": body_finger_checks,
        "face_checks_by_frame": face_checks,
        "face_pose_bone_scale": tuple(round(c, 4) for c in face_pose_bone.scale),
        "face_scale_s": round(face_pose_bone.scale.x, 6),
        "skull_upright_check": skull_upright,
        "head_height_m": round(head_height_m, 4),
        "head_to_standing_ratio": head_to_standing_ratio,
        "skelly_mesh_max_abs_local_coord": round(max_abs_coord, 6),
        "skelly_mesh_exploded": max_abs_coord >= 5.0,
        "standing_height_m": round(standing_height, 6),
        "min_foot_z": round(min_foot_z, 6),
        "rig_scale": tuple(round(v, 6) for v in rig.scale),
    }
    print(json.dumps(summary, indent=2))
    return summary


def configure(recording: str, frame_end: int, out_blend: Path | None, modal_results: Path | None) -> None:
    global SOURCE_BLEND, OUT_BLEND, ORIGIN_NAME, RIG_NAME, ACTION_NAME, FRAME_END
    source, out, origin, rig, action, _ = recording_paths(recording, modal_results)
    SOURCE_BLEND = source
    OUT_BLEND = out_blend or out
    ORIGIN_NAME = origin
    RIG_NAME = rig
    ACTION_NAME = action
    FRAME_END = frame_end


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bake FreeMoCap addon output into a clean upright rig.")
    parser.add_argument("--recording", default=DEFAULT_RECORDING, help="Recording folder name, e.g. recording_IMG_7583")
    parser.add_argument("--frame-end", type=int, default=None, help="Last frame to bake (default: auto from blend)")
    parser.add_argument("--out", default=None, help="Output .blend path")
    parser.add_argument("--modal-results", default=None, help="Directory containing the addon .blend")
    parser.add_argument("--verify", action="store_true", help="Verify an existing output blend")
    return parser.parse_args(argv)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    args = parse_args(argv)
    modal_results = Path(args.modal_results).expanduser().resolve() if args.modal_results else None
    out_blend = Path(args.out).expanduser().resolve() if args.out else None

    frame_end = args.frame_end
    if frame_end is None:
        source, _, _, _, _, _ = recording_paths(args.recording, modal_results)
        if not source.exists():
            raise FileNotFoundError(f"Cannot infer frame range; blend missing: {source}")
        bpy.ops.wm.read_homefile(use_empty=True)
        bpy.ops.wm.open_mainfile(filepath=str(source))
        frame_end = int(bpy.context.scene.frame_end)
        bpy.ops.wm.read_homefile(use_empty=True)

    configure(args.recording, frame_end, out_blend, modal_results)

    if args.verify:
        verify_output()
        return

    result = build_clean_file()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
