"""Deliver to Claude Duet through the Google Drive folder (synced by Google Drive for Desktop).

Layout inside drive_folder (e.g. "My Drive/vira_nno_library"):
    README_FOR_DUET.md            what this folder is and how to use it
    library_index.json            every delivered item: id, title, kind, date, drive path
    reports/YYYY-MM-DD_daily.md   human-readable report (Persian)
    reports/YYYY-MM-DD_daily.json the same as structured data (vira-bridge/report@1)
    <item-id>/item.json + media   full-quality files per item
    _TEST/...                     test deliveries (Duet must ignore)
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import REPO_ROOT, Config
from .report import Package

INDEX = "library_index.json"


def _read_index(p: Path) -> dict[str, Any]:
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return {"schema": "vira-bridge/library@1", "page": "vira_nno", "items": {}}


def deliver(cfg: Config, pkg: Package, test: bool = False) -> Path:
    if not cfg.drive_folder:
        raise SystemExit("drive_folder is not set in config.yaml (needed for delivery to Claude Duet)")
    root = cfg.drive_folder / "_TEST" if test else cfg.drive_folder
    reports = root / "reports"
    reports.mkdir(parents=True, exist_ok=True)

    readme = REPO_ROOT / "docs" / "duet-channel.md"
    if readme.exists() and not (cfg.drive_folder / "README_FOR_DUET.md").exists():
        cfg.drive_folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(readme, cfg.drive_folder / "README_FOR_DUET.md")

    stem = f"{pkg.report['date']}_{pkg.report['type']}"
    (reports / f"{stem}.md").write_text(pkg.text, encoding="utf-8")
    (reports / f"{stem}.json").write_text(json.dumps(pkg.report, ensure_ascii=False, indent=2), encoding="utf-8")

    if test:
        # sample thumbnails so the format (and image reading) can be checked
        for att in pkg.attachments:
            if att.suffix.lower() == ".jpg":
                shutil.copy2(att, reports / att.name)
        return reports / f"{stem}.md"

    pkg.copy_to_drive()
    idx_path = root / INDEX
    idx = _read_index(idx_path)
    now = datetime.now().isoformat(timespec="seconds")
    for it in pkg.report["items"]:
        prev = idx["items"].get(it["id"], {})
        idx["items"][it["id"]] = {
            "id": it["id"],
            "title": it["title"],
            "project_public_name": it.get("project_public_name", ""),
            "project_kind": it.get("project_kind", ""),
            "media_kinds": sorted({m["kind"] for m in it.get("media", [])}),
            "drive_path": it.get("drive_path", f"{cfg.drive_folder.name}/{it['id']}/"),
            "first_delivered": prev.get("first_delivered", now),
            "last_delivered": now,
            "report": f"reports/{stem}.md",
        }
    idx["updated"] = now
    tmp = idx_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(idx_path)
    return reports / f"{stem}.md"
