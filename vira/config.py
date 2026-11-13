"""Loading and resolving Vira Bridge configuration."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = REPO_ROOT / "config.yaml"


@dataclass
class Config:
    raw: dict[str, Any]
    path: Path | None = None
    data_dir: Path = field(init=False)

    def __post_init__(self) -> None:
        self.data_dir = Path(os.path.expanduser(self.raw.get("data_dir") or "~/ViraBridge"))

    # --- convenience accessors -------------------------------------------------
    @property
    def gmail_address(self) -> str:
        return (self.raw.get("gmail") or {}).get("address", "")

    @property
    def gmail_to(self) -> str:
        g = self.raw.get("gmail") or {}
        return g.get("to") or g.get("address", "")

    @property
    def delivery(self) -> set[str]:
        """'drive' (Claude Duet reads the Drive folder), 'email', or both: 'drive,email'."""
        v = str(self.raw.get("delivery") or "drive")
        modes = {m.strip() for m in v.replace("+", ",").split(",") if m.strip()}
        bad = modes - {"drive", "email"}
        if bad or not modes:
            raise SystemExit(f"delivery must be drive, email or drive,email (got {v!r})")
        return modes

    @property
    def drive_folder(self) -> Path | None:
        v = self.raw.get("drive_folder")
        return Path(os.path.expanduser(v)) if v else None

    @property
    def project_roots(self) -> list[dict[str, Any]]:
        return list(self.raw.get("project_roots") or [])

    def tool(self, name: str) -> str:
        return (self.raw.get("tools") or {}).get(name, name)

    @property
    def preview_minutes(self) -> float:
        return float((self.raw.get("schedule") or {}).get("preview_minutes", 10))

    def render_opt(self, key: str, default: Any) -> Any:
        return (self.raw.get("render") or {}).get(key, default)

    # --- paths ----------------------------------------------------------------
    @property
    def items_dir(self) -> Path:
        return self.data_dir / "items"

    @property
    def outbox_dir(self) -> Path:
        return self.data_dir / "outbox"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.items_dir, self.outbox_dir, self.logs_dir, self.data_dir / "days"):
            d.mkdir(parents=True, exist_ok=True)


def load_config(path: str | Path | None = None) -> Config:
    p = Path(path) if path else Path(os.environ.get("VIRA_CONFIG", DEFAULT_CONFIG))
    if not p.exists():
        example = REPO_ROOT / "config.example.yaml"
        raise SystemExit(
            f"Config not found: {p}\nCopy {example.name} to config.yaml and edit it (install.ps1 does this)."
        )
    with open(p, encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    cfg = Config(raw=raw, path=p)
    cfg.ensure_dirs()
    return cfg
