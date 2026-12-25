# RouterOS Alert - 页面访问诊断（只读，不修改任何配置）
# 用法：powershell -ExecutionPolicy Bypass -File .\diagnose.ps1

$ErrorActionPreference = "Continue"

Write-Host "===== 1. Python 解释器 ====="
Get-Command python -ErrorAction SilentlyContinue | Select-Object Name, Source
python --version 2>&1

Write-Host "`n===== 2. 计划任务状态 ====="
$t = Get-ScheduledTask -TaskName "RouterOS Alert Service" -ErrorAction SilentlyContinue
if ($t) {
    $i = $t | Get-ScheduledTaskInfo
    Write-Host ("状态={0} 上次运行={1} 结果码={2}" -f $t.State, $i.LastRunTime, $i.LastTaskResult)
    Write-Host ("执行={0} 参数={1} 目录={2}" -f $t.Actions[0].Execute, $t.Actions[0].Arguments, $t.Actions[0].WorkingDirectory)
} else {
    Write-Host "未找到计划任务 RouterOS Alert Service"
}

Write-Host "`n===== 3. python 进程 ====="
Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
    Select-Object ProcessId, Name, CommandLine | Format-List

Write-Host "`n===== 4. 18080 端口监听 ====="
$conns = Get-NetTCPConnection -LocalPort 18080 -State Listen -ErrorAction SilentlyContinue
if ($conns) {
    $conns | Select-Object LocalAddress, LocalPort, State, OwningProcess | Format-Table -AutoSize
} else {
    Write-Host "18080 端口没有监听者 —— 服务未启动或启动失败"
}

Write-Host "`n===== 5. 本机直连测试（关键） ====="
try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:18080/" -UseBasicParsing -TimeoutSec 6 -ErrorAction Stop
    Write-Host ("HTTP {0}  内容前120字: {1}" -f $r.StatusCode, $r.Content.Substring(0, [Math]::Min(120, $r.Content.Length)))
} catch {
    $resp = $_.Exception.Response
    if ($resp) {
        $code = [int]$resp.StatusCode
        Write-Host ("HTTP {0}  (401=服务正常,只是需要登录)" -f $code)
        try {
            $reader = New-Object System.IO.StreamReader($resp.GetResponseStream())
            Write-Host ("响应体: {0}" -f $reader.ReadToEnd())
        } catch {}
    } else {
        Write-Host ("无响应: {0}" -f $_.Exception.Message)
    }
}

Write-Host "`n===== 6. 服务器本机 IP ====="
Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
    Select-Object IPAddress, InterfaceAlias | Format-Table -AutoSize

Write-Host "`n===== 7. 系统代理设置 ====="
$p = Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings" -ErrorAction SilentlyContinue
Write-Host ("ProxyEnable={0}  ProxyServer={1}" -f $p.ProxyEnable, $p.ProxyServer)

Write-Host "`n===== 8. 诊断完成 ====="
Write-Host "请把以上全部输出发回，重点看第 4、5、7 项。"
