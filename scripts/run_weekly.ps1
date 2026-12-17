<#
.SYNOPSIS
  Local weekly refresh: runs the pipeline on the latest export drop (with Excel COM
  when Microsoft Excel is installed), runs the tests, rebuilds the dashboard and
  refreshes the README screenshots. Output: outputs\distribution\<date>\
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\run_weekly.ps1
  powershell -ExecutionPolicy Bypass -File scripts\run_weekly.ps1 -Snapshot 2026-11-30
#>
param(
    [string]$Snapshot = "latest",
    [switch]$SkipTests
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:PYTHONUTF8 = "1"
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    python -m venv .venv
    & $py -m pip install -r requirements-dev.txt
}
$logDir = Join-Path $root "outputs\logs"
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir ("run_{0}.log" -f (Get-Date -Format "yyyyMMdd_HHmmss"))

# Generate the synthetic export drops if none exist (in production: Salesforce exports land here)
$snaps = @(& $py -m pipeline list) -match "^\d{4}-\d{2}-\d{2}$"
if ($snaps.Count -eq 0) { & $py -m pipeline generate }

& $py -m pipeline run --snapshot $Snapshot --excel auto 2>&1 | Tee-Object -FilePath $log
$runExit = $LASTEXITCODE
if (-not $SkipTests) {
    & $py -m pytest -q 2>&1 | Tee-Object -FilePath $log -Append
    if ($LASTEXITCODE -ne 0) { Write-Error "Tests failed - see $log"; exit 1 }
}
& $py scripts\screenshot_dashboard.py 2>&1 | Tee-Object -FilePath $log -Append
if ($runExit -ne 0) { Write-Error "Pipeline reported a reconciliation FAIL - see $log and docs\runbook.md"; exit $runExit }
Write-Host "Weekly refresh complete. Distribution package: outputs\distribution\  Log: $log"
