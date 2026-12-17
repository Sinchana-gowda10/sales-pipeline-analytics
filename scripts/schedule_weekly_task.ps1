<#
.SYNOPSIS
  Registers a Windows Task Scheduler entry that runs scripts\run_weekly.ps1 every
  Monday at 09:00 for the current user. NOT executed as part of the project build -
  run it yourself if you want the local schedule.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\schedule_weekly_task.ps1
  powershell -ExecutionPolicy Bypass -File scripts\schedule_weekly_task.ps1 -Unregister
#>
param(
    [string]$TaskName = "SalesPipelineWeeklyRefresh",
    [string]$At = "09:00",
    [switch]$Unregister
)
$ErrorActionPreference = "Stop"
if ($Unregister) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed scheduled task $TaskName"
    exit 0
}
$root = Split-Path -Parent $PSScriptRoot
$script = Join-Path $root "scripts\run_weekly.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`"" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
    -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Description "Weekly sales pipeline refresh and distribution package (Monday $At)" | Out-Null
Write-Host "Registered '$TaskName': every Monday at $At -> $script"
