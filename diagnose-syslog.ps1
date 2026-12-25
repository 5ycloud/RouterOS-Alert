# diagnose-syslog.ps1 - 诊断 syslog 接收链路（只读 + 本地回环注入，不改配置）
# 用法：powershell -ExecutionPolicy Bypass -File ".\diagnose-syslog.ps1"
$ErrorActionPreference = "Continue"
$Dir = $PSScriptRoot
$env:PUB_DIR = $Dir
$Result = Join-Path $Dir "syslog-result.txt"
$log = New-Object System.Collections.ArrayList
function W($s) { [void]$log.Add([string]$s); Write-Host $s }

W "=== Syslog 接收诊断 $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ==="

# 1. 定位真实 Python
$py = $null
foreach ($c in @(
    "$env:LOCALAPPDATA\Programs\Python\Python315\python.exe",
    "C:\Program Files\Python315\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
    "C:\Program Files\Python312\python.exe"
)) { if (Test-Path $c) { $py = $c; break } }
if (-not $py) {
    foreach ($w in @(where.exe python 2>$null)) {
        if ($w -and $w -notlike "*WindowsApps*" -and (Test-Path $w)) { $py = $w; break }
    }
}
W "Python: $py"

# 2. UDP 514 监听
$udp = @(Get-NetUDPEndpoint -LocalPort 514 -ErrorAction SilentlyContinue)
if ($udp.Count -gt 0) {
    foreach ($u in $udp) { W ("UDP514 监听: {0}:{1} PID={2}" -f $u.LocalAddress, $u.LocalPort, $u.OwningProcess) }
} else {
    W "UDP514 监听: 无  <-- 服务未绑定 syslog 端口"
}

# 3. 防火墙 UDP 514 入站放行
$fwNames = @()
foreach ($f in (Get-NetFirewallRule -Direction Inbound -Enabled True -Action Allow -ErrorAction SilentlyContinue)) {
    $pf = $f | Get-NetFirewallPortFilter -ErrorAction SilentlyContinue
    if ($pf -and $pf.Protocol -eq 'UDP' -and ($pf.LocalPort -contains 514 -or $pf.LocalPort -eq 'Any')) {
        $fwNames += $f.DisplayName
    }
}
if ($fwNames.Count -gt 0) { W ("防火墙 UDP514 放行: " + ($fwNames -join ' / ')) }
else { W "防火墙 UDP514 放行: 未找到明确规则  <-- 可能被拦截" }

# 4. 本地回环注入测试（关键：验证服务端接收链路本身）
$before = -1; $after = -1
if ($py) {
    try {
        $before = [int](& $py -c 'import sqlite3; print(sqlite3.connect(__import__("os").path.join(__import__("os").environ.get("PUB_DIR","."),"alerts.db")).execute("select count(*) from logs").fetchone()[0])' 2>$null)
    } catch {}
    $bytes = [System.Text.Encoding]::ASCII.GetBytes('<134>2026-12-15T12:00:00+08:00 SELFTEST system,info: syslog loopback probe')
    $cl = New-Object System.Net.Sockets.UdpClient
    [void]$cl.Send($bytes, $bytes.Length, '127.0.0.1', 514)
    $cl.Close()
    Start-Sleep -Seconds 2
    try {
        $after = [int](& $py -c 'import sqlite3; print(sqlite3.connect(__import__("os").path.join(__import__("os").environ.get("PUB_DIR","."),"alerts.db")).execute("select count(*) from logs").fetchone()[0])' 2>$null)
    } catch {}
    W "本地注入日志增量: $($after - $before)  (应为 1；0 表示服务端没在收)"
}

# 5. 最近 5 条原始日志
if ($py) {
    W "--- 最近5条原始日志 ---"
    $rows = & $py -c 'import sqlite3; [print(r[0],"|",r[1],"|",r[2]) for r in sqlite3.connect(__import__("os").path.join(__import__("os").environ.get("PUB_DIR","."),"alerts.db")).execute("select time,sev,msg from logs order by id desc limit 5")]' 2>$null
    foreach ($r in $rows) { W ("  " + $r) }
}

# 6. 服务器 IP（供核对 RouterOS 的 remote 地址）
W "--- 服务器 IPv4 (核对 RouterOS remote 地址是否填对) ---"
Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
    ForEach-Object { W ("  {0}  ({1})" -f $_.IPAddress, $_.InterfaceAlias) }

W "=== 诊断结束 ==="
$log | Out-File $Result -Encoding UTF8
Write-Host "`n结果已写入: $Result"
Read-Host "按回车退出"
