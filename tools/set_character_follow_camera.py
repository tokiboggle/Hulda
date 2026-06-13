import os

import bpy
from mathutils import Vector


REPO = "/Users/tokij.stroem/Projects/the-winds-of-hulda"
BLEND = os.path.join(REPO, "hulda_drawing_sword_obi_mixamo.blend")


def look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def action_fcurves(action):
    if hasattr(action, "fcurves"):
        return list(action.fcurves)

    curves = []
    for layer in action.layers:
        for strip in layer.strips:
            for channelbag in strip.channelbags:
                curves.extend(channelbag.fcurves)
    return curves


def clear_animation(obj):
    obj.animation_data_clear()
    for constraint in obj.constraints:
        obj.constraints.remove(constraint)


def main():
    bpy.ops.wm.open_mainfile(filepath=BLEND)

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 223
    scene.frame_set(1)
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080

    armature = bpy.data.objects["Armature"]

    target = bpy.data.objects.get("Character_Camera_Center")
    if target is None:
        target = bpy.data.objects.new("Character_Camera_Center", None)
        scene.collection.objects.link(target)
    clear_animation(target)
    target.empty_display_type = "SPHERE"
    target.empty_display_size = 0.22

    # Copy the torso bone's world position every frame. This is the Blender equivalent
    # of "keep the character centered" without baking a wandering camera path.
    copy_location = target.constraints.new(type="COPY_LOCATION")
    copy_location.name = "Follow character torso"
    copy_location.target = armature
    copy_location.subtarget = "mixamorig:Spine2"
    copy_location.target_space = "WORLD"
    copy_location.owner_space = "WORLD"
    copy_location.influence = 1.0

    camera = bpy.data.objects.get("Camera_Character_Follow")
    if camera is None:
        camera_data = bpy.data.cameras.new("Camera_Character_Follow")
        camera = bpy.data.objects.new("Camera_Character_Follow", camera_data)
        scene.collection.objects.link(camera)
    clear_animation(camera)

    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 2.65
    camera.data.clip_start = 0.01
    camera.data.clip_end = 1000.0
    camera.data.display_size = 0.45

    # Fixed readable 3/4 view. The target follows the character, so the camera moves
    # with the character while keeping a stable viewing angle.
    camera.location = (2.25, -4.25, 1.35)
    camera.parent = target
    camera.matrix_parent_inverse.identity()

    track = camera.constraints.new(type="TRACK_TO")
    track.name = "Look at character center"
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"
    track.influence = 1.0

    scene.camera = camera

    # Make the old cameras harmless instead of deleting them.
    for obj_name in ("Camera", "Camera_Animation_Overview", "Camera_Animation_Follow"):
        obj = bpy.data.objects.get(obj_name)
        if obj and obj != camera:
            obj.hide_viewport = True
            obj.hide_render = True

    # Keep the finger fix from the previous pass: fingers may rotate, but should not
    # translate/scale into alien proportions.
    action = armature.animation_data.action
    for fcurve in action_fcurves(action):
        is_finger = any(
            token in fcurve.data_path
            for token in (
                "HandThumb",
                "HandIndex",
                "HandMiddle",
                "HandRing",
                "HandPinky",
            )
        )
        if not is_finger:
            continue
        if fcurve.data_path.endswith(".location"):
            for key in fcurve.keyframe_points:
                key.co.y = 0.0
                key.handle_left.y = 0.0
                key.handle_right.y = 0.0
            fcurve.update()
        elif fcurve.data_path.endswith(".scale"):
            for key in fcurve.keyframe_points:
                key.co.y = 1.0
                key.handle_left.y = 1.0
                key.handle_right.y = 1.0
            fcurve.update()

    # Select the camera so it is obvious what to view through. Press Numpad 0 to use it.
    bpy.ops.object.select_all(action="DESELECT")
    camera.select_set(True)
    bpy.context.view_layer.objects.active = camera

    print("Active camera:", scene.camera.name)
    print("Camera mode:", camera.data.type)
    print("Camera ortho scale:", camera.data.ortho_scale)
    print("Camera parent target:", camera.parent.name)
    print("Target constraint:", copy_location.target.name, copy_location.subtarget)

    bpy.ops.wm.save_as_mainfile(filepath=BLEND)


if __name__ == "__main__":
    main()
