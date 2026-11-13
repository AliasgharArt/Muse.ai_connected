# راهنمای نصب روی ویندوز

حدود ۱۵ دقیقه. فقط یک بار.

## قبل از شروع

1. **Python** — از python.org نصب کن و تیک «Add Python to PATH» را بزن.
2. **Git** و **Claude Code** — که احتمالاً داری.
3. **Google Drive for Desktop** — از google.com/drive/download نصب کن و با همان حساب گوگلی وارد شو
   که به Claude وصل کرده‌ای. بعد از نصب یک درایو (مثلاً `G:`) با پوشه‌ی `My Drive` ساخته می‌شود.

دیگر رمز اپ جیمیل لازم نیست؛ تحویل از طریق Drive است.

## نصب

در PowerShell:

```powershell
cd D:\
git clone https://github.com/AliasgharArt/Muse.ai_connected.git
cd Muse.ai_connected
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

نصب‌کننده:
- محیط Python و کتابخانه‌ها (و ffmpeg برای ویدیو) را نصب می‌کند.
- `config.yaml` را می‌سازد و مسیر Blender، Unreal و Google Drive را خودکار پیدا می‌کند.
- Notepad را باز می‌کند: زیر `project_roots` **مسیر پوشه‌های پروژه‌هایت** را بنویس، ذخیره کن و ببند.
- دستور `vira` و مهارت `vira-scout` را برای همه‌ی جلسه‌های Claude Code نصب می‌کند.
- Scheduled Task ساعت ۲۱ را می‌سازد (ساعت ویندوز باید روی Tehran باشد).

بعد از نصب PowerShell را ببند و دوباره باز کن.

## راه‌اندازی Claude Duet

1. در Duet یک کانال جدید بساز به اسم **vira_nno** (دکمه‌ی New channel).
2. متن [duet-channel.md](duet-channel.md) را به‌عنوان دستورالعمل کانال بگذار (یا اولین پیام کانال کن).
3. مطمئن شو Google Drive و Metricool در حساب Claude وصل هستند.
4. اگر Duet اجازه‌ی کارهای زمان‌دار می‌دهد، از او بخواه هر شب ساعت ۲۱:۳۰ پوشه‌ی `vira_nno_library/reports` را چک کند.

## تست

```powershell
vira send --test
```

پیش‌نمایش باز می‌شود؛ «ارسال همین حالا» را بزن. یک گزارش آزمایشی با دو نمونه در
`vira_nno_library/_TEST/reports` قرار می‌گیرد. بعد از چند ثانیه (سینک Drive) به Duet بگو:
«گزارش آزمایشی در vira_nno_library/_TEST/reports را بخوان و بگو چه پستی پیشنهاد می‌دهی.»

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
