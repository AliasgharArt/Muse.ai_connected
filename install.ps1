# Vira Bridge installer for Windows.
# Run from the repo folder in PowerShell:
#   powershell -ExecutionPolicy Bypass -File .\install.ps1
param(
    [string]$GmailAddress = "",
    [string]$Time = "21:00",
    [switch]$SkipPlaywright,
    [switch]$SkipTask
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
function Step($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
function Warn($m) { Write-Host "    ! $m" -ForegroundColor Yellow }

Step "Checking tools"
if (Get-Command py -ErrorAction SilentlyContinue) { $PyExe = "py"; $PyArgs = @("-3") }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $PyExe = "python"; $PyArgs = @() }
else { throw "Python 3.10+ not found. Install it from python.org (tick 'Add to PATH') and run again." }
& $PyExe @PyArgs --version
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) { Warn "claude (Claude Code CLI) not on PATH - nightly scouting will be skipped until it is." }
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Warn "ffmpeg not found (needed for videos). Trying: winget install Gyan.FFmpeg"
    try { winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements } catch { Warn "install ffmpeg manually later" }
}

Step "Creating Python environment (.venv)"
if (-not (Test-Path ".venv")) { & $PyExe @PyArgs -m venv .venv }
$VPy = Join-Path $Root ".venv\Scripts\python.exe"
& $VPy -m pip install --upgrade pip -q
& $VPy -m pip install -r requirements.txt -q
if (-not $SkipPlaywright) { & $VPy -m playwright install chromium }

Step "Config"
if (-not (Test-Path "config.yaml")) {
    $cfg = Get-Content "config.example.yaml" -Raw -Encoding UTF8
    if ($GmailAddress) { $cfg = $cfg.Replace("YOUR_GMAIL@gmail.com", $GmailAddress) }
    $cfg = $cfg.Replace('time: "21:00"', "time: `"$Time`"")
    # auto-detect Blender / Unreal
    $blender = Get-ChildItem "C:\Program Files\Blender Foundation\*\blender.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
    if ($blender) { $cfg = $cfg -replace 'blender: ".*"', ("blender: `"" + $blender.FullName.Replace('\', '/') + "`"") }
    $ue = Get-ChildItem "C:\Program Files\Epic Games\UE_*\Engine\Binaries\Win64\UnrealEditor.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
    if ($ue) { $cfg = $cfg -replace 'unreal_editor: ".*"', ("unreal_editor: `"" + $ue.FullName.Replace('\', '/') + "`"") }
    $drive = Get-PSDrive -PSProvider FileSystem | Where-Object { Test-Path (Join-Path $_.Root "My Drive") } | Select-Object -First 1
    if ($drive) { $cfg = $cfg -replace 'drive_folder: ".*"', ("drive_folder: `"" + $drive.Root.Replace('\', '/') + "My Drive/vira_nno_library`"") }
    else { Warn "Google Drive for Desktop not found. Install it and set drive_folder in config.yaml - Claude Duet reads that folder." }
    [System.IO.File]::WriteAllText((Join-Path $Root "config.yaml"), $cfg, (New-Object System.Text.UTF8Encoding $false))
}
Write-Host "    Opening config.yaml - set project_roots to your project folders, then save and close."
Start-Process notepad.exe "config.yaml" -Wait

$cfgText = Get-Content "config.yaml" -Raw -Encoding UTF8
if ($cfgText -match "(?m)^delivery:.*email") {
    Step "Gmail App Password (stored in Windows Credential Manager, not in any file)"
    Write-Host "    Create one at https://myaccount.google.com/apppasswords (2-Step Verification must be on)."
    & $VPy -m vira secret set
} else {
    Step "Delivery: Google Drive folder for Claude Duet (no email password needed)"
}

Step "Adding 'vira' command to your PATH"
$bin = Join-Path $Root "bin"
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($userPath -notlike "*$bin*") { [Environment]::SetEnvironmentVariable("Path", "$userPath;$bin", "User") }
$env:Path = "$env:Path;$bin"

Step "Installing the vira-scout skill for all Claude Code sessions"
$skillDst = Join-Path $env:USERPROFILE ".claude\skills\vira-scout"
New-Item -ItemType Directory -Force -Path $skillDst | Out-Null
Copy-Item (Join-Path $Root "skills\vira-scout\SKILL.md") $skillDst -Force

if (-not $SkipTask) {
    Step "Scheduling the nightly run at $Time (runs when you are logged in, so the preview can show)"
    $action = New-ScheduledTaskAction -Execute $VPy -Argument "-m vira nightly" -WorkingDirectory $Root
    $trigger = New-ScheduledTaskTrigger -Daily -At $Time
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Hours 4)
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive
    Register-ScheduledTask -TaskName "ViraBridge Nightly" -Action $action -Trigger $trigger -Settings $settings `
        -Principal $principal -Description "Vira Bridge: daily report to Bodhi (vira_nno)" -Force | Out-Null
    $tz = (Get-TimeZone).Id
    if ($tz -ne "Iran Standard Time") { Warn "Windows time zone is '$tz', not Tehran. The task runs at $Time local time." }
}

Step "Test: building a TEST report (not sent)"
& $VPy -m vira build --test | Select-Object -First 3
Write-Host "`nDone. Next: open Claude Code anywhere and say:  vira archive" -ForegroundColor Green
Write-Host "Send a test delivery now with:  vira send --test   (goes to vira_nno_library/_TEST)" -ForegroundColor Green
