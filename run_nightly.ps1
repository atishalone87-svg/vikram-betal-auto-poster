# Nightly 2-Part Vikram-Betal Automated Reel Generator
$ErrorActionPreference = "Stop"

$ProjectDir = "c:\Users\Dell\Desktop\Referece style video\Prompt SKill\vikram_betal_shadow_puppet"
$LogDir = Join-Path $ProjectDir "07_Export\_logs"
New-Item -ItemType Directory -Path $LogDir -Force | Out-Null

$Stamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
$LogFile = Join-Path $LogDir "nightly_$Stamp.log"

Set-Location $ProjectDir
"[$(Get-Date -Format o)] Starting nightly Vikram-Betal 2-part generation..." | Out-File -FilePath $LogFile -Encoding utf8

try {
    & python render_daily_reel.py 2>&1 | Tee-Object -FilePath $LogFile -Append
    if ($LASTEXITCODE -ne 0) {
        throw "render_daily_reel.py exited with code $LASTEXITCODE"
    }
    "[$(Get-Date -Format o)] SUCCESS: Nightly 2-part reels generated and approved." | Out-File -FilePath $LogFile -Append -Encoding utf8
} catch {
    "[$(Get-Date -Format o)] ERROR: $_" | Out-File -FilePath $LogFile -Append -Encoding utf8
    exit 1
}
