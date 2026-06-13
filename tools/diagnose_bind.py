"""Headless diagnostic for bound FreeMoCap character blends."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

FRAMES = (0, 40, 75, 150, 200, 338)
EXPLOSION_LIMIT = 1.0e3


def update():
    bpy.context.view_layer.update()
    return bpy.context.evaluated_depsgraph_get()


def world_bbox(obj):
    depsgraph = update()
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()
    world = eval_obj.matrix_world
    mins = Vector((math.inf,) * 3)
    maxs = Vector((-math.inf,) * 3)
    nan_count = 0
    max_abs = 0.0
    try:
        for v in mesh.vertices:
            co = world @ v.co
            for i in range(3):
                if math.isnan(co[i]) or math.isinf(co[i]):
                    nan_count += 1
                else:
                    mins[i] = min(mins[i], co[i])
                    maxs[i] = max(maxs[i], co[i])
                    max_abs = max(max_abs, abs(co[i]))
    finally:
        eval_obj.to_mesh_clear()
    return {
        "min": tuple(round(c, 4) for c in mins),
        "max": tuple(round(c, 4) for c in maxs),
        "height": round(maxs.z - mins.z, 4) if math.isfinite(maxs.z) else None,
        "nan_verts": nan_count,
        "max_abs_coord": round(max_abs, 4),
        "exploded": max_abs > EXPLOSION_LIMIT,
    }


def bone_positions(rig, frame):
    rig.data.pose_position = "POSE"
    bpy.context.scene.frame_set(frame)
    update()
    bones = {}
    for pb in rig.pose.bones:
        head = rig.matrix_world @ pb.head
        tail = rig.matrix_world @ pb.tail
        bones[pb.name] = {
            "head": tuple(round(c, 4) for c in head),
            "tail": tuple(round(c, 4) for c in tail),
        }
    return bones


def max_vertex_displacement(a, b, frame):
    bpy.context.scene.frame_set(frame)
    depsgraph = update()
    ea = a.evaluated_get(depsgraph)
    eb = b.evaluated_get(depsgraph)
    ma = ea.to_mesh()
    mb = eb.to_mesh()
    wa, wb = ea.matrix_world, eb.matrix_world
    max_dist = 0.0
    try:
        n = min(len(ma.vertices), len(mb.vertices))
        for i in range(n):
            d = (wa @ ma.vertices[i].co - wb @ mb.vertices[i].co).length
            max_dist = max(max_dist, d)
    finally:
        ea.to_mesh_clear()
        eb.to_mesh_clear()
    return round(max_dist, 6)


def diagnose(blend_path: str) -> dict:
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.wm.open_mainfile(filepath=blend_path)

    rig_name = None
    for o in bpy.data.objects:
        if o.type == "ARMATURE" and "rig" in o.name.lower():
            rig_name = o.name
            break
    if not rig_name:
        rig_name = [o.name for o in bpy.data.objects if o.type == "ARMATURE"][0]

    rig = bpy.data.objects[rig_name]
    skelly = bpy.data.objects.get("skelly_mesh")
    champion = bpy.data.objects.get("ChampionBody")

    action = None
    if rig.animation_data and rig.animation_data.action:
        action = rig.animation_data.action.name

    result = {
        "blend": blend_path,
        "rig": rig_name,
        "action": action,
        "objects": {
            "skelly_mesh": skelly is not None,
            "ChampionBody": champion is not None,
        },
        "frames": {},
    }

    if champion:
        result["champion_modifiers"] = [m.type for m in champion.modifiers]
        result["champion_parent"] = champion.parent.name if champion.parent else None
        result["champion_vgroups"] = len(champion.vertex_groups)

    for frame in FRAMES:
        frame_data = {}
        if skelly:
            frame_data["skelly_bbox"] = world_bbox(skelly)
        if champion:
            frame_data["champion_bbox"] = world_bbox(champion)
        if skelly and champion and len(skelly.data.vertices) == len(champion.data.vertices):
            frame_data["skelly_champion_max_dev"] = max_vertex_displacement(skelly, champion, frame)
        if rig:
            key_bones = ["spine", "spine.001", "spine.002", "spine.003", "neck", "head",
                         "thigh.L", "thigh.R", "shin.L", "shin.R", "foot.L", "foot.R"]
            all_bones = bone_positions(rig, frame)
            frame_data["key_bones"] = {k: all_bones[k] for k in key_bones if k in all_bones}
        result["frames"][str(frame)] = frame_data

    return result


def inspect_fbx(fbx_path: str) -> dict:
    bpy.ops.wm.read_homefile(use_empty=True)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=fbx_path)
    imported = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in imported if o.type == "MESH"]
    result = {"fbx": fbx_path, "mesh_count": len(meshes), "meshes": []}
    for m in meshes:
        bbox = world_bbox(m)
        result["meshes"].append({
            "name": m.name,
            "verts": len(m.data.vertices),
            "faces": len(m.data.polygons),
            "matrix_world": [list(row) for row in m.matrix_world],
            "bbox": bbox,
        })
    # Drop armatures from import
    armatures = [o for o in imported if o.type == "ARMATURE"]
    result["armatures_imported"] = [a.name for a in armatures]
    return result


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not argv:
        print("Usage: blender --background --python tools/diagnose_bind.py -- <bound.blend> [base.blend] [fbx]")
        sys.exit(1)

    out = {"bound": diagnose(argv[0])}
    if len(argv) > 1:
        out["base"] = diagnose(argv[1])
    if len(argv) > 2:
        out["fbx"] = inspect_fbx(argv[2])
    print(json.dumps(out, indent=2))
