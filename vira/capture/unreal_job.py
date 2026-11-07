"""Runs INSIDE Unreal Editor (Python plugin must be enabled):

    UnrealEditor.exe Project.uproject -ExecutePythonScript="<path>/unreal_job.py"

Job parameters are read from the JSON file named in env var VIRA_UNREAL_JOB:
    {"out": "...", "level": "/Game/Maps/Main", "mode": "cameras|orbit",
     "width": 1920, "height": 1080, "frames": 90, "orbit_target": [x,y,z] | null,
     "orbit_radius": 800, "orbit_height": 250, "quit": true}

- mode "cameras": high-res screenshot from every CameraActor / CineCameraActor in the level
  (if none exist, from the current editor viewport).
- mode "orbit": temporary camera circles a target and saves N frames (turned into video by ffmpeg).

Nothing is saved: the level is not modified on disk (temporary actors are destroyed).
Screenshots are asynchronous in Unreal, so the work runs from a Slate tick callback.
"""
import json
import math
import os

import unreal  # type: ignore

JOB = json.load(open(os.environ["VIRA_UNREAL_JOB"], encoding="utf-8"))
OUT = JOB["out"]
os.makedirs(OUT, exist_ok=True)
W, H = int(JOB.get("width", 1920)), int(JOB.get("height", 1080))

actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
level_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)

if JOB.get("level"):
    level_sub.load_level(JOB["level"])


def all_cameras():
    return [a for a in actor_sub.get_all_level_actors() if isinstance(a, unreal.CameraActor)]


def level_center():
    actors = [a for a in actor_sub.get_all_level_actors() if isinstance(a, unreal.StaticMeshActor)]
    if not actors:
        return unreal.Vector(0, 0, 0)
    xs = [a.get_actor_location() for a in actors]
    n = len(xs)
    return unreal.Vector(sum(v.x for v in xs) / n, sum(v.y for v in xs) / n, sum(v.z for v in xs) / n)


def look_at(src, dst):
    return unreal.MathLibrary.find_look_at_rotation(src, dst)


tasks = []  # list of (camera_actor_or_None, filename)
temp_actors = []

if JOB.get("mode", "cameras") == "cameras":
    cams = all_cameras()
    if cams:
        for i, c in enumerate(cams):
            tasks.append((c, os.path.join(OUT, f"cam_{i:02d}.png")))
    else:
        tasks.append((None, os.path.join(OUT, "viewport.png")))
else:
    target = JOB.get("orbit_target")
    center = unreal.Vector(*target) if target else level_center()
    radius = float(JOB.get("orbit_radius", 800))
    height = float(JOB.get("orbit_height", 250))
    frames = int(JOB.get("frames", 90))
    cam = actor_sub.spawn_actor_from_class(unreal.CineCameraActor, center)
    temp_actors.append(cam)
    for i in range(frames):
        a = 2 * math.pi * i / frames
        tasks.append((("orbit", cam, center, radius, height, a), os.path.join(OUT, f"frame_{i:04d}.png")))

state = {"i": 0, "wait": 0, "handle": None}
WAIT_TICKS = 8  # give the renderer a few frames between shots


def finish():
    for a in temp_actors:
        actor_sub.destroy_actor(a)
    unreal.unregister_slate_post_tick_callback(state["handle"])
    open(os.path.join(OUT, "_done.txt"), "w").write(str(len(tasks)))
    unreal.log("VIRA_DONE " + OUT)
    if JOB.get("quit", True):
        unreal.SystemLibrary.quit_editor()


def tick(_dt):
    if state["wait"] > 0:
        state["wait"] -= 1
        return
    if state["i"] >= len(tasks):
        finish()
        return
    spec, fn = tasks[state["i"]]
    camera = None
    if isinstance(spec, tuple) and spec and spec[0] == "orbit":
        _, cam, center, radius, height, a = spec
        loc = unreal.Vector(center.x + radius * math.cos(a), center.y + radius * math.sin(a), center.z + height)
        cam.set_actor_location_and_rotation(loc, look_at(loc, center), False, False)
        camera = cam
    else:
        camera = spec
    unreal.AutomationLibrary.take_high_res_screenshot(W, H, fn, camera)
    state["i"] += 1
    state["wait"] = WAIT_TICKS


state["handle"] = unreal.register_slate_post_tick_callback(tick)
