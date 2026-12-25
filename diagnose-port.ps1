# diagnose-port.ps1 - 诊断重点端口(默认8291)在 port_access 与黑名单中的实际情况（只读，不改任何数据）
# 用法：powershell -ExecutionPolicy Bypass -File .\diagnose-port.ps1 80
$ErrorActionPreference = "Continue"
# 让 PowerShell 正确解码 Python 的 UTF-8 输出（否则中文乱码）
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$Dir = $PSScriptRoot
$Result = Join-Path $Dir "diagnose-port-result.txt"
$Port = if ($args.Count -gt 0) { $args[0] } else { "80" }
$log = New-Object System.Collections.ArrayList
function W($s) { [void]$log.Add([string]$s); Write-Host $s }

# 找真实 Python（排除 Microsoft Store 的 WindowsApps stub）
$cands = @(
    "$env:LOCALAPPDATA\Programs\Python\Python315\python.exe",
    "C:\Program Files\Python315\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
    "C:\Program Files\Python312\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
    "C:\Program Files\Python311\python.exe"
)
$py = $null
foreach ($c in $cands) { if (Test-Path $c) { $py = $c; break } }
if (-not $py) {
    foreach ($w in @(where.exe python 2>$null)) {
        if ($w -and $w -notlike "*WindowsApps*" -and (Test-Path $w)) { $py = $w; break }
    }
}
if (-not $py) {
    W "未找到真实 Python，请先安装官方 Python 3.15"
    $log | Out-File $Result -Encoding UTF8
    exit 1
}
W "Python: $py"
W "工作目录: $Dir"

$pycode = @"
import os
os.chdir(r'$Dir')
import iploc, server
port = int('$Port')
c = server.DB
print('=== port_access 中 hit_port=%d 的记录 ===' % port)
rows = c.execute('SELECT time,src_ip,src_port,dst_ip,dst_port,external_ip,location FROM port_access WHERE hit_port=? ORDER BY id DESC LIMIT 50', (port,)).fetchall()
if not rows:
    print('  无记录：说明该端口的访问日志没有被解析入库（检查 RouterOS 是否 log=yes）')
for r in rows:
    print('  %s | %s:%s -> %s:%s | external=%s | 归属地=%s' % (
        r['time'], r['src_ip'], r['src_port'], r['dst_ip'], r['dst_port'],
        r['external_ip'] or '-', r['location']))
print('-' * 50)
print('=== 当前黑名单（BLOCK_SIDE=%s, 最低命中=%d） ===' % (server.BLOCK_SIDE, server.BLOCK_MIN_HITS))
bl = server.blacklist()
if not bl:
    print('  黑名单为空')
for b in bl:
    print('  %s | 命中%d | 端口%s | 归属地%s' % (b['ip'], b['cnt'], b['ports'], b['location']))
print('-' * 50)
print('=== 外部地址栏判定（公网对本地访问才计入，含自身公网） ===')
print('  自身公网地址: %s' % (','.join(sorted(server.OWN_PUBLIC_IPS)) or '未配置'))
for r in rows:
    ext = iploc.external_of(r['src_ip'], r['dst_ip'], server.OWN_PUBLIC_IPS)
    if iploc.is_public(r['src_ip']):
        why = '计入外部地址=%s（公网源访问本地）' % ext
    elif ext and ext in server.OWN_PUBLIC_IPS:
        why = '计入外部地址=%s（hairpin 经自身公网访问映射端口）' % ext
    elif iploc.is_public(r['dst_ip']):
        why = '不计入（本地主动对外，目的 %s 是被访问目标）' % r['dst_ip']
    else:
        why = '不计入（纯内网互通）'
    print('  %s:%s -> %s:%s : %s' % (r['src_ip'], r['src_port'], r['dst_ip'], r['dst_port'], why))
print('-' * 50)
print('=== 该端口各源 IP 的封禁判定（自身公网地址排除） ===')
for ip in sorted(set(r['src_ip'] for r in rows)):
    pub = iploc.is_public(ip)
    cand = server.block_candidate(ip, '192.168.88.1')
    if cand:
        reason = '是'
    elif ip in server.OWN_PUBLIC_IPS:
        reason = '否（自身公网地址，按设计排除）'
    elif not pub:
        reason = '否（内网源/hairpin，按设计不封禁）'
    else:
        reason = '否'
    print('  源 %s : 公网地址=%s, 进黑名单=%s' % (ip, pub, reason))
print('-' * 50)
print('=== 监控端口总数 ===')
print('  %d 个: %s' % (len(server.WATCH_PORTS), ','.join(str(x) for x in sorted(server.WATCH_PORTS))))
"@
$tmp = Join-Path $Dir "_diag_port_tmp.py"
[System.IO.File]::WriteAllText($tmp, $pycode, (New-Object System.Text.UTF8Encoding($false)))
Write-Host ""
& $py $tmp 2>&1 | ForEach-Object { W $_ }
Remove-Item $tmp -ErrorAction SilentlyContinue
W ""
W "结果已写入: $Result"
$log | Out-File $Result -Encoding UTF8
