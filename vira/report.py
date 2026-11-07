"""Build the outgoing package for Bodhi: report.json, Persian text/HTML body, attachments, Drive copy."""
from __future__ import annotations

import html
import json
import shutil
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from .config import Config
from .privacy import Finding, private_terms, scan_obj
from .store import Store

SCHEMA = "vira-bridge/report@1"
PAGE = "vira_nno"
ATTACH_LIMIT = 18 * 1024 * 1024  # Gmail allows 25MB incl. base64 overhead
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}

KIND_FA = {
    "final": "تصویر نهایی",
    "video": "ویدیو",
    "before_after": "قبل / بعد",
    "process": "مراحل کار",
    "behind_the_scenes": "پشت صحنه",
}


@dataclass
class Package:
    dir: Path
    subject: str
    text: str
    html: str
    report: dict[str, Any]
    attachments: list[Path] = field(default_factory=list)
    held: list[tuple[str, list[Finding]]] = field(default_factory=list)
    blocked: list[Finding] = field(default_factory=list)
    item_ids: list[str] = field(default_factory=list)
    drive_copies: list[tuple[Path, Path]] = field(default_factory=list)
    drive_json: list[tuple[Path, dict[str, Any]]] = field(default_factory=list)

    def copy_to_drive(self) -> None:
        """Runs only after the preview was approved."""
        for dest, data in self.drive_json:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        for src, dest in self.drive_copies:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)


def private_work_lines(scan: dict[str, Any] | None) -> list[str]:
    """Generic, name-free lines for non-public work (written by code, not by the model)."""
    if not scan:
        return []
    n = sum(1 for b in ("new", "changed") for p in scan.get(b, []) if p.get("status") != "public")
    if n == 0:
        return []
    if n == 1:
        return ["روی یک پروژه‌ی خصوصی کار شد (جزئیات قابل انتشار نیست)."]
    return [f"روی {n} پروژه‌ی خصوصی کار شد (جزئیات قابل انتشار نیست)."]


def _thumb(src: Path, dst: Path, max_side: int = 1280) -> Path:
    from PIL import Image

    im = Image.open(src).convert("RGB")
    im.thumbnail((max_side, max_side))
    im.save(dst, "JPEG", quality=82)
    return dst


def build(cfg: Config, store: Store, kind: str = "daily", scan: dict[str, Any] | None = None,
          test: bool = False, day: date | None = None, items: list[dict[str, Any]] | None = None) -> Package:
    day = day or date.today()
    out = cfg.outbox_dir / f"{day:%Y-%m-%d}_{kind}{'_test' if test else ''}"
    if out.exists():
        shutil.rmtree(out)
    (out / "attachments").mkdir(parents=True)

    projects = store.projects()
    terms = private_terms(projects)
    sample = False
    if items is not None:
        candidates = items
    else:
        candidates = store.items(status="ready")
        if test and not candidates:
            from .sample import sample_items
            candidates, sample = sample_items(out / "_sample"), True

    good: list[dict[str, Any]] = []
    held: list[tuple[str, list[Finding]]] = []
    for it in candidates:
        proj = projects.get(it.get("project_path", ""))
        is_sample = test and (sample or it.get("_sample"))
        if not is_sample and (not proj or proj.get("status") != "public"):
            held.append((it["id"], [Finding("project_not_public", it["id"], it.get("title", ""))]))
            continue
        pub = Store.public_item(it)
        f = scan_obj(pub, terms)
        if f:
            held.append((it["id"], f))
        else:
            good.append(it)

    dayinfo = store.get_day(day)
    work_done = [{"title": it["title"], "description": it.get("story") or it.get("technical") or ""} for it in good]
    private_lines = private_work_lines(scan)
    for line in private_lines:
        work_done.append({"title": "کار خصوصی", "description": line})

    first = good[0] if good else {}
    summary = dayinfo.get("summary") or (
        "امروز روز کاری آرامی بود و نمونه‌کار تازه‌ای برای انتشار آماده نشد." if not good
        else f"امروز {len(good)} مورد محتوای قابل انتشار آماده شد."
    )
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "type": kind,
        "test": test,
        "page": PAGE,
        "date": f"{day:%Y-%m-%d}",
        "summary": summary,
        "work_done": work_done,
        "post_suggestion": dayinfo.get("post") or ((first.get("post_ideas") or [""])[0] if first else ""),
        "story_suggestion": dayinfo.get("story") or ((first.get("story_ideas") or [""])[0] if first else ""),
        "caption": dayinfo.get("caption") or (first.get("caption", "") if first else ""),
        "drive_folder": cfg.drive_folder.name if cfg.drive_folder else None,
        "items": [],
    }

    # privacy check on day-level text (summary, suggestions, caption)
    day_level = {k: report[k] for k in ("summary", "post_suggestion", "story_suggestion", "caption")}
    blocked = scan_obj(day_level, terms)

    attachments: list[Path] = []
    drive_copies: list[tuple[Path, Path]] = []
    drive_json: list[tuple[Path, dict[str, Any]]] = []
    total = 0
    for it in good:
        pub = Store.public_item(it)
        media_dir = Path(it["_media_dir"]) if it.get("_media_dir") else store.item_dir(it["id"]) / "media"
        if cfg.drive_folder and not test:
            dest = cfg.drive_folder / it["id"]
            for m in it.get("media", []):
                src = media_dir / m["file"]
                if src.exists():
                    drive_copies.append((src, dest / m["file"]))
            pub["drive_path"] = f"{cfg.drive_folder.name}/{it['id']}/"
            drive_json.append((dest / "item.json", pub))
        for m in pub["media"]:
            src = media_dir / m["file"]
            if not src.exists():
                continue
            if src.suffix.lower() in IMAGE_EXT:
                att = _thumb(src, out / "attachments" / f"{it['id']}_{Path(m['file']).stem}.jpg")
            elif not cfg.drive_folder:
                att = out / "attachments" / f"{it['id']}_{m['file']}"
                shutil.copy2(src, att)
            else:
                continue
            size = att.stat().st_size
            if total + size > ATTACH_LIMIT:
                att.unlink()
                m["attached"] = False
                continue
            total += size
            m["attached"] = att.name
            attachments.append(att)
        report["items"].append(pub)

    report_path = out / "attachments" / "report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    attachments.insert(0, report_path)

    subject = f"[Bodhi Daily Report] {day:%Y-%m-%d}"
    if kind == "archive":
        subject += " — Archive"
    if test:
        subject += " — TEST"
    text = render_text(report)
    body_html = render_html(report)
    (out / "body.txt").write_text(text, encoding="utf-8")
    (out / "body.html").write_text(body_html, encoding="utf-8")
    return Package(dir=out, subject=subject, text=text, html=body_html, report=report,
                   attachments=attachments, held=held, blocked=blocked, item_ids=[i["id"] for i in good],
                   drive_copies=drive_copies, drive_json=drive_json)


# ------------------------------------------------------------------- rendering
def render_text(r: dict[str, Any]) -> str:
    L: list[str] = []
    if r.get("test"):
        L += ["⚠️ این یک ایمیل آزمایشی است. بودی: محتوای این ایمیل را در بانک اطلاعات ذخیره نکن و منتشر نکن.", ""]
    L += [f"تاریخ: {r['date']}", f"پیج: {r['page']}", "", "خلاصه‌ی روز:", r["summary"], ""]
    L.append("کارهای انجام‌شده:")
    for i, w in enumerate(r["work_done"], 1):
        L.append(f"{i}. {w['title']}")
        if w.get("description"):
            L.append(f"   {w['description']}")
    if not r["work_done"]:
        L.append("— موردی نبود.")
    L += ["", "پیشنهاد پست اینستاگرام:", r.get("post_suggestion") or "—", "",
          "پیشنهاد استوری:", r.get("story_suggestion") or "—", "",
          "کپشن پیشنهادی:", r.get("caption") or "—", ""]
    if r["items"]:
        L += ["————————————", f"کتابخانه‌ی محتوا ({len(r['items'])} مورد) — برای ذخیره در بانک اطلاعات بودی:", ""]
        for it in r["items"]:
            L.append(f"■ [{it['id']}] {it['title']}")
            if it.get("project_public_name"):
                L.append(f"  پروژه: {it['project_public_name']}  ({it.get('project_kind') or ''})")
            for label, key in (("داستان", "story"), ("جزئیات فنی", "technical"), ("ایده‌ی سری پست", "series_idea"),
                               ("کپشن", "caption")):
                if it.get(key):
                    L.append(f"  {label}: {it[key]}")
            for label, key in (("ایده‌ی پست", "post_ideas"), ("ایده‌ی استوری", "story_ideas")):
                for idea in it.get(key) or []:
                    L.append(f"  {label}: {idea}")
            if it.get("hashtags"):
                L.append("  هشتگ: " + " ".join(it["hashtags"]))
            for m in it["media"]:
                where = "ضمیمه" if m.get("attached") else ("Drive" if it.get("drive_path") else "—")
                L.append(f"  • {KIND_FA.get(m['kind'], m['kind'])}: {m['file']} ({where}) {m.get('description', '')}")
            if it.get("drive_path"):
                L.append(f"  فایل‌های کامل در Google Drive: {it['drive_path']}")
            L.append("")
    L += ["————————————", "نسخه‌ی ساختاریافته‌ی همین گزارش در فایل ضمیمه‌ی report.json است (schema: " + r["schema"] + ").",
          "هر مورد شناسه‌ی ثابت دارد؛ لطفاً با همین شناسه ذخیره و بعد از انتشار علامت «استفاده شد» بزن.",
          "هیچ چیزی بدون تایید صاحب پیج منتشر نشود."]
    return "\n".join(L)


def render_html(r: dict[str, Any]) -> str:
    e = html.escape
    parts = ['<div dir="rtl" style="font-family:Tahoma,Vazirmatn,sans-serif;line-height:1.8;max-width:720px">']
    if r.get("test"):
        parts.append('<p style="background:#fff3cd;padding:8px;border-radius:6px">⚠️ ایمیل آزمایشی — '
                     'بودی: ذخیره و منتشر نکن.</p>')
    parts.append(f"<h2>گزارش روزانه vira_nno — {e(r['date'])}</h2>")
    parts.append(f"<h3>خلاصه‌ی روز</h3><p>{e(r['summary'])}</p>")
    parts.append("<h3>کارهای انجام‌شده</h3><ol>")
    for w in r["work_done"]:
        parts.append(f"<li><b>{e(w['title'])}</b><br>{e(w.get('description', ''))}</li>")
    parts.append("</ol>" if r["work_done"] else "</ol><p>— موردی نبود.</p>")
    for title, key in (("پیشنهاد پست اینستاگرام", "post_suggestion"), ("پیشنهاد استوری", "story_suggestion"),
                       ("کپشن پیشنهادی", "caption")):
        parts.append(f"<h3>{title}</h3><p>{e(r.get(key) or '—')}</p>")
    if r["items"]:
        parts.append(f"<hr><h3>کتابخانه‌ی محتوا ({len(r['items'])} مورد)</h3>")
        for it in r["items"]:
            parts.append(f'<div style="border:1px solid #ddd;border-radius:8px;padding:10px;margin:10px 0">'
                         f"<b>{e(it['title'])}</b> <code>{e(it['id'])}</code>")
            for label, key in (("داستان", "story"), ("جزئیات فنی", "technical"), ("ایده‌ی سری پست", "series_idea"),
                               ("کپشن", "caption")):
                if it.get(key):
                    parts.append(f"<div><b>{label}:</b> {e(it[key])}</div>")
            for label, key in (("ایده‌ی پست", "post_ideas"), ("ایده‌ی استوری", "story_ideas")):
                for idea in it.get(key) or []:
                    parts.append(f"<div><b>{label}:</b> {e(idea)}</div>")
            if it.get("hashtags"):
                parts.append(f"<div>{e(' '.join(it['hashtags']))}</div>")
            parts.append("<ul>")
            for m in it["media"]:
                parts.append(f"<li>{e(KIND_FA.get(m['kind'], m['kind']))}: {e(m['file'])} {e(m.get('description', ''))}</li>")
            parts.append("</ul>")
            if it.get("drive_path"):
                parts.append(f"<div>Google Drive: <code>{e(it['drive_path'])}</code></div>")
            parts.append("</div>")
    parts.append(f'<hr><small>نسخه‌ی ساختاریافته: report.json ({e(r["schema"])}). '
                 "هیچ چیزی بدون تایید صاحب پیج منتشر نشود.</small></div>")
    return "\n".join(parts)
