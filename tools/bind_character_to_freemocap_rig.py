"""Bind a custom character body mesh to the FreeMoCap rig (headless only).

Transfers skin weights from the placeholder ``skelly_mesh`` onto a target mesh
(an object already in the file, or an imported OBJ/FBX/GLB/PLY), aligns the target
to the rig, binds it with an Armature modifier, validates deformation, and saves a
copy to a new blend (never overwriting the clean source).

Key fact about this rig: its REST pose is a small/collapsed lying configuration
(~0.8 m), while the animated POSE is a standing ~1.7 m figure. A plain Armature
modifier deforms relative to REST, so binding a standing mesh naively would
explode. Therefore the default ("posed") bind:
  1. poses the rig at a chosen bind frame (standing),
  2. aligns the target to skelly at that frame and transfers weights there,
  3. inverse-skins the target back into REST space (so REST == the bind shape),
  4. adds the Armature modifier.
For a mesh already authored in the rig's REST pose (and for the self-test on a
plain duplicate of skelly), use ``--bind-frame rest`` (no inverse-skin needed).

Usage (headless):
  blender --background --python tools/bind_character_to_freemocap_rig.py -- \
      --target-file /abs/path/einar_body.obj --out /abs/path/einar_bound.blend

  blender --background --python tools/bind_character_to_freemocap_rig.py -- --self-test
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

REPO = Path("/Users/tokij.stroem/Projects/the-winds-of-hulda")
DEFAULT_BASE = REPO / "hulda_freemocap_skelly_clean.blend"
SELFTEST_OUT = REPO / "hulda_freemocap_bind_selftest.blend"

DEFAULT_RIG_NAME = "recording_IMG_7569_rig"
SOURCE_MESH_NAME = "skelly_mesh"
RIG_NAME = DEFAULT_RIG_NAME

# Defaults (overridable via CLI). Generated meshes arrive in varied orientations;
# the rig/character faces -Y, so a mesh authored facing +Y needs ROTATE (0,0,180).
DEFAULT_BIND_FRAME = 0          # int frame (standing, inverse-skin) or "rest"
DEFAULT_ROTATE_DEG = (0.0, 0.0, 0.0)
DEFAULT_OFFSET = (0.0, 0.0, 0.0)
FALLBACK_STANDING_HEIGHT_M = 1.7

# Nearest-face-interpolated transfer is correct for a champion mesh whose topology
# differs from Skelly's. (For an identical-topology copy, "NEAREST" reproduces
# weights exactly; the self-test uses that to prove the bind math.)
DEFAULT_VERT_MAPPING = "POLYINTERP_NEAREST"

# Finger/hand deform bones, used to separate hand error from body error in reports.
FINGER_TOKENS = ("f_index", "f_middle", "f_ring", "f_pinky", "thumb", "palm", "hand")

VALIDATE_FRAMES = (0, 40, 75, 150)
SELFTEST_FRAMES = (0, 40, 75)
EXPLOSION_LIMIT = 1.0e3


# --------------------------------------------------------------------------- #
# Geometry / scene helpers
# --------------------------------------------------------------------------- #
def get_rig() -> bpy.types.Object:
    return bpy.data.objects[RIG_NAME]


def get_source_mesh() -> bpy.types.Object:
    return bpy.data.objects[SOURCE_MESH_NAME]


def update() -> bpy.types.Depsgraph:
    bpy.context.view_layer.update()
    return bpy.context.evaluated_depsgraph_get()


def evaluated_world_bbox(obj: bpy.types.Object) -> tuple[Vector, Vector]:
    depsgraph = update()
    eval_obj = obj.evaluated_get(depsgraph)
    eval_mesh = eval_obj.to_mesh()
    world = eval_obj.matrix_world
    mins = Vector((math.inf, math.inf, math.inf))
    maxs = Vector((-math.inf, -math.inf, -math.inf))
    try:
        for vertex in eval_mesh.vertices:
            co = world @ vertex.co
            for i in range(3):
                mins[i] = min(mins[i], co[i])
                maxs[i] = max(maxs[i], co[i])
    finally:
        eval_obj.to_mesh_clear()
    return mins, maxs


def bbox_height(mins: Vector, maxs: Vector) -> float:
    return maxs.z - mins.z


def bbox_center_xy(mins: Vector, maxs: Vector) -> tuple[float, float]:
    return (mins.x + maxs.x) / 2.0, (mins.y + maxs.y) / 2.0


# --------------------------------------------------------------------------- #
# Import
# --------------------------------------------------------------------------- #
def import_mesh(filepath: str) -> bpy.types.Object:
    path = os.path.abspath(filepath)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Target mesh file not found: {path}")
    before = set(bpy.data.objects)
    ext = path.lower().rsplit(".", 1)[-1]
    if ext == "obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == "fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext in ("glb", "gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == "ply":
        bpy.ops.wm.ply_import(filepath=path)
    else:
        raise ValueError(f"Unsupported mesh format: .{ext} (use obj/fbx/glb/gltf/ply)")

    imported = [obj for obj in bpy.data.objects if obj not in before]
    meshes = [obj for obj in imported if obj.type == "MESH"]
    if not meshes:
        raise RuntimeError(f"No mesh objects imported from {path}")

    # Drop imported non-mesh extras (foreign rigs, empties, cameras, lights).
    for obj in imported:
        if obj.type != "MESH":
            bpy.data.objects.remove(obj, do_unlink=True)

    if len(meshes) > 1:
        with bpy.context.temp_override(
            active_object=meshes[0],
            object=meshes[0],
            selected_objects=meshes,
            selected_editable_objects=meshes,
        ):
            bpy.ops.object.join()
    target = meshes[0]
    target.name = "ChampionBody"
    return target


# --------------------------------------------------------------------------- #
# Alignment
# --------------------------------------------------------------------------- #
def align_target(
    target: bpy.types.Object,
    ref_min: Vector,
    ref_max: Vector,
    rotate_deg: tuple[float, float, float],
    offset: tuple[float, float, float],
    target_height: float | None,
) -> dict:
    """Rotate, uniformly scale, and translate the target so its bounding box
    matches the reference (source) box: same height (or ``target_height``), same
    X/Y center, and same min Z. Guarantees spatial overlap for weight transfer."""
    if any(rotate_deg):
        rot = Euler((math.radians(a) for a in rotate_deg), "XYZ").to_matrix().to_4x4()
        target.matrix_world = rot @ target.matrix_world
        bpy.context.view_layer.update()

    tmin, tmax = evaluated_world_bbox(target)
    measured_h = bbox_height(tmin, tmax)
    if measured_h <= 0.0:
        raise RuntimeError("Target has zero height; cannot scale.")
    desired_h = target_height if target_height else bbox_height(ref_min, ref_max)
    factor = desired_h / measured_h
    target.matrix_world = Matrix.Scale(factor, 4) @ target.matrix_world
    bpy.context.view_layer.update()

    tmin, tmax = evaluated_world_bbox(target)
    tcx, tcy = bbox_center_xy(tmin, tmax)
    rcx, rcy = bbox_center_xy(ref_min, ref_max)
    delta = Vector((rcx - tcx, rcy - tcy, ref_min.z - tmin.z)) + Vector(offset)
    target.matrix_world = Matrix.Translation(delta) @ target.matrix_world
    bpy.context.view_layer.update()

    final_min, final_max = evaluated_world_bbox(target)
    return {
        "scale_factor": round(factor, 6),
        "target_height_after": round(bbox_height(final_min, final_max), 4),
        "reference_height": round(bbox_height(ref_min, ref_max), 4),
        "min_z_after": round(final_min.z, 4),
    }


# --------------------------------------------------------------------------- #
# Weight transfer
# --------------------------------------------------------------------------- #
def ensure_vertex_groups(target: bpy.types.Object, source: bpy.types.Object) -> None:
    existing = {vg.name for vg in target.vertex_groups}
    for vg in source.vertex_groups:
        if vg.name not in existing:
            target.vertex_groups.new(name=vg.name)


def transfer_weights(
    target: bpy.types.Object,
    source: bpy.types.Object,
    vert_mapping: str = DEFAULT_VERT_MAPPING,
) -> None:
    """Transfer ALL vertex-group weights from source to target, then apply."""
    ensure_vertex_groups(target, source)
    mod = target.modifiers.new(name="FMC_WeightTransfer", type="DATA_TRANSFER")
    mod.object = source
    mod.use_object_transform = True
    mod.use_vert_data = True
    mod.data_types_verts = {"VGROUP_WEIGHTS"}
    mod.vert_mapping = vert_mapping
    mod.layers_vgroup_select_src = "ALL"
    mod.layers_vgroup_select_dst = "NAME"
    mod.mix_mode = "REPLACE"
    mod.mix_factor = 1.0
    with bpy.context.temp_override(
        object=target,
        active_object=target,
        selected_objects=[target],
        selected_editable_objects=[target],
    ):
        bpy.ops.object.modifier_apply(modifier=mod.name)


# --------------------------------------------------------------------------- #
# Inverse-skinning (bind-at-pose): move target geometry into REST space
# --------------------------------------------------------------------------- #
def bone_skin_matrices(rig: bpy.types.Object, frame: int) -> dict:
    """World-space per-bone skinning matrices M_b at ``frame`` such that
    posed_world = sum_b w_b * M_b @ rest_world (only deform bones)."""
    rig.data.pose_position = "POSE"
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()
    world = rig.matrix_world
    world_inv = world.inverted()
    mats = {}
    for pose_bone in rig.pose.bones:
        if not pose_bone.bone.use_deform:
            continue
        rest = pose_bone.bone.matrix_local
        mats[pose_bone.name] = world @ pose_bone.matrix @ rest.inverted() @ world_inv
    return mats


def inverse_skin_to_rest(target: bpy.types.Object, mats: dict) -> dict:
    idx_to_mat = {
        vg.index: mats[vg.name] for vg in target.vertex_groups if vg.name in mats
    }
    world = target.matrix_world
    world_inv = world.inverted()
    reposed = 0
    unweighted = 0
    max_shift = 0.0
    for vertex in target.data.vertices:
        skin = Matrix(((0.0,) * 4,) * 4)
        total = 0.0
        for group in vertex.groups:
            mat = idx_to_mat.get(group.group)
            if mat is None or group.weight <= 0.0:
                continue
            skin = skin + (mat * group.weight)
            total += group.weight
        if total <= 0.0:
            unweighted += 1
            continue
        skin = skin * (1.0 / total)
        rest_world = skin.inverted_safe() @ (world @ vertex.co)
        new_co = world_inv @ rest_world
        max_shift = max(max_shift, (new_co - vertex.co).length)
        vertex.co = new_co
        reposed += 1
    target.data.update()
    return {
        "verts_reposed": reposed,
        "unweighted_verts": unweighted,
        "max_local_shift": round(max_shift, 4),
    }


# --------------------------------------------------------------------------- #
# Binding
# --------------------------------------------------------------------------- #
def bind_armature(target: bpy.types.Object, rig: bpy.types.Object) -> None:
    for mod in list(target.modifiers):
        if mod.type == "ARMATURE":
            target.modifiers.remove(mod)
    world = target.matrix_world.copy()
    target.parent = rig
    target.matrix_parent_inverse = rig.matrix_world.inverted()
    target.matrix_world = world
    mod = target.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = rig
    mod.use_vertex_groups = True


def bind_target(
    target: bpy.types.Object,
    rig: bpy.types.Object,
    source: bpy.types.Object,
    bind_frame,
    rotate_deg=DEFAULT_ROTATE_DEG,
    offset=DEFAULT_OFFSET,
    target_height: float | None = None,
    vert_mapping: str = DEFAULT_VERT_MAPPING,
) -> dict:
    posed = str(bind_frame).lower() != "rest"
    if posed:
        rig.data.pose_position = "POSE"
        bpy.context.scene.frame_set(int(bind_frame))
    else:
        rig.data.pose_position = "REST"
    bpy.context.view_layer.update()

    ref_min, ref_max = evaluated_world_bbox(source)
    align_info = align_target(target, ref_min, ref_max, rotate_deg, offset, target_height)

    transfer_weights(target, source, vert_mapping)

    bone_names = {b.name for b in rig.data.bones}
    target_groups = {vg.name for vg in target.vertex_groups}
    missing_bones = sorted(bone_names - target_groups)

    if posed:
        mats = bone_skin_matrices(rig, int(bind_frame))
        skin_info = inverse_skin_to_rest(target, mats)
    else:
        skin_info = {"skipped": True}

    bind_armature(target, rig)
    rig.data.pose_position = "POSE"
    bpy.context.view_layer.update()

    return {
        "target": target.name,
        "bind_frame": bind_frame,
        "vert_mapping": vert_mapping,
        "alignment": align_info,
        "inverse_skin": skin_info,
        "bone_groups_present": len(bone_names & target_groups),
        "bone_groups_total": len(bone_names),
        "missing_bone_groups": missing_bones,
    }


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def validate_deformation(target: bpy.types.Object, frames=VALIDATE_FRAMES) -> dict:
    rig = get_rig()
    rig.data.pose_position = "POSE"
    per_frame = {}
    boxes = []
    exploded = False
    has_nan = False
    max_abs_world = 0.0
    max_abs_local = 0.0
    for frame in frames:
        bpy.context.scene.frame_set(frame)
        depsgraph = update()
        eval_obj = target.evaluated_get(depsgraph)
        eval_mesh = eval_obj.to_mesh()
        world = eval_obj.matrix_world
        mins = Vector((math.inf,) * 3)
        maxs = Vector((-math.inf,) * 3)
        try:
            for vertex in eval_mesh.vertices:
                local = vertex.co
                wco = world @ local
                for i in range(3):
                    if math.isnan(wco[i]) or math.isinf(wco[i]):
                        has_nan = True
                    else:
                        mins[i] = min(mins[i], wco[i])
                        maxs[i] = max(maxs[i], wco[i])
                    max_abs_world = max(max_abs_world, abs(wco[i]) if math.isfinite(wco[i]) else max_abs_world)
                    max_abs_local = max(max_abs_local, abs(local[i]) if math.isfinite(local[i]) else max_abs_local)
                if any(abs(c) > EXPLOSION_LIMIT for c in wco if math.isfinite(c)):
                    exploded = True
        finally:
            eval_obj.to_mesh_clear()
        boxes.append((mins.copy(), maxs.copy()))
        per_frame[str(frame)] = {
            "bbox_min": tuple(round(c, 4) for c in mins),
            "bbox_max": tuple(round(c, 4) for c in maxs),
            "height": round(bbox_height(mins, maxs), 4),
        }

    movement = 0.0
    for i in range(1, len(boxes)):
        movement = max(
            movement,
            (boxes[i][0] - boxes[0][0]).length,
            (boxes[i][1] - boxes[0][1]).length,
        )

    return {
        "frames": per_frame,
        "deforms": movement > 0.01,
        "bbox_movement": round(movement, 4),
        "exploded": exploded,
        "has_nan": has_nan,
        "max_abs_world_coord": round(max_abs_world, 4),
        "max_abs_local_coord": round(max_abs_local, 4),
    }


def vertex_dominant_bones(mesh_obj: bpy.types.Object, rig: bpy.types.Object) -> list:
    """Per-vertex dominant deform-bone name (or None) for classification."""
    bone_names = {b.name for b in rig.data.bones}
    idx_to_name = {vg.index: vg.name for vg in mesh_obj.vertex_groups}
    doms = []
    for vertex in mesh_obj.data.vertices:
        best_name = None
        best_w = -1.0
        for group in vertex.groups:
            name = idx_to_name.get(group.group)
            if name in bone_names and group.weight > best_w:
                best_w = group.weight
                best_name = name
        doms.append(best_name)
    return doms


def _is_finger(name) -> bool:
    return bool(name) and any(tok in name for tok in FINGER_TOKENS)


def per_vertex_world_deviation(
    obj_a: bpy.types.Object,
    obj_b: bpy.types.Object,
    frames,
    dominant_bones=None,
) -> dict:
    """Max per-vertex world distance between two equal-topology meshes, split into
    full / body-only / finger-hand-only using each vertex's dominant bone."""
    out = {}
    for frame in frames:
        bpy.context.scene.frame_set(frame)
        depsgraph = update()
        ea = obj_a.evaluated_get(depsgraph)
        eb = obj_b.evaluated_get(depsgraph)
        ma = ea.to_mesh()
        mb = eb.to_mesh()
        wa = ea.matrix_world
        wb = eb.matrix_world
        max_full = 0.0
        max_body = 0.0
        max_finger = 0.0
        try:
            count = min(len(ma.vertices), len(mb.vertices))
            for i in range(count):
                dist = (wa @ ma.vertices[i].co - wb @ mb.vertices[i].co).length
                max_full = max(max_full, dist)
                if dominant_bones is not None and _is_finger(dominant_bones[i]):
                    max_finger = max(max_finger, dist)
                else:
                    max_body = max(max_body, dist)
        finally:
            ea.to_mesh_clear()
            eb.to_mesh_clear()
        out[str(frame)] = {
            "full": round(max_full, 6),
            "body": round(max_body, 6),
            "finger_hand": round(max_finger, 6),
        }
    return out


# --------------------------------------------------------------------------- #
# Object utilities
# --------------------------------------------------------------------------- #
def duplicate_object(src: bpy.types.Object, name: str) -> bpy.types.Object:
    dup = src.copy()
    dup.data = src.data.copy()
    dup.name = name
    dup.data.name = name + "_data"
    collections = list(src.users_collection) or [bpy.context.scene.collection]
    for collection in collections:
        collection.objects.link(dup)
    return dup


def strip_for_rebind(obj: bpy.types.Object) -> None:
    world = obj.matrix_world.copy()
    for mod in list(obj.modifiers):
        obj.modifiers.remove(mod)
    obj.vertex_groups.clear()
    obj.parent = None
    obj.matrix_world = world


def set_geometry_to_source_pose(dup: bpy.types.Object, source: bpy.types.Object, frame: int) -> None:
    """Overwrite dup's geometry with the source's evaluated (posed) shape at frame."""
    get_rig().data.pose_position = "POSE"
    bpy.context.scene.frame_set(frame)
    depsgraph = update()
    eval_src = source.evaluated_get(depsgraph)
    eval_mesh = eval_src.to_mesh()
    src_world = eval_src.matrix_world
    dup_world_inv = dup.matrix_world.inverted()
    try:
        for i, vertex in enumerate(dup.data.vertices):
            vertex.co = dup_world_inv @ (src_world @ eval_mesh.vertices[i].co)
    finally:
        eval_src.to_mesh_clear()
    dup.data.update()


# --------------------------------------------------------------------------- #
# Entry points
# --------------------------------------------------------------------------- #
def run_real(args) -> dict:
    base = os.path.abspath(args.base)
    out = os.path.abspath(args.out)
    if out == os.path.abspath(base):
        raise ValueError("Refusing to overwrite the base/source blend; choose a different --out.")

    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.wm.open_mainfile(filepath=base)
    rig = get_rig()
    source = get_source_mesh()

    if args.target_object:
        target = bpy.data.objects[args.target_object]
    elif args.target_file:
        target = import_mesh(args.target_file)
    else:
        raise ValueError("Provide --target-object or --target-file.")

    bind_info = bind_target(
        target,
        rig,
        source,
        bind_frame=args.bind_frame,
        rotate_deg=args.rotate,
        offset=args.offset,
        target_height=args.target_height,
        vert_mapping=args.vert_mapping,
    )
    validation = validate_deformation(target, VALIDATE_FRAMES)

    bpy.context.scene.frame_set(0)
    bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
    result = {"saved": out, "bind": bind_info, "validation": validation}
    print(json.dumps(result, indent=2))
    return result


def run_self_test(args) -> dict:
    base = os.path.abspath(args.base)
    out = os.path.abspath(args.out) if args.out else str(SELFTEST_OUT)
    if out == os.path.abspath(base):
        raise ValueError("Self-test output must differ from the base blend.")

    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.wm.open_mainfile(filepath=base)
    rig = get_rig()
    source = get_source_mesh()
    dominant = vertex_dominant_bones(source, rig)
    bind_frame = DEFAULT_BIND_FRAME

    def one_case(name, posed, mapping):
        target = duplicate_object(source, name)
        if posed:
            set_geometry_to_source_pose(target, source, bind_frame)
        strip_for_rebind(target)
        frame = bind_frame if posed else "rest"
        info = bind_target(target, rig, source, bind_frame=frame, vert_mapping=mapping)
        dev = per_vertex_world_deviation(target, source, SELFTEST_FRAMES, dominant)
        val = validate_deformation(target, VALIDATE_FRAMES)
        return {"bind": info, "max_world_deviation_m": dev, "validation": val}

    result = {
        # Exact-mapping proofs: an identical-topology copy must reproduce skelly,
        # confirming the transfer + (inverse-skin) + armature-bind math.
        "rest_path_exact": one_case("TestTarget_RestExact", False, "NEAREST"),
        "posed_inverse_skin_exact": one_case("TestTarget_PosedExact", True, "NEAREST"),
        # Real-world default mapping (nearest-face-interpolated): shows transfer
        # fidelity; residual concentrates in the fingers/hands.
        "posed_polyinterp_default": one_case("TestTarget_PosedPoly", True, "POLYINTERP_NEAREST"),
    }

    bpy.context.scene.frame_set(0)
    bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
    result["saved"] = out
    print(json.dumps(result, indent=2))
    return result


def parse_triplet(text: str) -> tuple[float, float, float]:
    parts = [p for p in text.replace(" ", "").split(",") if p != ""]
    if len(parts) != 3:
        raise argparse.ArgumentTypeError("Expected three comma-separated numbers, e.g. 0,0,180")
    return tuple(float(p) for p in parts)


def parse_bind_frame(text: str):
    if str(text).lower() == "rest":
        return "rest"
    return int(text)


def parse_args(argv) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bind a character mesh to the FreeMoCap rig.")
    parser.add_argument("--rig", default=DEFAULT_RIG_NAME, help="Armature object name in the base blend.")
    parser.add_argument("--base", default=str(DEFAULT_BASE), help="Base blend to open.")
    parser.add_argument("--target-object", default=None, help="Name of an existing object to bind.")
    parser.add_argument("--target-file", default=None, help="Path to OBJ/FBX/GLB/GLTF/PLY to import.")
    parser.add_argument("--out", default=None, help="Output blend path (must differ from base).")
    parser.add_argument("--bind-frame", type=parse_bind_frame, default=DEFAULT_BIND_FRAME,
                        help="Frame to bind in (standing, inverse-skinned) or 'rest'.")
    parser.add_argument("--rotate", type=parse_triplet, default=DEFAULT_ROTATE_DEG,
                        help="Extra XYZ rotation in degrees applied before alignment (e.g. 0,0,180).")
    parser.add_argument("--offset", type=parse_triplet, default=DEFAULT_OFFSET,
                        help="Extra world XYZ offset (meters) applied after alignment.")
    parser.add_argument("--target-height", type=float, default=None,
                        help="Override desired world height (m); default matches skelly.")
    parser.add_argument("--vert-mapping", default=DEFAULT_VERT_MAPPING,
                        help="Data-transfer vertex mapping (default POLYINTERP_NEAREST; "
                             "use NEAREST/TOPOLOGY for identical topology).")
    parser.add_argument("--self-test", action="store_true", help="Run the duplicate-skelly self-test.")
    return parser.parse_args(argv)


def main() -> None:
    global RIG_NAME
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parse_args(argv)
    RIG_NAME = args.rig
    if args.self_test:
        run_self_test(args)
        return
    if not args.target_object and not args.target_file:
        raise SystemExit("Provide --target-object or --target-file (or --self-test).")
    if not args.out:
        raise SystemExit("Provide --out for a real bind (must differ from the base blend).")
    run_real(args)


if __name__ == "__main__":
    main()
