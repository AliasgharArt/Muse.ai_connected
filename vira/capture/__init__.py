"""Capture helpers that turn projects into post-ready media.

Each function writes files into ``out_dir`` and returns the list of produced files.
They are called through the CLI (``vira capture ...``) so that Claude only needs one
allowed command, and the user's project files are never modified.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ..config import Config

HERE = Path(__file__).resolve().parent


def _run(cmd: list[str], timeout: int = 3600, env: dict | None = None) -> subprocess.CompletedProcess:
    print("» " + " ".join(f'"{c}"' if " " in c else c for c in cmd), file=sys.stderr)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env,
                          encoding="utf-8", errors="replace")


def _need(exe: str) -> str:
    found = shutil.which(exe) or (exe if Path(exe).exists() else None)
    if not found:
        raise SystemExit(f"Tool not found: {exe} — set its path under `tools:` in config.yaml")
    return found


# ------------------------------------------------------------------ video utils
def frames_to_video(cfg: Config, frames_dir: Path, pattern: str, out_file: Path, fps: int | None = None) -> Path:
    ffmpeg = _need(cfg.tool("ffmpeg"))
    fps = fps or int(cfg.render_opt("fps", 30))
    cmd = [ffmpeg, "-y", "-framerate", str(fps), "-i", str(frames_dir / pattern),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
           "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-movflags", "+faststart", str(out_file)]
    r = _run(cmd)
    if r.returncode != 0:
        raise SystemExit("ffmpeg failed:\n" + r.stderr[-2000:])
    return out_file


def record_window(cfg: Config, out_file: Path, seconds: int = 10, window_title: str | None = None) -> Path:
    """Screen recording on Windows using ffmpeg gdigrab (desktop or a single window)."""
    ffmpeg = _need(cfg.tool("ffmpeg"))
    src = f"title={window_title}" if window_title else "desktop"
    cmd = [ffmpeg, "-y", "-f", "gdigrab", "-framerate", "30", "-t", str(seconds), "-i", src,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", str(out_file)]
    r = _run(cmd, timeout=seconds + 60)
    if r.returncode != 0:
        raise SystemExit("screen recording failed:\n" + r.stderr[-2000:])
    return out_file


# ---------------------------------------------------------------------- blender
def blender(cfg: Config, blend_file: Path, out_dir: Path, mode: str = "still", engine: str = "eevee",
            story: bool = False, frames: int | None = None, camera: str = "") -> list[Path]:
    exe = _need(cfg.tool("blender"))
    w, h = cfg.render_opt("story_resolution" if story else "still_resolution", [1080, 1350])
    frames = frames or int(cfg.render_opt("turntable_frames", 120))
    work = Path(tempfile.mkdtemp(prefix="vira_blend_"))
    cmd = [exe, "-b", str(blend_file), "-P", str(HERE / "blender_job.py"), "--",
           "--out", str(work), "--mode", mode, "--width", str(w), "--height", str(h),
           "--frames", str(frames), "--engine", engine]
    if camera:
        cmd += ["--camera", camera]
    r = _run(cmd, timeout=6 * 3600)
    if "VIRA_DONE" not in r.stdout:
        raise SystemExit("Blender render failed:\n" + (r.stdout[-1500:] + r.stderr[-1500:]))
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = blend_file.stem
    if mode == "turntable":
        out = frames_to_video(cfg, work, "frame_%04d.png", out_dir / f"{stem}_turntable.mp4")
        produced = [out]
    else:
        src = work / ("clay.png" if mode == "clay" else "still.png")
        dst = out_dir / f"{stem}_{mode}.png"
        shutil.copy2(src, dst)
        produced = [dst]
    shutil.rmtree(work, ignore_errors=True)
    return produced


# ----------------------------------------------------------------------- unreal
def unreal(cfg: Config, uproject: Path, out_dir: Path, mode: str = "cameras", level: str = "",
           frames: int = 90, orbit_target: list[float] | None = None, radius: float = 800,
           height: float = 250, story: bool = False, timeout: int = 3600) -> list[Path]:
    exe = _need(cfg.tool("unreal_editor"))
    w, h = (1080, 1920) if story else (1920, 1080)
    work = Path(tempfile.mkdtemp(prefix="vira_ue_"))
    job = {"out": str(work).replace("\\", "/"), "level": level, "mode": mode, "width": w, "height": h,
           "frames": frames, "orbit_target": orbit_target, "orbit_radius": radius, "orbit_height": height,
           "quit": True}
    job_file = work / "job.json"
    job_file.write_text(json.dumps(job), encoding="utf-8")
    env = dict(os.environ, VIRA_UNREAL_JOB=str(job_file))
    script = str(HERE / "unreal_job.py").replace("\\", "/")
    cmd = [exe, str(uproject), f"-ExecutePythonScript={script}", "-unattended", "-nosplash", "-nopause"]
    proc = subprocess.Popen(cmd, env=env)
    t0 = time.time()
    while not (work / "_done.txt").exists():
        if proc.poll() is not None or time.time() - t0 > timeout:
            break
        time.sleep(3)
    try:
        proc.wait(timeout=120)
    except subprocess.TimeoutExpired:
        proc.kill()
    shots = sorted(work.glob("*.png"))
    if not shots:
        raise SystemExit("Unreal produced no screenshots (is the Python Editor Script Plugin enabled?)")
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = uproject.stem
    if mode == "orbit":
        produced = [frames_to_video(cfg, work, "frame_%04d.png", out_dir / f"{stem}_orbit.mp4")]
    else:
        produced = []
        for s in shots:
            dst = out_dir / f"{stem}_{s.name}"
            shutil.copy2(s, dst)
            produced.append(dst)
    shutil.rmtree(work, ignore_errors=True)
    return produced


# -------------------------------------------------------------------------- web
def web(cfg: Config, url: str, out_dir: Path, story: bool = False, video_seconds: int = 0,
        full_page: bool = False) -> list[Path]:
    """Screenshot (and optionally a scrolling video) of a running site/app via Playwright."""
    from playwright.sync_api import sync_playwright  # optional dependency

    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = (390, 844) if story else (1440, 900)
    scale = 3 if story else 2
    produced: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx_args = {"viewport": {"width": w, "height": h}, "device_scale_factor": scale}
        if video_seconds:
            ctx_args["record_video_dir"] = str(out_dir / "_video")
            ctx_args["record_video_size"] = {"width": w, "height": h}
        ctx = browser.new_context(**ctx_args)
        page = ctx.new_page()
        page.goto(url, wait_until="networkidle")
        shot = out_dir / ("web_story.png" if story else "web.png")
        page.screenshot(path=str(shot), full_page=full_page)
        produced.append(shot)
        if video_seconds:
            steps = max(1, video_seconds * 2)
            for _ in range(steps):
                page.mouse.wheel(0, h // 3)
                page.wait_for_timeout(500)
            vid_path = Path(page.video.path())
            ctx.close()
            final = out_dir / "web_scroll.webm"
            shutil.move(str(vid_path), final)
            shutil.rmtree(out_dir / "_video", ignore_errors=True)
            produced.append(final)
        else:
            ctx.close()
        browser.close()
    return produced


# ----------------------------------------------------------------------- screen
def screen(out_file: Path, window_title: str | None = None) -> Path:
    """Screenshot of the desktop or of one window (behind-the-scenes shots)."""
    from PIL import ImageGrab

    bbox = None
    if window_title:
        try:
            import pygetwindow as gw  # optional, Windows only

            wins = [w for w in gw.getWindowsWithTitle(window_title) if w.width > 0]
            if wins:
                win = wins[0]
                try:
                    win.activate()
                    time.sleep(0.8)
                except Exception:
                    pass
                bbox = (win.left, win.top, win.right, win.bottom)
        except ImportError:
            pass
    img = ImageGrab.grab(bbox=bbox, all_screens=bbox is None)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_file)
    return out_file


# ---------------------------------------------------------------- compositions
def before_after(before: Path, after: Path, out_file: Path, vertical: bool = False) -> Path:
    """Side-by-side (or stacked) comparison image, 1080 wide, for carousels/stories."""
    from PIL import Image

    a, b = Image.open(before).convert("RGB"), Image.open(after).convert("RGB")
    if vertical:
        w = 1080
        a = a.resize((w, int(a.height * w / a.width)))
        b = b.resize((w, int(b.height * w / b.width)))
        canvas = Image.new("RGB", (w, a.height + b.height + 12), "white")
        canvas.paste(a, (0, 0))
        canvas.paste(b, (0, a.height + 12))
    else:
        h = 1080
        a = a.resize((int(a.width * h / a.height), h))
        b = b.resize((int(b.width * h / b.height), h))
        canvas = Image.new("RGB", (a.width + b.width + 12, h), "white")
        canvas.paste(a, (0, 0))
        canvas.paste(b, (a.width + 12, 0))
    out_file.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_file, quality=92)
    return out_file
