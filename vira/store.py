"""Local content library: projects registry, content items, and daily summaries.

Everything lives under ``data_dir`` on the user's machine. Local paths are kept here
for Claude's use but are NEVER included in what is sent to Claude Duet (see ``public_item``).
"""
from __future__ import annotations

import json
import secrets
import shutil
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .config import Config

PROJECT_STATUSES = ("public", "private", "pending")
ITEM_STATUSES = ("draft", "ready", "sent", "held")
MEDIA_KINDS = ("final", "video", "before_after", "process", "behind_the_scenes")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _read_json(p: Path, default: Any) -> Any:
    if not p.exists():
        return default
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _write_json(p: Path, data: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    tmp.replace(p)


def norm_path(p: str | Path) -> str:
    return str(Path(p).expanduser().resolve())


class Store:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.projects_file = cfg.data_dir / "projects.json"

    # ------------------------------------------------------------------ projects
    def projects(self) -> dict[str, dict[str, Any]]:
        return _read_json(self.projects_file, {})

    def save_projects(self, projects: dict[str, dict[str, Any]]) -> None:
        _write_json(self.projects_file, projects)

    def get_project(self, path: str | Path) -> dict[str, Any] | None:
        return self.projects().get(norm_path(path))

    def upsert_project(self, path: str | Path, **fields: Any) -> dict[str, Any]:
        key = norm_path(path)
        projects = self.projects()
        proj = projects.get(key) or {
            "path": key,
            "name": Path(key).name,
            "status": "pending",
            "public_name": "",
            "kind": "",
            "added": _now(),
        }
        if "status" in fields and fields["status"] not in PROJECT_STATUSES:
            raise ValueError(f"status must be one of {PROJECT_STATUSES}")
        proj.update({k: v for k, v in fields.items() if v is not None})
        projects[key] = proj
        self.save_projects(projects)
        return proj

    def project_status(self, path: str | Path) -> str:
        proj = self.get_project(path)
        return proj["status"] if proj else "pending"

    # --------------------------------------------------------------------- items
    def new_item_id(self) -> str:
        return f"vn-{date.today():%Y%m%d}-{secrets.token_hex(2)}"

    def item_dir(self, item_id: str) -> Path:
        return self.cfg.items_dir / item_id

    def create_item(self, project: str | Path, title: str, **fields: Any) -> dict[str, Any]:
        proj = self.get_project(project)
        if not proj:
            raise ValueError(f"Unknown project: {project}. Register it first with `vira project set`.")
        item_id = self.new_item_id()
        while self.item_dir(item_id).exists():
            item_id = self.new_item_id()
        item = {
            "id": item_id,
            "created": _now(),
            "updated": _now(),
            "status": "draft",
            "project_path": proj["path"],
            "project_public_name": proj.get("public_name") or "",
            "project_kind": proj.get("kind") or "",
            "title": title,
            "story": "",
            "technical": "",
            "post_ideas": [],
            "story_ideas": [],
            "series_idea": "",
            "caption": "",
            "hashtags": [],
            "media": [],
        }
        item.update({k: v for k, v in fields.items() if v is not None})
        self.save_item(item)
        return item

    def save_item(self, item: dict[str, Any]) -> None:
        item["updated"] = _now()
        _write_json(self.item_dir(item["id"]) / "item.json", item)

    def get_item(self, item_id: str) -> dict[str, Any]:
        p = self.item_dir(item_id) / "item.json"
        if not p.exists():
            raise ValueError(f"Unknown item: {item_id}")
        return _read_json(p, {})

    def items(self, status: str | None = None) -> list[dict[str, Any]]:
        out = []
        if not self.cfg.items_dir.exists():
            return out
        for d in sorted(self.cfg.items_dir.iterdir()):
            f = d / "item.json"
            if f.exists():
                it = _read_json(f, {})
                if status is None or it.get("status") == status:
                    out.append(it)
        return out

    def add_media(self, item_id: str, src: str | Path, kind: str, description: str = "") -> dict[str, Any]:
        if kind not in MEDIA_KINDS:
            raise ValueError(f"kind must be one of {MEDIA_KINDS}")
        item = self.get_item(item_id)
        src = Path(src)
        if not src.exists():
            raise FileNotFoundError(src)
        media_dir = self.item_dir(item_id) / "media"
        media_dir.mkdir(parents=True, exist_ok=True)
        n = len(item["media"]) + 1
        dest = media_dir / f"{n:02d}_{kind}{src.suffix.lower()}"
        shutil.copy2(src, dest)
        entry = {"file": dest.name, "kind": kind, "description": description}
        item["media"].append(entry)
        self.save_item(item)
        return entry

    # ---------------------------------------------------------------- day notes
    def day_file(self, day: date | None = None) -> Path:
        d = day or date.today()
        return self.cfg.data_dir / "days" / f"{d:%Y-%m-%d}.json"

    def get_day(self, day: date | None = None) -> dict[str, Any]:
        return _read_json(self.day_file(day), {"summary": "", "private_work": []})

    def set_day(self, data: dict[str, Any], day: date | None = None) -> None:
        _write_json(self.day_file(day), data)

    # ------------------------------------------------------------ public export
    @staticmethod
    def public_item(item: dict[str, Any]) -> dict[str, Any]:
        """The only representation of an item that ever leaves the machine."""
        keep = (
            "id", "created", "title", "project_public_name", "project_kind", "story", "technical",
            "post_ideas", "story_ideas", "series_idea", "caption", "hashtags",
        )
        out = {k: item.get(k) for k in keep}
        out["media"] = [
            {"file": m["file"], "kind": m["kind"], "description": m.get("description", "")}
            for m in item.get("media", [])
        ]
        return out
