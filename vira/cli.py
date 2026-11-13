"""`vira` — the single command Claude (and you) use to work with the content library.

Examples:
  vira project list --status pending
  vira project set "D:/Projects/Unreal/Forest" --status public --public-name "Forest Scene"
  vira scan
  vira item new --project "D:/Projects/Unreal/Forest" --title "Golden hour forest" --story "..." --post-idea "carousel ..."
  vira capture blender "D:/Projects/Blender/Car/car.blend" --item vn-20261107-ab12 --mode turntable
  vira capture unreal "D:/Projects/Unreal/Forest/Forest.uproject" --item vn-... --mode cameras
  vira item update vn-... --status ready
  vira day set --summary "..." --post "..." --story "..." --caption "..."
  vira send --type archive        # preview, then Drive + email
  vira nightly                     # what the scheduled task runs
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from .config import load_config
from .store import ITEM_STATUSES, MEDIA_KINDS, PROJECT_STATUSES, Store


UNATTENDED_BLOCKED = {"send", "nightly", "secret"}


def _out(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _require_public(store: Store, item: dict) -> None:
    proj = store.get_project(item["project_path"])
    if not proj or proj.get("status") != "public":
        raise SystemExit(f"Refused: project of {item['id']} is not public. Ask the user first, then "
                         f"`vira project set <path> --status public`.")


def _attach(store: Store, item_id: str, files: list[Path], kind: str, desc: str) -> None:
    for f in files:
        k = kind
        if kind == "auto":
            k = "video" if f.suffix.lower() in {".mp4", ".mov", ".webm", ".mkv", ".gif"} else "final"
        e = store.add_media(item_id, f, k, desc)
        print(f"added {e['file']} ({k})")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="vira", description="Vira Bridge — content scout for vira_nno / Claude Duet")
    ap.add_argument("--config")
    sub = ap.add_subparsers(dest="cmd", required=True)

    # project
    pr = sub.add_parser("project").add_subparsers(dest="sub", required=True)
    p = pr.add_parser("list"); p.add_argument("--status", choices=PROJECT_STATUSES)
    p = pr.add_parser("set"); p.add_argument("path"); p.add_argument("--status", choices=PROJECT_STATUSES)
    p.add_argument("--public-name"); p.add_argument("--kind"); p.add_argument("--note")
    p.add_argument("--sensitive", nargs="*", help="extra words that must never appear in outgoing text")

    sub.add_parser("scan", help="find projects; list new/changed (does not mark them as processed)")

    # item
    it = sub.add_parser("item").add_subparsers(dest="sub", required=True)

    def item_fields(x):
        x.add_argument("--title"); x.add_argument("--story"); x.add_argument("--technical")
        x.add_argument("--post-idea", action="append"); x.add_argument("--story-idea", action="append")
        x.add_argument("--series"); x.add_argument("--caption"); x.add_argument("--hashtag", action="append")

    p = it.add_parser("new"); p.add_argument("--project", required=True); item_fields(p)
    p = it.add_parser("update"); p.add_argument("id"); item_fields(p); p.add_argument("--status", choices=ITEM_STATUSES)
    p = it.add_parser("media"); p.add_argument("id"); p.add_argument("file")
    p.add_argument("--kind", choices=MEDIA_KINDS + ("auto",), default="auto"); p.add_argument("--desc", default="")
    p = it.add_parser("list"); p.add_argument("--status", choices=ITEM_STATUSES)
    p = it.add_parser("show"); p.add_argument("id")

    # capture
    cap = sub.add_parser("capture").add_subparsers(dest="sub", required=True)

    def cap_common(x):
        x.add_argument("--item", required=True); x.add_argument("--kind", choices=MEDIA_KINDS + ("auto",), default="auto")
        x.add_argument("--desc", default=""); x.add_argument("--story", action="store_true", help="9:16 vertical")

    p = cap.add_parser("blender"); p.add_argument("blend"); cap_common(p)
    p.add_argument("--mode", choices=["still", "turntable", "clay"], default="still")
    p.add_argument("--engine", choices=["eevee", "cycles", "workbench"], default="eevee")
    p.add_argument("--frames", type=int); p.add_argument("--camera", default="")
    p = cap.add_parser("unreal"); p.add_argument("uproject"); cap_common(p)
    p.add_argument("--mode", choices=["cameras", "orbit"], default="cameras"); p.add_argument("--level", default="")
    p.add_argument("--frames", type=int, default=90); p.add_argument("--target", type=float, nargs=3)
    p.add_argument("--radius", type=float, default=800); p.add_argument("--height", type=float, default=250)
    p = cap.add_parser("web"); p.add_argument("url"); cap_common(p)
    p.add_argument("--video", type=int, default=0, help="seconds of scrolling video"); p.add_argument("--full-page", action="store_true")
    p = cap.add_parser("screen"); cap_common(p); p.add_argument("--window")
    p = cap.add_parser("record"); cap_common(p); p.add_argument("--window"); p.add_argument("--seconds", type=int, default=10)
    p = cap.add_parser("before-after"); p.add_argument("before"); p.add_argument("after"); cap_common(p)
    p.add_argument("--vertical", action="store_true")
    p = cap.add_parser("file", help="attach an existing render/video from the project"); p.add_argument("file"); cap_common(p)

    # day
    d = sub.add_parser("day").add_subparsers(dest="sub", required=True)
    p = d.add_parser("set"); p.add_argument("--summary"); p.add_argument("--post"); p.add_argument("--story"); p.add_argument("--caption")
    d.add_parser("show")

    sub.add_parser("check", help="privacy check of everything that would be sent")
    p = sub.add_parser("build"); p.add_argument("--type", choices=["daily", "archive"], default="daily"); p.add_argument("--test", action="store_true")
    p = sub.add_parser("send"); p.add_argument("--type", choices=["daily", "archive"], default="daily")
    p.add_argument("--no-preview", action="store_true"); p.add_argument("--test", action="store_true"); p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("nightly"); p.add_argument("--skip-claude", action="store_true"); p.add_argument("--no-preview", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("secret").add_subparsers(dest="sub", required=True)
    s.add_parser("set", help="store the Gmail App Password in the OS keyring")

    a = ap.parse_args(argv)
    if os.environ.get("VIRA_UNATTENDED") == "1" and (
        a.cmd in UNATTENDED_BLOCKED or (a.cmd == "project" and a.sub == "set")
    ):
        raise SystemExit(f"Refused in unattended run: `vira {a.cmd}` needs the user.")
    cfg = load_config(a.config)
    store = Store(cfg)

    if a.cmd == "project":
        if a.sub == "list":
            _out([p for p in store.projects().values() if not a.status or p["status"] == a.status])
        else:
            fields = {"status": a.status, "public_name": a.public_name, "kind": a.kind, "note": a.note}
            if a.sensitive is not None:
                fields["sensitive_terms"] = a.sensitive
            _out(store.upsert_project(a.path, **fields))

    elif a.cmd == "scan":
        from .discover import discover
        _out(discover(cfg, store, update=False))

    elif a.cmd == "item":
        if a.sub in ("new", "update"):
            fields = {"title": a.title, "story": a.story, "technical": a.technical, "post_ideas": a.post_idea,
                      "story_ideas": a.story_idea, "series_idea": a.series, "caption": a.caption, "hashtags": a.hashtag}
            fields = {k: v for k, v in fields.items() if v is not None}
            if a.sub == "new":
                proj = store.get_project(a.project)
                if not proj or proj["status"] != "public":
                    raise SystemExit("Refused: project is not public. Ask the user, then `vira project set <path> --status public`.")
                title = fields.pop("title", None) or proj["name"]
                _out(store.create_item(a.project, title, **fields))
            else:
                item = store.get_item(a.id)
                item.update(fields)
                if a.status:
                    if a.status == "ready":
                        _require_public(store, item)
                        if not item["media"]:
                            raise SystemExit("Refused: an item needs at least one media file before it is ready.")
                    item["status"] = a.status
                store.save_item(item)
                _out(item)
        elif a.sub == "media":
            item = store.get_item(a.id); _require_public(store, item)
            _attach(store, a.id, [Path(a.file)], a.kind, a.desc)
        elif a.sub == "list":
            _out([{k: i[k] for k in ("id", "status", "title", "project_public_name")} | {"media": len(i["media"])}
                  for i in store.items(a.status)])
        else:
            _out(store.get_item(a.id))

    elif a.cmd == "capture":
        from . import capture
        item = store.get_item(a.item)
        _require_public(store, item)
        tmp = Path(tempfile.mkdtemp(prefix="vira_cap_"))
        if a.sub == "blender":
            files = capture.blender(cfg, Path(a.blend), tmp, a.mode, a.engine, a.story, a.frames, a.camera)
            kind = {"turntable": "video", "clay": "process"}.get(a.mode, "final") if a.kind == "auto" else a.kind
        elif a.sub == "unreal":
            files = capture.unreal(cfg, Path(a.uproject), tmp, a.mode, a.level, a.frames, a.target, a.radius, a.height, a.story)
            kind = ("video" if a.mode == "orbit" else "final") if a.kind == "auto" else a.kind
        elif a.sub == "web":
            files = capture.web(cfg, a.url, tmp, a.story, a.video, a.full_page); kind = a.kind
        elif a.sub == "screen":
            files = [capture.screen(tmp / "screen.png", a.window)]
            kind = "behind_the_scenes" if a.kind == "auto" else a.kind
        elif a.sub == "record":
            files = [capture.record_window(cfg, tmp / "screen.mp4", a.seconds, a.window)]
            kind = "behind_the_scenes" if a.kind == "auto" else a.kind
        elif a.sub == "before-after":
            files = [capture.before_after(Path(a.before), Path(a.after), tmp / "before_after.jpg", a.vertical)]
            kind = "before_after"
        else:
            files = [Path(a.file)]; kind = a.kind
        _attach(store, a.item, files, kind, a.desc)

    elif a.cmd == "day":
        if a.sub == "set":
            day = store.get_day()
            for k in ("summary", "post", "story", "caption"):
                if getattr(a, k) is not None:
                    day[k] = getattr(a, k)
            store.set_day(day)
        _out(store.get_day())

    elif a.cmd == "check":
        from .report import build
        pkg = build(cfg, store, kind="daily")
        _out({"would_send": pkg.item_ids, "held": {i: [str(f) for f in fs] for i, fs in pkg.held},
              "blocked_day_text": [str(f) for f in pkg.blocked]})

    elif a.cmd == "build":
        from .report import build
        pkg = build(cfg, store, kind=a.type, test=a.test)
        print(pkg.dir); print(pkg.subject); print(pkg.text)

    elif a.cmd == "send":
        from .nightly import deliver
        print(deliver(cfg, store, a.type, preview=not a.no_preview, test=a.test, dry_run=a.dry_run))

    elif a.cmd == "nightly":
        from .nightly import nightly
        status = nightly(cfg, skip_claude=a.skip_claude, preview=not a.no_preview, dry_run=a.dry_run)
        return 0 if status in ("sent", "cancelled", "dry-run") else 1

    elif a.cmd == "secret":
        import getpass
        import keyring
        from .mailer import KEYRING_SERVICE
        pw = getpass.getpass(f"Gmail App Password for {cfg.gmail_address}: ").replace(" ", "")
        keyring.set_password(KEYRING_SERVICE, cfg.gmail_address, pw)
        print("saved to the system keyring")
    return 0


if __name__ == "__main__":
    sys.exit(main())
