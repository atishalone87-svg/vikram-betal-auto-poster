# Nightly Vikram-Betal Automated Reel Generator (Pre-Flight Gated)
$ErrorActionPreference = "Continue"

$ProjectDir = "c:\Users\Dell\Desktop\Referece style video\Prompt SKill\vikram_betal_shadow_puppet"
$LogDir = Join-Path $ProjectDir "07_Export\_logs"
New-Item -ItemType Directory -Path $LogDir -Force | Out-Null

$Stamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
$LogFile = Join-Path $LogDir "nightly_$Stamp.log"

Set-Location $ProjectDir
"[$(Get-Date -Format o)] Starting nightly Vikram-Betal generation with Pre-Flight Gate..." | Out-File -FilePath $LogFile -Encoding utf8

& python preflight_check.py --mode generate 2>&1 | Tee-Object -FilePath $LogFile -Append
if ($LASTEXITCODE -eq 2) {
    "[$(Get-Date -Format o)] PRE-FLIGHT RED: Stopping automation before generation." | Out-File -FilePath $LogFile -Append -Encoding utf8
    exit 2
}

& python render_daily_reel.py --visual-style golden --allow-edge-fallback 2>&1 | Tee-Object -FilePath $LogFile -Append
if ($LASTEXITCODE -ne 0) {
    "[$(Get-Date -Format o)] ERROR: render_daily_reel.py exited with code $LASTEXITCODE" | Out-File -FilePath $LogFile -Append -Encoding utf8
    exit 1
}

"[$(Get-Date -Format o)] SUCCESS: Nightly reel generated and approved." | Out-File -FilePath $LogFile -Append -Encoding utf8
