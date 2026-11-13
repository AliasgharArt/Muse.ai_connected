"""Find projects under the configured roots and detect which ones changed."""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from .config import Config
from .store import Store, norm_path

SKIP_DIRS = {
    ".git", "node_modules", "Intermediate", "Saved", "DerivedDataCache", "Binaries", "Build",
    "__pycache__", ".venv", "venv", "dist", ".next", ".cache", "obj", "bin", ".vs", ".idea",
}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".exr", ".tif", ".tiff"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".gif"}
MAX_FILES = 20000


def detect_kind(path: Path) -> str:
    try:
        names = [e.name for e in os.scandir(path)]
    except OSError:
        return "unknown"
    if any(n.endswith(".uproject") for n in names):
        return "unreal"
    if any(n.endswith(".blend") for n in names):
        return "blender"
    code_markers = {".git", "package.json", "pyproject.toml", "requirements.txt", "Cargo.toml", "go.mod", "CLAUDE.md"}
    if code_markers & set(names) or any(n.endswith((".sln", ".csproj")) for n in names):
        return "code"
    if any(Path(n).suffix.lower() in IMAGE_EXT | VIDEO_EXT for n in names):
        return "media"
    # look one level deeper for .blend files
    for e in os.scandir(path):
        if e.is_dir() and e.name not in SKIP_DIRS:
            try:
                if any(x.name.endswith(".blend") for x in os.scandir(e.path)):
                    return "blender"
            except OSError:
                pass
    return "unknown"


def fingerprint(path: Path) -> dict[str, Any]:
    """Latest modification time + a few recently changed files (relative paths)."""
    latest = 0.0
    recent: list[tuple[float, str]] = []
    count = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in files:
            count += 1
            if count > MAX_FILES:
                break
            fp = os.path.join(root, fn)
            try:
                m = os.path.getmtime(fp)
            except OSError:
                continue
            latest = max(latest, m)
            recent.append((m, os.path.relpath(fp, path)))
        if count > MAX_FILES:
            break
    recent.sort(reverse=True)
    return {"latest_mtime": latest, "recent_files": [r for _, r in recent[:15]], "file_count": count}


def discover(cfg: Config, store: Store, update: bool = True) -> dict[str, Any]:
    """Walk roots; register new projects as pending; report which changed since last scan."""
    projects = store.projects()
    result: dict[str, list[dict[str, Any]]] = {"new": [], "changed": [], "unchanged": []}
    for root in cfg.project_roots:
        rp = Path(os.path.expanduser(root["path"]))
        if not rp.is_dir():
            continue
        for entry in sorted(os.scandir(rp), key=lambda e: e.name):
            if not entry.is_dir() or entry.name.startswith(".") or entry.name in SKIP_DIRS:
                continue
            p = Path(entry.path)
            key = norm_path(p)
            fp = fingerprint(p)
            proj = projects.get(key)
            if proj is None:
                proj = {
                    "path": key, "name": p.name, "status": "pending", "public_name": "",
                    "kind": root.get("kind") or detect_kind(p),
                    "added": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "last_mtime": 0.0,
                }
                projects[key] = proj
                bucket = "new"
            elif fp["latest_mtime"] > float(proj.get("last_mtime") or 0):
                bucket = "changed"
            else:
                bucket = "unchanged"
            summary = {
                "path": key, "name": proj["name"], "status": proj["status"], "kind": proj.get("kind"),
                "public_name": proj.get("public_name", ""),
            }
            if bucket != "unchanged":
                summary["recent_files"] = fp["recent_files"]
            summary["latest_mtime"] = fp["latest_mtime"]
            result[bucket].append(summary)
            if update:
                proj["last_mtime"] = fp["latest_mtime"]
                proj["last_scanned"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    # New projects are always registered (as pending) so the user can be asked about them.
    store.save_projects(projects)
    return result


def mark_scanned(store: Store, scan: dict[str, Any]) -> None:
    """Commit fingerprints after a successful nightly run, so failed runs are retried next night."""
    projects = store.projects()
    for bucket in ("new", "changed"):
        for s in scan.get(bucket, []):
            proj = projects.get(s["path"])
            # pending projects stay "unseen" until the user decides, so their work is picked up later
            if proj and proj.get("status") != "pending":
                proj["last_mtime"] = s["latest_mtime"]
                proj["last_scanned"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    store.save_projects(projects)
