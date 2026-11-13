"""Preview before sending: report opens in the browser, a small window counts down.

The user can send now, cancel, or just ignore it (it sends when the countdown ends).
Projects waiting for a public/private decision are asked here too.
"""
from __future__ import annotations

import time
import webbrowser
from pathlib import Path
from typing import Any

from .report import Package
from .store import Store


def _write_preview(pkg: Package, store: Store) -> Path:
    imgs = "".join(
        f'<img src="{a.as_uri()}" style="max-width:220px;margin:4px;border-radius:6px">'
        for a in pkg.attachments if a.suffix.lower() == ".jpg"
    )
    held = ""
    if pkg.held or pkg.blocked:
        rows = "".join(f"<li>{i}: {', '.join(str(f) for f in fs)[:300]}</li>" for i, fs in pkg.held)
        rows += "".join(f"<li>{f}</li>" for f in pkg.blocked)
        held = f'<div style="background:#fde2e1;padding:8px;border-radius:6px"><b>نگه داشته شد (ارسال نمی‌شود):</b><ul>{rows}</ul></div>'
    page = f"""<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">
<title>پیش‌نمایش گزارش vira_nno</title></head><body style="font-family:Tahoma,sans-serif;background:#f6f6f6;padding:16px">
<h3>موضوع: {pkg.subject}</h3>{held}<div style="background:#fff;padding:12px;border-radius:8px">{pkg.html}</div>
<h3>ضمیمه‌ها</h3><div>{imgs}</div></body></html>"""
    p = pkg.dir / "preview.html"
    p.write_text(page, encoding="utf-8")
    return p


def pending_projects(store: Store) -> list[dict[str, Any]]:
    return [p for p in store.projects().values() if p.get("status") == "pending"]


def run_preview(pkg: Package, store: Store, minutes: float, open_browser: bool = True) -> str:
    """Returns 'send' or 'cancel'."""
    page = _write_preview(pkg, store)
    if open_browser:
        try:
            webbrowser.open(page.as_uri())
        except Exception:
            pass
    try:
        return _tk_dialog(pkg, store, minutes)
    except Exception as e:  # no display / tkinter missing → cancel-file fallback
        print(f"(preview window unavailable: {e}); waiting {minutes} min. Create {pkg.dir / 'CANCEL'} to cancel.")
        end = time.time() + minutes * 60
        while time.time() < end:
            if (pkg.dir / "CANCEL").exists():
                return "cancel"
            time.sleep(5)
        return "send"


def _tk_dialog(pkg: Package, store: Store, minutes: float) -> str:
    import tkinter as tk
    from tkinter import ttk

    result = {"v": "send"}
    root = tk.Tk()
    root.title("Vira Bridge — گزارش vira_nno")
    root.attributes("-topmost", True)
    root.geometry("520x520")
    frm = ttk.Frame(root, padding=12)
    frm.pack(fill="both", expand=True)

    ttk.Label(frm, text=pkg.subject, font=("Tahoma", 11, "bold")).pack(anchor="e")
    ttk.Label(frm, text=f"{len(pkg.item_ids)} مورد محتوا آماده‌ی ارسال است. پیش‌نمایش کامل در مرورگر باز شد.",
              font=("Tahoma", 10)).pack(anchor="e", pady=4)
    if pkg.held or pkg.blocked:
        ttk.Label(frm, text=f"⚠️ {len(pkg.held) + len(pkg.blocked)} مورد به خاطر حریم خصوصی نگه داشته شد.",
                  foreground="#b00020", font=("Tahoma", 10)).pack(anchor="e")

    choices: dict[str, tk.StringVar] = {}
    pend = pending_projects(store)
    if pend:
        ttk.Label(frm, text="پروژه‌های جدید — عمومی است یا خصوصی؟", font=("Tahoma", 10, "bold")).pack(anchor="e", pady=(10, 2))
        box = ttk.Frame(frm)
        box.pack(fill="both", expand=True)
        for p in pend[:12]:
            row = ttk.Frame(box)
            row.pack(fill="x", pady=1)
            var = tk.StringVar(value="pending")
            choices[p["path"]] = var
            for val, lab in (("pending", "بعداً"), ("private", "خصوصی"), ("public", "عمومی")):
                ttk.Radiobutton(row, text=lab, value=val, variable=var).pack(side="left")
            ttk.Label(row, text=f"{p['name']} ({p.get('kind') or '?'})").pack(side="right")

    timer = ttk.Label(frm, font=("Tahoma", 12))
    timer.pack(pady=10)
    end = time.time() + minutes * 60

    def apply_choices():
        for path, var in choices.items():
            if var.get() != "pending":
                store.upsert_project(path, status=var.get())

    def close(v):
        result["v"] = v
        apply_choices()
        root.destroy()

    btns = ttk.Frame(frm)
    btns.pack(fill="x")
    ttk.Button(btns, text="ارسال همین حالا", command=lambda: close("send")).pack(side="right", padx=4)
    ttk.Button(btns, text="لغو امشب", command=lambda: close("cancel")).pack(side="right", padx=4)

    def tick():
        left = int(end - time.time())
        if left <= 0:
            close("send")
            return
        timer.config(text=f"ارسال خودکار تا {left // 60:02d}:{left % 60:02d} دیگر")
        root.after(1000, tick)

    tick()
    root.protocol("WM_DELETE_WINDOW", lambda: close("send"))  # closing = no objection
    root.mainloop()
    return result["v"]
