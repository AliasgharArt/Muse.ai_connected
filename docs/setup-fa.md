# راهنمای نصب روی ویندوز

حدود ۱۵ دقیقه طول می‌کشد. فقط یک بار.

## قبل از شروع

1. **Python** — از python.org نصب کن و تیک «Add Python to PATH» را بزن.
2. **Git** و **Claude Code** — که احتمالاً داری.
3. **Google Drive for Desktop** — از google.com/drive/download نصب کن و با همان جیمیل وارد شو.
   بعد از نصب یک درایو (مثلاً `G:`) با پوشه‌ی `My Drive` ساخته می‌شود.
4. **رمز اپ جیمیل (App Password)**:
   - به myaccount.google.com/security برو و مطمئن شو **2-Step Verification** روشن است.
   - به myaccount.google.com/apppasswords برو، یک اسم بنویس (مثلاً `Vira Bridge`) و **Create** بزن.
   - رمز ۱۶ حرفی را جایی نگه دار؛ در مرحله‌ی نصب از تو پرسیده می‌شود. این رمز فقط در Windows Credential Manager ذخیره می‌شود، نه در فایل.

## نصب

در PowerShell:

```powershell
cd D:\
git clone https://github.com/Aliasghar708Art/Muse.ai_connected.git
cd Muse.ai_connected
powershell -ExecutionPolicy Bypass -File .\install.ps1 -GmailAddress YOUR_GMAIL@gmail.com
```

نصب‌کننده این کارها را می‌کند:
- محیط Python و کتابخانه‌ها (و ffmpeg برای ویدیو) را نصب می‌کند.
- `config.yaml` را می‌سازد و مسیر Blender، Unreal و Google Drive را خودکار پیدا می‌کند.
- Notepad را باز می‌کند: زیر `project_roots` **مسیر پوشه‌های پروژه‌هایت** را بنویس، ذخیره کن و ببند.
- رمز اپ جیمیل را می‌پرسد.
- دستور `vira` را به سیستم اضافه می‌کند.
- مهارت `vira-scout` را برای همه‌ی جلسه‌های Claude Code نصب می‌کند.
- Scheduled Task ساعت ۲۱ را می‌سازد (ساعت ویندوز باید روی Tehran باشد).

بعد از نصب PowerShell را ببند و دوباره باز کن.

## تست

```powershell
vira send --test
```

پیش‌نمایش باز می‌شود؛ «ارسال همین حالا» را بزن. یک ایمیل آزمایشی با موضوع
`[Bodhi Daily Report] ... — TEST` به جیمیلت می‌رسد.

## Unreal

برای عکس و ویدیوی خودکار از Unreal، در پروژه افزونه‌ی **Python Editor Script Plugin** باید روشن باشد
(Edit ← Plugins ← Python). بهترین نتیجه وقتی است که در لِوِل‌هایت چند **Camera Actor** با زاویه‌های
دلخواهت بگذاری؛ Claude از همان دوربین‌ها عکس می‌گیرد.

## جلسه‌ی آرشیو

Claude Code را در هر پوشه‌ای باز کن و بنویس:

```
vira archive
```

## دستورهای مفید

```powershell
vira project list --status pending    # پروژه‌هایی که منتظر تصمیم تو هستند
vira project set "D:\Projects\X" --status private
vira item list
vira send --type archive              # ارسال دستی
vira nightly --dry-run                # تست اجرای شبانه بدون ارسال
```

لاگ‌ها در `%USERPROFILE%\ViraBridge\logs` هستند.
اگر خواستی امشب ارسال نشود، در پنجره‌ی پیش‌نمایش «لغو امشب» را بزن.
