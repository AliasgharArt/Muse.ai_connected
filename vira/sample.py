"""Sample content used only for TEST emails, so the format can be checked before real items exist."""
from __future__ import annotations

from pathlib import Path
from typing import Any


def _image(path: Path, top: tuple[int, int, int], bottom: tuple[int, int, int], label: str) -> None:
    from PIL import Image, ImageDraw

    w, h = 1080, 1350
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    d.rectangle([40, h - 140, w - 40, h - 40], outline=(255, 255, 255), width=3)
    d.text((70, h - 105), label, fill=(255, 255, 255))
    im.save(path, "PNG")


def sample_items(media_dir: Path) -> list[dict[str, Any]]:
    media_dir.mkdir(parents=True, exist_ok=True)
    _image(media_dir / "01_final.png", (255, 170, 90), (30, 60, 50), "SAMPLE - sunset forest (Unreal)")
    _image(media_dir / "02_process.png", (200, 200, 200), (120, 120, 120), "SAMPLE - clay render (Blender)")
    _image(media_dir / "03_final.png", (40, 40, 60), (90, 20, 120), "SAMPLE - final render (Blender)")
    return [
        {
            "_sample": True, "_media_dir": str(media_dir),
            "id": "vn-sample-0001", "created": "", "title": "(نمونه) جنگل مه‌آلود در غروب",
            "project_public_name": "Forest Scene (نمونه)", "project_kind": "unreal",
            "story": "هدف ساختن حس آرامش یک غروب مه‌آلود بود. چالش اصلی نور نرم از لابه‌لای درخت‌ها بود که با مه حجمی و نور غروب حل شد.",
            "technical": "Unreal Engine 5، نورپردازی Lumen، مه حجمی (Volumetric Fog)، فولیج با Nanite.",
            "post_ideas": ["کاروسل ۳ اسلاید: نمای اصلی، نمای نزدیک، قبل از نورپردازی"],
            "story_ideas": ["استوری قبل/بعد نورپردازی با نظرسنجی «کدوم بهتره؟»"],
            "series_idea": "سری «یک صحنه، سه نور»: غروب، شب، صبح مه‌آلود.",
            "caption": "غروبی که بین درخت‌ها گم شد 🌲✨",
            "hashtags": ["#unrealengine", "#ue5", "#environmentart", "#3dart"],
            "media": [{"file": "01_final.png", "kind": "final", "description": "نمای اصلی (تصویر نمونه)"}],
        },
        {
            "_sample": True, "_media_dir": str(media_dir),
            "id": "vn-sample-0002", "created": "", "title": "(نمونه) از مدل خام تا رندر نهایی",
            "project_public_name": "Product Model (نمونه)", "project_kind": "blender",
            "story": "یک مدل محصول از مرحله‌ی مدل‌سازی تا رندر نهایی. نشان می‌دهد متریال و نور چقدر نتیجه را عوض می‌کنند.",
            "technical": "Blender، رندر Cycles، نورپردازی سه‌نقطه‌ای استودیویی.",
            "post_ideas": ["ریلز ۱۰ ثانیه‌ای چرخش ۳۶۰ درجه", "کاروسل قبل/بعد: رندر خاکستری ← رندر نهایی"],
            "story_ideas": ["استوری پشت صحنه: اسکرین‌شات محیط Blender"],
            "series_idea": "",
            "caption": "از خاکستری تا زنده 🎨",
            "hashtags": ["#blender3d", "#b3d", "#productrender"],
            "media": [
                {"file": "02_process.png", "kind": "process", "description": "رندر خاکستری (قبل)"},
                {"file": "03_final.png", "kind": "final", "description": "رندر نهایی (بعد)"},
            ],
        },
    ]
