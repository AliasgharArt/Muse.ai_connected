"""The 21:00 run: scan → Claude scouts & captures → privacy check → preview → Drive + email."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

from . import drive, mailer
from .config import REPO_ROOT, Config
from .discover import discover, mark_scanned
from .preview import run_preview
from .report import build
from .store import Store

# Claude gets only these tools in the unattended run: read files + the `vira` CLI.
# It cannot send email, upload, or run arbitrary commands; sending is done by this code after checks.
ALLOWED_TOOLS = ["Read", "Glob", "Grep", "Bash(vira:*)", "Bash(vira.cmd:*)"]


def log(cfg: Config, msg: str) -> None:
    line = f"{datetime.now():%H:%M:%S} {msg}"
    print(line)
    with open(cfg.logs_dir / f"{date.today():%Y-%m-%d}.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def run_claude(cfg: Config, scan_file: Path, timeout_min: int = 90) -> int:
    prompt = (REPO_ROOT / "prompts" / "nightly.md").read_text(encoding="utf-8")
    prompt = prompt.replace("{{SCAN_FILE}}", str(scan_file)).replace("{{DATE}}", f"{date.today():%Y-%m-%d}")
    cmd = [cfg.tool("claude"), "-p", prompt, "--allowedTools", *ALLOWED_TOOLS, "--output-format", "text"]
    for root in cfg.project_roots:  # let Claude read the project folders (read-only tools)
        cmd += ["--add-dir", str(Path(root["path"]).expanduser())]
    # The CLI refuses send / project decisions while this flag is set (see cli.UNATTENDED_BLOCKED)
    env = dict(os.environ, VIRA_UNATTENDED="1")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout_min * 60, cwd=str(REPO_ROOT), env=env)
    except FileNotFoundError:
        log(cfg, "claude CLI not found — skipping scouting step")
        return 127
    except subprocess.TimeoutExpired:
        log(cfg, "claude timed out")
        return 124
    (cfg.logs_dir / f"{date.today():%Y-%m-%d}_claude.txt").write_text(r.stdout + "\n---\n" + r.stderr, encoding="utf-8")
    log(cfg, f"claude finished with code {r.returncode}")
    return r.returncode


def deliver(cfg: Config, store: Store, kind: str = "daily", scan: dict | None = None, preview: bool = True,
            test: bool = False, dry_run: bool = False) -> str:
    pkg = build(cfg, store, kind=kind, scan=scan, test=test)
    for item_id, findings in pkg.held:
        it = store.get_item(item_id)
        it["status"] = "held"
        it["held_reason"] = [str(f) for f in findings][:10]
        store.save_item(it)
        log(cfg, f"HELD {item_id}: {it['held_reason'][:3]}")
    if pkg.blocked:
        log(cfg, "BLOCKED: day-level text failed privacy check: " + "; ".join(map(str, pkg.blocked[:5])))
        if preview:
            run_preview(pkg, store, cfg.preview_minutes)  # shows why; nothing is sent
        return "blocked"
    if preview:
        decision = run_preview(pkg, store, cfg.preview_minutes)
        if decision != "send":
            log(cfg, "cancelled by user")
            return "cancelled"
    if dry_run:
        log(cfg, f"dry-run: package at {pkg.dir}")
        return "dry-run"
    modes = cfg.delivery
    if "drive" in modes:
        path = drive.deliver(cfg, pkg, test=test)
        log(cfg, f"delivered to Drive for Claude Duet: {path}")
    if "email" in modes:
        if "drive" not in modes and not test:
            pkg.copy_to_drive()
        mailer.send(cfg, pkg)
        log(cfg, f"emailed: {pkg.subject}")
    log(cfg, f"delivered {len(pkg.item_ids)} items")
    if not test:
        for item_id in pkg.item_ids:
            it = store.get_item(item_id)
            it["status"] = "sent"
            it["sent_at"] = datetime.now().isoformat(timespec="seconds")
            store.save_item(it)
        if scan:
            mark_scanned(store, scan)
    return "sent"


def nightly(cfg: Config, skip_claude: bool = False, preview: bool = True, dry_run: bool = False) -> str:
    store = Store(cfg)
    log(cfg, "nightly run started")
    scan = discover(cfg, store, update=False)
    scan_file = cfg.outbox_dir / f"scan_{date.today():%Y-%m-%d}.json"
    scan_file.write_text(json.dumps(scan, ensure_ascii=False, indent=2), encoding="utf-8")
    log(cfg, f"scan: {len(scan['new'])} new, {len(scan['changed'])} changed")
    public_changed = [p for b in ("new", "changed") for p in scan[b] if p["status"] == "public"]
    if public_changed and not skip_claude:
        run_claude(cfg, scan_file)
    status = deliver(cfg, store, "daily", scan=scan, preview=preview, dry_run=dry_run)
    log(cfg, f"nightly run finished: {status}")
    return status


if __name__ == "__main__":
    from .config import load_config

    sys.exit(0 if nightly(load_config()) in ("sent", "cancelled", "dry-run") else 1)
