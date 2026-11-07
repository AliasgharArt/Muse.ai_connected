"""Runs INSIDE Blender (background mode):

    blender -b scene.blend -P blender_job.py -- --out DIR --mode still|turntable|clay [--width W --height H]
                                              [--frames N] [--engine eevee|cycles] [--samples S] [--camera NAME]

Never saves the .blend file — the user's project is left untouched.
"""
import argparse
import math
import os
import sys

import bpy  # type: ignore
from mathutils import Vector  # type: ignore


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", default="still", choices=["still", "turntable", "clay"])
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1350)
    ap.add_argument("--frames", type=int, default=120)
    ap.add_argument("--engine", default="eevee", choices=["eevee", "cycles", "workbench"])
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--camera", default="")
    return ap.parse_args(argv)


def set_engine(scene, name):
    available = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    if name == "cycles":
        scene.render.engine = "CYCLES"
        scene.cycles.samples = ARGS.samples
        try:
            scene.cycles.use_denoising = True
        except Exception:
            pass
    elif name == "workbench":
        scene.render.engine = "BLENDER_WORKBENCH"
    else:
        # EEVEE was renamed across versions (BLENDER_EEVEE / BLENDER_EEVEE_NEXT)
        for ident in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            if ident in available:
                scene.render.engine = ident
                break


def scene_bounds(scene):
    pts = []
    for ob in scene.objects:
        if ob.type in {"MESH", "CURVE", "SURFACE", "META", "FONT"} and ob.visible_get():
            pts.extend(ob.matrix_world @ Vector(c) for c in ob.bound_box)
    if not pts:
        return Vector((0, 0, 0)), 2.0
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return (lo + hi) / 2, max((hi - lo).length / 2, 0.01)


def ensure_camera(scene):
    if ARGS.camera and ARGS.camera in bpy.data.objects:
        scene.camera = bpy.data.objects[ARGS.camera]
    if scene.camera:
        return scene.camera
    center, radius = scene_bounds(scene)
    cam_data = bpy.data.cameras.new("ViraCam")
    cam = bpy.data.objects.new("ViraCam", cam_data)
    scene.collection.objects.link(cam)
    dist = radius * 2.8
    cam.location = center + Vector((dist * 0.7, -dist * 0.7, dist * 0.45))
    direction = center - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    ensure_light(scene, center, radius)
    return cam


def ensure_light(scene, center, radius):
    if any(o.type == "LIGHT" for o in scene.objects):
        return
    ld = bpy.data.lights.new("ViraSun", "SUN")
    ld.energy = 3.0
    lo = bpy.data.objects.new("ViraSun", ld)
    lo.rotation_euler = (math.radians(50), 0, math.radians(35))
    scene.collection.objects.link(lo)


def setup_turntable(scene, frames):
    center, radius = scene_bounds(scene)
    cam = ensure_camera(scene)
    pivot = bpy.data.objects.new("ViraPivot", None)
    pivot.location = center
    scene.collection.objects.link(pivot)
    world_mat = cam.matrix_world.copy()
    cam.parent = pivot
    cam.matrix_parent_inverse = pivot.matrix_world.inverted()
    cam.matrix_world = world_mat
    scene.frame_start, scene.frame_end = 1, frames
    pivot.rotation_euler = (0, 0, 0)
    pivot.keyframe_insert("rotation_euler", frame=1)
    pivot.rotation_euler = (0, 0, math.radians(360))
    pivot.keyframe_insert("rotation_euler", frame=frames + 1)
    action = pivot.animation_data.action
    try:
        for fc in action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
    except AttributeError:  # Blender 5 layered actions
        pass


def setup_clay(scene):
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.color_type = "SINGLE"
    sh.single_color = (0.8, 0.8, 0.8)
    sh.show_cavity = True
    try:
        sh.show_object_outline = True
    except Exception:
        pass


ARGS = parse()


def main():
    scene = bpy.context.scene
    os.makedirs(ARGS.out, exist_ok=True)
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = ARGS.width, ARGS.height, 100
    r.image_settings.file_format = "PNG"
    if ARGS.mode == "clay":
        ensure_camera(scene)
        setup_clay(scene)
        r.filepath = os.path.join(ARGS.out, "clay.png")
        bpy.ops.render.render(write_still=True)
    elif ARGS.mode == "still":
        set_engine(scene, ARGS.engine)
        ensure_camera(scene)
        r.filepath = os.path.join(ARGS.out, "still.png")
        bpy.ops.render.render(write_still=True)
    else:
        set_engine(scene, ARGS.engine)
        setup_turntable(scene, ARGS.frames)
        r.filepath = os.path.join(ARGS.out, "frame_")
        bpy.ops.render.render(animation=True)
    print("VIRA_DONE", ARGS.out)


main()
