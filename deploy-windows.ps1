# RouterOS Alert Service - Windows Server 2025 deployment
# Run in an ELEVATED PowerShell (Run as Administrator)
# Usage: powershell -ExecutionPolicy Bypass -File .\deploy-windows.ps1

$ErrorActionPreference = "Stop"
$Dir = $PSScriptRoot
$Py  = (Get-Command python -ErrorAction SilentlyContinue).Source

if (-not $Py) {
    Write-Host "ERROR: Python not found. Install Python 3.8+ from python.org first." -ForegroundColor Red
    exit 1
}
Write-Host "Python: $Py"
Write-Host "Working dir: $Dir"

# Firewall rules (idempotent: remove then add)
$Rules = @(
    @{ Name = "RouterOS Syslog UDP 514";   Proto = "UDP"; Port = 514 },
    @{ Name = "RouterOS Alert Web TCP 18080"; Proto = "TCP"; Port = 18080 }
)
foreach ($r in $Rules) {
    Remove-NetFirewallRule -DisplayName $r.Name -ErrorAction SilentlyContinue
    New-NetFirewallRule -DisplayName $r.Name -Direction Inbound `
        -Protocol $r.Proto -LocalPort $r.Port -Action Allow | Out-Null
    Write-Host "Firewall rule ready: $($r.Name)"
}

# Run at startup as SYSTEM, auto-restart on failure, no execution time limit
$TaskName = "RouterOS Alert Service"
$Action = New-ScheduledTaskAction -Execute $Py -Argument "server.py" -WorkingDirectory $Dir
$Trigger = New-ScheduledTaskTrigger -AtStartup
$Settings = New-ScheduledTaskSettingsSet `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit (New-TimeSpan -Seconds 0)
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger `
    -Settings $Settings -User "SYSTEM" -RunLevel Highest | Out-Null
Write-Host "Scheduled task ready: $TaskName"

Start-ScheduledTask -TaskName $TaskName
Write-Host "Service started. Open http://localhost:18080"
Write-Host "Pages: / dashboard (public) | /monitor (admin/root) | /admin (root only)" -ForegroundColor Cyan
Write-Host "REMINDER: Change admin/root passwords in config.json before exposing the page." -ForegroundColor Yellow
