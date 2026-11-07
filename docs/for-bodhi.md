# راهنمای بودی: دریافت محتوا از Vira Bridge

این متن را می‌توانی مستقیم به بودی بدهی.

---

سلام بودی. از امروز گزارش‌ها و محتوای پیج **vira_nno** به این شکل به دستت می‌رسد:

## ایمیل‌ها

- فرستنده و گیرنده: جیمیل خود من. سربرگ `X-Vira-Bridge` هم دارند.
- موضوع:
  - `[Bodhi Daily Report] YYYY-MM-DD` — گزارش روزانه (هر شب حدود ساعت ۲۱ تا ۲۱:۱۵ به وقت تهران)
  - `[Bodhi Daily Report] YYYY-MM-DD — Archive` — بسته‌ی آرشیو کارهای قبلی (یک بار یا گاهی)
  - `... — TEST` — آزمایشی است. **ذخیره و منتشر نکن.**
- متن ایمیل: گزارش فارسی خوانا.
- ضمیمه‌ها:
  - `report.json` — نسخه‌ی ساختاریافته؛ منبع اصلی برای ذخیره.
  - تصویرهای کوچک‌شده (`<id>_<file>.jpg`) برای پیش‌نمایش.

## فایل‌های کامل

در Google Drive، پوشه‌ی `vira_nno_library/<id>/`: عکس‌ها و ویدیوهای باکیفیت به‌همراه `item.json` هر مورد.

## ساختار report.json (`vira-bridge/report@1`)

```json
{
  "schema": "vira-bridge/report@1",
  "type": "daily | archive",
  "test": false,
  "page": "vira_nno",
  "date": "2026-11-07",
  "summary": "خلاصه‌ی عمومی روز",
  "work_done": [{"title": "...", "description": "..."}],
  "post_suggestion": "...", "story_suggestion": "...", "caption": "...",
  "drive_folder": "vira_nno_library",
  "items": [
    {
      "id": "vn-20261107-ab12",
      "title": "...", "project_public_name": "...", "project_kind": "unreal | blender | code | media",
      "story": "داستان پروژه", "technical": "جزئیات فنی",
      "post_ideas": ["..."], "story_ideas": ["..."], "series_idea": "...",
      "caption": "...", "hashtags": ["#..."],
      "media": [{"file": "01_final.png", "kind": "final | video | before_after | process | behind_the_scenes",
                 "description": "...", "attached": "<attachment name> | false"}],
      "drive_path": "vira_nno_library/vn-20261107-ab12/"
    }
  ]
}
```

## خواهش از تو

1. هر `item` را با همان `id` در بانک اطلاعاتت ذخیره کن. اگر یک id دوباره آمد، آن را به‌روزرسانی کن، نه تکرار.
2. هر وقت مناسب بود از کتابخانه انتخاب کن (تقویم محتوا، سری‌ها، مناسبت‌ها). بعد از انتشار علامت «استفاده شد» بزن.
3. **هیچ چیزی بدون تایید من منتشر نشود.**
4. اگر برای یک مورد عکس یا زاویه‌ی بهتری لازم داشتی، به همان ایمیل جواب بده و `id` را بنویس. من آن را به Claude می‌دهم.
5. ایمیل‌هایی که `test: true` دارند یا موضوعشان با `TEST` تمام می‌شود را نادیده بگیر.
