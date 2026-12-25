# restart-service.ps1 - 一键重启 RouterOS Alert 服务（Windows Server 2025）
# 用法：右键"使用 PowerShell 运行"，或 powershell -ExecutionPolicy Bypass -File .\restart-service.ps1
# 需要管理员权限；结果同时写入 restart-result.txt

$ErrorActionPreference = "Continue"
$Dir = $PSScriptRoot
$TaskName = "RouterOS Alert Service"
$WebPort = 18080
$SyslogPort = 514
$ResultFile = Join-Path $Dir "restart-result.txt"
$log = New-Object System.Collections.ArrayList
function W($s) { [void]$log.Add([string]$s); Write-Host $s }

# 0. 管理员权限检查（停止 SYSTEM 服务需要提权）
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    W "错误：请以管理员身份运行本脚本（右键 -> 使用 PowerShell 运行 / 以管理员身份运行）。"
    $log | Out-File $ResultFile -Encoding UTF8
    Read-Host "按回车退出"
    exit 1
}

W "=== 一键重启 $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ==="
W "工作目录: $Dir"

# 1. 确认计划任务存在
$t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if (-not $t) {
    W "错误：未找到计划任务 $TaskName。请先运行 deploy-windows.ps1 或 fix-python.ps1 完成部署。"
    $log | Out-File $ResultFile -Encoding UTF8
    Read-Host "按回车退出"
    exit 1
}
W "任务动作: $($t.Actions[0].Execute) $($t.Actions[0].Arguments) 目录: $($t.Actions[0].WorkingDirectory)"

# 2. 停止计划任务
try {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction Stop
    W "已发送停止指令: $TaskName"
} catch {
    W "停止任务提示: $($_.Exception.Message)"
}
$st = "unknown"
for ($i = 0; $i -lt 10; $i++) {
    $cur = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($cur) { $st = $cur.State }
    if ($st -eq "Ready") { break }
    Start-Sleep -Milliseconds 500
}
W "停止后任务状态: $st"

# 3. 清理残留的 server.py 进程（避免旧服务占端口、日志重复）
$pattern = '(?:^|[\s"/])server\.py(?:\s|"|$)'
$procs = Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match $pattern }
if ($procs) {
    foreach ($p in $procs) {
        W "停止残留进程 PID=$($p.ProcessId) CMD=$($p.CommandLine)"
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
} else {
    W "无残留 server.py 进程"
}
Start-Sleep -Seconds 1

# 4. 启动前的端口占用检查
$tcpBusy = Get-NetTCPConnection -LocalPort $WebPort -State Listen -ErrorAction SilentlyContinue
$udpBusy = Get-NetUDPEndpoint -LocalPort $SyslogPort -ErrorAction SilentlyContinue
if ($tcpBusy) {
    W "警告：TCP $WebPort 仍被 PID $($tcpBusy.OwningProcess -join ',') 占用，可能导致启动失败。"
}
if ($udpBusy) {
    W "警告：UDP $SyslogPort 仍被 PID $($udpBusy.OwningProcess -join ',') 占用。"
}

# 5. 启动计划任务，等待 Web 端口开始监听
try {
    Start-ScheduledTask -TaskName $TaskName -ErrorAction Stop
    W "已发送启动指令"
} catch {
    W "启动失败: $($_.Exception.Message)"
}
$started = $false
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Milliseconds 500
    if (Get-NetTCPConnection -LocalPort $WebPort -State Listen -ErrorAction SilentlyContinue) {
        $started = $true
        break
    }
}
W "Web 端口已监听: $started"

# 6. 验证
$t2 = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
$ti = $t2 | Get-ScheduledTaskInfo -ErrorAction SilentlyContinue
if ($t2) { W "任务状态: $($t2.State)  上次结果码: $($ti.LastTaskResult)" }

$listen = Get-NetTCPConnection -LocalPort $WebPort -State Listen -ErrorAction SilentlyContinue
if ($listen) {
    W "TCP $WebPort 监听正常 (PID $($listen.OwningProcess -join ','))"
} else {
    W "错误：TCP $WebPort 未监听"
}

$udp = Get-NetUDPEndpoint -LocalPort $SyslogPort -ErrorAction SilentlyContinue
if ($udp) {
    W "UDP $SyslogPort 监听正常 (PID $($udp.OwningProcess -join ','))"
} else {
    W "错误：UDP $SyslogPort 未监听，RouterOS 日志将无法接收"
}

$procs2 = Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match $pattern }
foreach ($p in $procs2) { W "运行进程 PID=$($p.ProcessId)" }
if (-not $procs2) { W "错误：未发现 server.py 进程" }

try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:$WebPort/" -UseBasicParsing -TimeoutSec 6 -ErrorAction Stop
    W "HTTP: $($r.StatusCode)"
} catch {
    if ($_.Exception.Response) {
        $code = [int]$_.Exception.Response.StatusCode
        if ($code -eq 401) {
            W "HTTP: 401（服务正常，只是需要登录）"
        } else {
            W "HTTP: $code（异常状态码）"
        }
    } else {
        W "HTTP 失败: $($_.Exception.Message)"
    }
}

if ($listen -and $udp -and $procs2) {
    W "=== 重启成功 ==="
} else {
    W "=== 重启可能失败，请检查上方标有'错误'的项目 ==="
}
W "提示：重启期间的 syslog 不会补发，属正常现象；配置生效后的新日志会正常接收。"
W "结果已写入: $ResultFile"
$log | Out-File $ResultFile -Encoding UTF8
Read-Host "按回车退出"
