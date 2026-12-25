# RouterOS 日志外发配置 v2（在路由器上执行）
# 用法：
#   1. 必须先把下面的 serverIp 改成采集服务器的实际 IPv4 地址（没改脚本会中止）
#   2. 整段粘贴到 WinBox 的 Terminal 执行
#   3. 可重复执行：会先清理旧的 central 规则，不会产生重复条目
# 注意：每条日志只有一个严重级别，topics 之间是"与"关系，必须按级别分别建规则（7.25.3 同样适用）

:local serverIp "192.168.88.10";   # <<< 这里必须改成采集服务器实际 IP

# 防呆：地址没改就中止，避免日志又发到错误地址
:if ($serverIp = "192.168.88.10") do={
    :error "【已中止】请先把上面的 serverIp 改成采集服务器实际 IP，再重新执行！"
}

# 幂等清理：先删引用 central 的规则，再删 central action（顺序不能反）
/system logging remove [find where action=central]
/system logging action remove [find where name=central]

/system logging action
add name=central target=remote remote=$serverIp remote-port=514 \
    remote-log-format=syslog syslog-facility=local0 \
    syslog-time-format=iso8601 remote-protocol=udp

/system logging
add topics=info     action=central
add topics=warning  action=central
add topics=error    action=central
add topics=critical action=central
add topics=account  action=central

# 重点：dstnat / 防火墙连接日志（你截图里那类日志）单独开一条 firewall 规则
# 只有开启 firewall topic 才会外发 "dstnat ... src-mac ... proto TCP(SYN), x->y" 这类日志
add topics=firewall action=central

# ============================================================
# 关键前提：nat 规则必须开启 log，否则不会产生 dstnat 日志
# 在你要监控的 dstnat 规则上加 log=yes 和 log-prefix
# 示例（按你的实际 nat 规则修改）：
# /ip firewall nat
# set [find where comment="监控端口映射"] log=yes log-prefix="PORT-HIT:"
#
# 若只想记录重点端口（默认 80/443，可在后台按需增删）的访问，
# 建议单独建一条匹配这些端口的 dstnat 规则并 log=yes，避免日志量过大：
# /ip firewall nat
# add chain=dstnat action=accept dst-port=80,443 \
#     log=yes log-prefix="WATCH-PORT:" place-before=0
# 注：UDP 服务需另建对应协议规则
# ============================================================

# 封禁 IP 由页面导出 TXT 后人工处理，本脚本不涉及任何防火墙拦截配置
# 导出前请在页面把误判 IP 点「排除」，被排除的不写入导出文件

# 执行后立即核对：输出里 remote 必须等于你填的服务器 IP
/system logging action print where name=central
/system logging print where action=central

# 验证（用 warning + login failure 关键词，才会进告警中心；info 级别不触发告警）
:log warning "login failure for user test from 1.2.3.4 via ssh"

# 排错命令（按需执行）
# /tool sniffer quick host=$serverIp port=514
