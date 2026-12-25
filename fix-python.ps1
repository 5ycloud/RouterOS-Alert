# fix-python.ps1 - 定位真实 Python 并修复计划任务（结果写入 fix-result.txt）
$ErrorActionPreference = "Continue"
$Dir = $PSScriptRoot
$Result = Join-Path $Dir "fix-result.txt"
$log = New-Object System.Collections.ArrayList
function W($s) { [void]$log.Add([string]$s); Write-Host $s }

W "=== 修复开始 $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ==="

# 1. 定位真实 python（排除 Microsoft Store 的 WindowsApps stub）
$cands = @(
    "$env:LOCALAPPDATA\Programs\Python\Python315\python.exe",
    "C:\Program Files\Python315\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
    "C:\Program Files\Python312\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
    "C:\Program Files\Python311\python.exe",
    "$env:LOCALAPPDATA\Python\pythoncore-3.15-64\python.exe"
)
$real = @()
foreach ($c in $cands) { if (Test-Path $c) { $real += $c } }
foreach ($w in @(where.exe python 2>$null)) {
    if ($w -and $w -notlike "*WindowsApps*" -and (Test-Path $w)) { $real += $w }
}
$real = @($real | Select-Object -Unique)
W "真实 python 候选数: $($real.Count)"
foreach ($r in $real) { W "  $r" }

if ($real.Count -eq 0) {
    W "结果: 未找到真实 Python。请确认官方 3.15.3 已完成安装（运行安装包，不要只下载），装完重跑本脚本。"
    $log | Out-File $Result -Encoding UTF8
    Write-Host "`n结果已写入: $Result"
    Read-Host "按回车退出"
    exit
}

$py = $real[0]
$ver = & $py --version 2>&1
W "选用解释器: $py"
W "版本: $ver"

# 2. 前台验证能否启动（3 秒）
$outLog = Join-Path $Dir "_start_out.log"
$errLog = Join-Path $Dir "_start_err.log"
Remove-Item $outLog, $errLog -ErrorAction SilentlyContinue
$p = Start-Process -FilePath $py -ArgumentList @("server.py") -WorkingDirectory $Dir -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru
Start-Sleep -Seconds 3
$alive = -not $p.HasExited
W "启动测试 进程存活: $alive"
if (Test-Path $outLog) {
    $t = (Get-Content $outLog -Raw -ErrorAction SilentlyContinue) -replace "`r?`n", " | "
    W "OUT: $t"
}
if (Test-Path $errLog) {
    $t = (Get-Content $errLog -Raw -ErrorAction SilentlyContinue) -replace "`r?`n", " | "
    W "ERR: $t"
}
if ($alive) { Stop-Process -Id $p.Id -ErrorAction SilentlyContinue }

# 3. 重建计划任务，改用真实 python
Unregister-ScheduledTask -TaskName "RouterOS Alert Service" -Confirm:$false -ErrorAction SilentlyContinue
$a = New-ScheduledTaskAction -Execute $py -Argument "server.py" -WorkingDirectory $Dir
$t = New-ScheduledTaskTrigger -AtStartup
$s = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "RouterOS Alert Service" -Action $a -Trigger $t -Settings $s -User "SYSTEM" -RunLevel Highest | Out-Null
W "计划任务已重建"
Start-ScheduledTask -TaskName "RouterOS Alert Service"
Start-Sleep -Seconds 4

# 4. 验证 HTTP（401 = 服务正常）
try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:18080/" -UseBasicParsing -TimeoutSec 6 -ErrorAction Stop
    W "HTTP: $($r.StatusCode)"
} catch {
    if ($_.Exception.Response) {
        W ("HTTP: " + [int]$_.Exception.Response.StatusCode + "  (401=服务正常)")
    } else {
        W ("HTTP 失败: " + $_.Exception.Message)
    }
}

$ti = Get-ScheduledTaskInfo -TaskName "RouterOS Alert Service" -ErrorAction SilentlyContinue
if ($ti) { W "任务上次结果码: $($ti.LastTaskResult)" }
W "=== 修复结束 ==="
$log | Out-File $Result -Encoding UTF8
Write-Host "`n结果已写入: $Result"
Read-Host "按回车退出"
