#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
安全态势报告生成器（只读）
=====================================================================
用途：从 alerts.db 只读取数，按"上一完整自然周期"生成手机友好的
      自包含 HTML 报告 + PNG 缩略图 + JSON 摘要，供推送脚本使用。

数据源：port_access（外部地址，external_ip<>''）、alerts（告警等级）。
        严格不是黑名单 ip_status，也不是拦截记录。

周期口径（左闭右闭，time 为 'YYYY-MM-DD HH:MM:SS' 字符串）：
  --period daily   锚点日当天 00:00:00 ~ 23:59:59
  --period weekly  锚点日所在自然周 周一00:00:00 ~ 周日23:59:59
  --period monthly 锚点日所在自然月 1日00:00:00 ~ 月末23:59:59
  调用示例：日报传"数据日=昨天"；周一09:00发周报传上周任意一天；
           每月1日发月报传上月任意一天。

等级配色（与后台告警标签 l1~l4 完全一致）：
  4级 红 #f53f3f  疑似暴力破解
  3级 橙 #ff7d00  严重级别/登录失败/未知DHCP
  2级 黄 #d46b08  链路中断/接口断开/重点端口访问
  1级 绿 #00a870  丢弃报文

用法：
  python report_generator.py --period daily --date 2026-12-17
  python report_generator.py --period weekly --date 2026-12-14 --mock
  python report_generator.py --period monthly --date 2026-12-01 --out ./reports
=====================================================================
"""
import argparse
import html
import json
import os
import re
import sqlite3
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)
import geodata  # noqa: E402
import iploc  # noqa: E402  FUNC-17：归属地英文名归一化

DB_PATH = os.path.join(BASE, "alerts.db")
OUT_DIR = os.path.join(BASE, "reports")
BRAND_PATH = os.path.join(BASE, "branding.json")
PUBLIC_PATH = os.path.join(BASE, "public_config.json")


def _cfg_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else default
    except Exception:
        return default


def brand_cfg():
    return _cfg_json(BRAND_PATH, {})


def public_cfg():
    return _cfg_json(PUBLIC_PATH, {})


def top_n():
    try:
        return max(5, min(20, int(public_cfg().get("top_n", 10))))
    except Exception:
        return 10


def report_brand_tail():
    b = brand_cfg()
    yr = str(datetime.now().year) if b.get("auto_year", True) else "2026"
    cp = "© %s %s · %s" % (yr, b.get("copyright_brand", ""), b.get("copyright_sub", ""))
    if b.get("copyright_extra"):
        cp += ". " + str(b["copyright_extra"])
    return ("%s　|　" % cp, str(b.get("system_name", "网络安全防护监控系统")),
            "未指定设备")


# "来源不详"统一标签（FUNC-15，特殊方案出口，与 server.py/iploc.py 口径一致）
UNKNOWN_LABEL = "来源不详"

# 国家英文名 -> 中文名（与 server.py 的 _country_display 口径一致）
_CN_COUNTRY = {}
for _cn, _en in geodata.COUNTRY_ALIAS.items():
    _CN_COUNTRY.setdefault(_en, _cn)
# FUNC-17：优先用权威显示译名表（221 国全覆盖），再补旧反查里的额外别名
for _en, _cn in getattr(geodata, "COUNTRY_CN", {}).items():
    _CN_COUNTRY[_en] = _cn


def country_display(name_en):
    return _CN_COUNTRY.get(name_en, name_en) or name_en


LV_COLOR = {4: "#f53f3f", 3: "#ff7d00", 2: "#d46b08", 1: "#00a870"}

# 频次柱状图配色：统一暖色五级色阶（全球/国内/地址清单共用一套）
# 五级语义（由浅到深）：1低 -> 2中低 -> 3中 -> 4中高 -> 5高
# 色值：低#FBE4CF 浅杏 / 中低#F4B884 浅橙 / 中#E8894E 橙 /
#       中高#D05A28 深橙红 / 高#A8331A 深赤
FREQ_COLOR = ["#FBE4CF", "#F4B884", "#E8894E", "#D05A28", "#A8331A"]
FREQ_LV_NAME = {1: "低", 2: "中低", 3: "中", 4: "中高", 5: "高"}


def freq_level(v, mx):
    """按当期最高值为 100% 的比例分 5 档；当期最高者恒为第 5 档（高/最深色）。"""
    if mx <= 0:
        return 1
    r10 = v * 10.0 / mx
    if r10 >= 8:
        return 5
    if r10 >= 6:
        return 4
    if r10 >= 4:
        return 3
    if r10 >= 2:
        return 2
    return 1


def freq_color(v, mx):
    return FREQ_COLOR[freq_level(v, mx) - 1]


def num_color(v, mx):
    """柱内数字颜色按等级硬性指定：高/中高/中(L5~L3)用白字，中低/低(L2~L1)用黑字。"""
    return "#ffffff" if freq_level(v, mx) >= 3 else "#1f2329"


LV_NAME = {
    4: "4级·高危",
    3: "3级·严重",
    2: "2级·中危",
    1: "1级·低危",
}
LV_RULE = {
    4: "疑似暴力破解（1分钟≥5次）",
    3: "严重级别 / 登录失败 / 未知DHCP",
    2: "链路中断 / 接口断开 / 重点端口访问",
    1: "丢弃报文",
}
IPV4_RE = re.compile(r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)")


# ---------------------------------------------------------------------
# 周期边界
# ---------------------------------------------------------------------
def period_bounds(period, anchor_iso):
    d = date.fromisoformat(anchor_iso)
    if period == "daily":
        s = datetime(d.year, d.month, d.day, 0, 0, 0)
        e = datetime(d.year, d.month, d.day, 23, 59, 59)
    elif period == "weekly":
        mon = d - timedelta(days=d.weekday())
        sun = mon + timedelta(days=6)
        s = datetime(mon.year, mon.month, mon.day, 0, 0, 0)
        e = datetime(sun.year, sun.month, sun.day, 23, 59, 59)
    elif period == "monthly":
        first = date(d.year, d.month, 1)
        if d.month == 12:
            last = date(d.year, 12, 31)
        else:
            last = date(d.year, d.month + 1, 1) - timedelta(days=1)
        s = datetime(first.year, first.month, first.day, 0, 0, 0)
        e = datetime(last.year, last.month, last.day, 23, 59, 59)
    else:
        raise ValueError("period must be daily|weekly|monthly")
    fmt = "%Y-%m-%d %H:%M:%S"
    return s.strftime(fmt), e.strftime(fmt)


def range_text(meta, style="minute"):
    """FUNC-54 统计区间展示口径：日报必须完整标出 00:00:00 ~ 23:59:59；
    周报/月报维持各自原精度（PNG 到日、摘要到分钟），标题日期与统计逻辑均不变。"""
    s, e = meta["start"], meta["end"]
    if meta.get("period") == "daily":
        return "%s ~ %s" % (s, e)
    if style == "day":
        return "%s ~ %s" % (s[:10], e[:10])
    return "%s ~ %s" % (s[:16], e[:16])


PERIOD_CN = {"daily": "日报", "weekly": "周报", "monthly": "月报"}


# ---------------------------------------------------------------------
# 只读数据库
# ---------------------------------------------------------------------
# XL-20：与 server.py 同源的告警破解 IP 解析（文本规则，不依赖告警等级）
_ALERT_LOGIN_IP = re.compile(r"login failure\b.*?\bfrom\s+(\d+\.\d+\.\d+\.\d+)", re.I)
_ALERT_PHASE1_IP = re.compile(r"(\d+\.\d+\.\d+\.\d+)\[\d+\]\s*<=>\s*(\d+\.\d+\.\d+\.\d+)\[\d+\]", re.I)
_ALERT_LEAD_IP = re.compile(r"^(\d+\.\d+\.\d+\.\d+)\s+(?:phase1 negotiation failed|failed to get valid proposal)", re.I)
_ALERT_ATTACK_HINT = re.compile(
    r"login failure|phase1 negotiation failed|failed to get valid proposal|疑似暴力破解", re.I)


def _own_public_ips():
    try:
        with open(os.path.join(BASE, "config.json"), encoding="utf-8") as f:
            return set(json.load(f).get("OWN_PUBLIC_IPS") or [])
    except Exception:
        return set()


def _watch_ports():
    try:
        with open(os.path.join(BASE, "config.json"), encoding="utf-8") as f:
            return set(int(p) for p in (json.load(f).get("WATCH_PORTS") or []))
    except Exception:
        return set()


# XL-24：与 server.py 同源的告警端口证据提取（直连开放服务，无证据留 0）
_ALERT_PORT_PAIR = re.compile(
    r"(\d+\.\d+\.\d+\.\d+)\[(\d+)\]\s*<=>\s*(\d+\.\d+\.\d+\.\d+)\[(\d+)\]", re.I)
_ALERT_VIA_SERVICE = re.compile(r"\bvia\s+(api-ssl|api|ssh|telnet|winbox)\b", re.I)
_ALERT_VIA_PORT = {"ssh": 22, "telnet": 23, "winbox": 8291,
                   "api": 8728, "api-ssl": 8729}
_ALERT_EXPLICIT_PORT = re.compile(
    r"\[(\d+)\]|\b(?:dst[- ]?port|port)\s*[=: ]\s*(\d+)\b", re.I)


def _alert_port_from_alert(msg, own, watch_ports):
    """从告警正文提取有证据的命中端口；无可靠证据返回 0，绝不伪造。"""
    s = msg or ""
    svc = set(watch_ports) | set(_ALERT_VIA_PORT.values())
    m = _ALERT_PORT_PAIR.search(s)
    if m:
        a, pa, b, pb = m.group(1), int(m.group(2)), m.group(3), int(m.group(4))
        if a in own and b not in own:
            return pa
        if b in own and a not in own:
            return pb
        if pa in svc and pb not in svc:
            return pa
        if pb in svc and pa not in svc:
            return pb
        return 0
    m = _ALERT_VIA_SERVICE.search(s)
    if m:
        return _ALERT_VIA_PORT.get(m.group(1).lower(), 0)
    for g in _ALERT_EXPLICIT_PORT.finditer(s):
        p = int(g.group(1) or g.group(2))
        if p in svc:
            return p
    return 0


def _attack_ip_from_alert(msg, own):
    """提取告警中的公网攻击者 IP；不可解析 / 内网 / 自身公网返回空串。"""
    s = msg or ""
    if not _ALERT_ATTACK_HINT.search(s):
        return ""
    m = _ALERT_LOGIN_IP.search(s)
    if m:
        cand = m.group(1)
    else:
        m = _ALERT_PHASE1_IP.search(s)
        if m:
            a, b = m.group(1), m.group(2)
            cand = a if (b in own and a not in own) else b
        else:
            m = _ALERT_LEAD_IP.match(s)
            cand = m.group(1) if m else ""
    return cand if (cand and iploc.is_public(cand) and cand not in own) else ""


def read_db(start, end):
    uri = "file:%s?mode=ro" % DB_PATH.replace("\\", "/")
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    pa = con.execute(
        "SELECT time,router,action,proto,src_ip,src_port,dst_ip,dst_port,"
        "external_ip,location,mac,hit_port FROM port_access "
        "WHERE external_ip<>'' AND time>=? AND time<=? ORDER BY time",
        (start, end),
    ).fetchall()
    al = con.execute(
        "SELECT time,router,level,sev,rule,status,need_ack,msg FROM alerts "
        "WHERE time>=? AND time<=? ORDER BY time",
        (start, end),
    ).fetchall()
    con.close()
    pa_list, al_list = [dict(r) for r in pa], [dict(r) for r in al]
    # XL-20 / XL-24：报告与系统外部地址同源，合并告警解析出的破解 IP，
    # 并按告警文本证据提取命中端口（无证据留 0，不改库）
    own = _own_public_ips()
    watch = _watch_ports()
    for a in al_list:
        ip = _attack_ip_from_alert(a.get("msg") or "", own)
        if not ip:
            continue
        pa_list.append({
            "time": a.get("time") or "", "router": a.get("router") or "",
            "action": "", "proto": "", "src_ip": ip, "src_port": 0,
            "dst_ip": "", "dst_port": 0, "external_ip": ip,
            "location": iploc.lookup(ip) or "", "mac": "",
            "hit_port": _alert_port_from_alert(a.get("msg") or "", own, watch),
            "source": "alert",
        })
    pa_list.sort(key=lambda x: x.get("time") or "")
    return pa_list, al_list


# ---------------------------------------------------------------------
# 模拟数据（仅本地预览用；服务器运行不会触发）
# ---------------------------------------------------------------------
def mock_data(start, end):
    base = [
        ("203.0.113.24", "美国 洛杉矶 US", "443", "美国", None),
        ("198.51.100.61", "德国 法兰克福 DE", "80", "德国", None),
        ("192.0.2.17", "新加坡 SG", "443", "新加坡", None),
        ("45.83.64.19", "荷兰 阿姆斯特丹 NL", "80", "荷兰", None),
        ("91.240.118.2", "俄罗斯 莫斯科 RU", "443", "俄罗斯", None),
        ("103.21.59.8", "中国 广东 深圳 CN", "443", "中国", "广东"),
        ("116.24.66.9", "中国 广东 广州 CN", "80", "中国", "广东"),
        ("223.104.7.5", "中国 浙江 杭州 CN", "443", "中国", "浙江"),
        ("61.135.169.2", "中国 北京 CN", "80", "中国", "北京"),
        ("58.246.19.7", "中国 上海 CN", "443", "中国", "上海"),
        ("185.220.101.4", "美国 芝加哥 US", "22", "美国", None),
        ("104.16.90.3", "美国 纽约 US", "443", "美国", None),
        ("89.248.165.1", "法国 巴黎 FR", "80", "法国", None),
        ("123.58.180.7", "中国 浙江 杭州 CN", "443", "中国", "浙江"),
        ("111.206.37.9", "中国 北京 CN", "80", "中国", "北京"),
    ]
    rows = []
    y, m, d = [int(x) for x in start[:10].split("-")]
    for i in range(96):
        ext, loc, port, country, prov = base[i % len(base)]
        hh = 8 + (i % 14)
        mm = (i * 7) % 60
        ts = "%04d-%02d-%02d %02d:%02d:%02d" % (y, m, d, hh, mm, i % 60)
        rows.append({
            "time": ts, "router": "未指定设备", "action": "accept", "proto": "tcp",
            "src_ip": ext, "src_port": 51000 + i,
            "dst_ip": "192.168.88.1" if country != "中国" else "192.168.88.2",
            "dst_port": int(port), "external_ip": ext, "location": loc,
            "mac": "", "hit_port": int(port),
        })
    alerts = []
    for i, (lvl, rule, ip) in enumerate([
        (4, "疑似暴力破解(1分钟≥5次)", "203.0.113.24"),
        (3, "登录失败", "198.51.100.61"),
        (3, "严重级别", "45.83.64.19"),
        (2, "重点端口访问", "103.21.59.8"),
        (2, "重点端口访问", "192.0.2.17"),
        (1, "丢弃报文", "91.240.118.2"),
        (4, "疑似暴力破解(1分钟≥5次)", "203.0.113.24"),
    ]):
        hh = 9 + i
        alerts.append({
            "time": "%04d-%02d-%02d %02d:12:00" % (y, m, d, hh),
            "level": lvl, "sev": "error" if lvl >= 3 else "warning",
            "rule": rule, "status": "open" if i % 3 == 0 else "ack",
            "need_ack": 1 if lvl >= 3 else 0,
            "msg": "login failure from %s user admin" % ip,
        })
    return rows, alerts


# ---------------------------------------------------------------------
# 聚合
# ---------------------------------------------------------------------
def internal_addr(r):
    ext = r.get("external_ip") or ""
    if r.get("src_ip") == ext:
        return "%s:%s" % (r.get("dst_ip", ""), r.get("dst_port", ""))
    if r.get("dst_ip") == ext:
        return "%s:%s" % (r.get("src_ip", ""), r.get("src_port", ""))
    return "%s:%s" % (r.get("dst_ip", ""), r.get("dst_port", ""))


def aggregate(pa_rows, al_rows):
    # IP -> 最高告警等级（从 alert.msg 提取 IP 关联，取不到默认 2=重点端口访问）
    ip_level = defaultdict(int)
    for a in al_rows:
        lv = int(a.get("level") or 0)
        for ip in IPV4_RE.findall(a.get("msg") or ""):
            if lv > ip_level[ip]:
                ip_level[ip] = lv

    country_cnt = defaultdict(int)
    country_ips = defaultdict(set)
    country_last = defaultdict(str)
    china_prov_cnt = defaultdict(int)
    china_prov_last = defaultdict(str)
    china_city_cnt = defaultdict(lambda: defaultdict(int))
    ip_stat = {}

    for r in pa_rows:
        loc = r.get("location") or ""
        ext = r.get("external_ip") or ""
        c_en = geodata.country_of(loc)
        cn = country_display(c_en) if c_en else UNKNOWN_LABEL
        lv = ip_level.get(ext, 2)
        if not c_en:
            # 只有归属地本身就是内网标记时才归入本地出站；
            # 其余解析失败统一归入「来源不详」（FUNC-15，与前端/地图口径一致，
            # 不再出现"未知/未知归属/来源不详"三标签打架）。
            if loc in ("本地出站/内网通信", "内网地址", "-", ""):
                cn = "本地出站/内网通信"
        country_cnt[cn] += 1
        country_ips[cn].add(ext)
        _t = r.get("time", "") or ""
        if _t > country_last[cn]:
            country_last[cn] = _t
        is_cn = geodata.is_domestic(loc)
        if is_cn:
            prov = geodata.province_name(loc) or UNKNOWN_LABEL
            china_prov_cnt[prov] += 1
            if _t > china_prov_last[prov]:
                china_prov_last[prov] = _t
            seg = ""
            toks = loc.split()
            for i, t in enumerate(toks):
                if geodata.PROVINCE_ALIAS.get(t.strip()) == prov or \
                   geodata.PROVINCE_ALIAS.get(t.strip().lower()) == prov:
                    seg = toks[i + 1].strip() if len(toks) > i + 1 else ""
                    break
            city = (seg[:-1].strip() if seg.endswith("市") and len(seg) > 1 else (seg or prov))
            china_city_cnt[prov][city] += 1
        st = ip_stat.setdefault(ext, {
            "external_ip": ext, "internal": internal_addr(r),
            "location": loc, "hit_ports": set(), "cnt": 0,
            "last": "", "level": 2,
            "region": "国内" if is_cn else "国外",
            "country": cn,
            "prov": (geodata.province_name(loc) or UNKNOWN_LABEL) if is_cn else "",
        })
        st["cnt"] += 1
        st["hit_ports"].add(str(r.get("hit_port", "")))
        if r.get("time", "") > st["last"]:
            st["last"] = r.get("time", "")
        if lv > st["level"]:
            st["level"] = lv

    lv_cnt = defaultdict(int)
    for a in al_rows:
        lv = int(a.get("level") or 0)
        if lv in (1, 2, 3, 4):
            lv_cnt[lv] += 1

    def _sort_unknown_last(out):
        """FUNC-15：来源不详固定沉底（不参与次数排序），并打标记供渲染层特殊处理。"""
        for r in out:
            if r["name"] == UNKNOWN_LABEL:
                r["unknown"] = 1
        out.sort(key=lambda x: x["name"])
        out.sort(key=lambda x: x["last"], reverse=True)
        out.sort(key=lambda x: -x["value"])
        out.sort(key=lambda x: 1 if x.get("unknown") else 0)  # 沉底
        return out

    def country_rows():
        out = []
        for name, cnt in country_cnt.items():
            ips = country_ips[name]
            lv = max([ip_level.get(ip, 2) for ip in ips] or [2])
            out.append({"name": name, "value": cnt, "level": lv, "ips": len(ips),
                        "last": country_last.get(name, "")})
        return _sort_unknown_last(out)

    def china_rows():
        out = []
        for name, cnt in china_prov_cnt.items():
            cities = china_city_cnt.get(name, {})
            top = sorted(cities.items(), key=lambda x: (-x[1], x[0]))[:6]
            out.append({
                "name": name, "value": cnt,
                "cities": [{"name": c, "value": v} for c, v in top],
                "last": china_prov_last.get(name, ""),
            })
        return _sort_unknown_last(out)

    # 地址清单颜色与柱状图对应来源同档同色：国外按国家频次、国内按省份频次
    ctry_mx = max(country_cnt.values()) if country_cnt else 1
    prov_mx = max(china_prov_cnt.values()) if china_prov_cnt else 1
    addr_rows = []
    for ext, st in ip_stat.items():
        if st["region"] == "国内":
            src_v = china_prov_cnt.get(st["prov"], 0)
            color = freq_color(src_v, prov_mx)
        else:
            src_v = country_cnt.get(st["country"], 0)
            color = freq_color(src_v, ctry_mx)
        addr_rows.append({
            "external_ip": ext, "internal": st["internal"],
            "location": st["location"],
            "hit_ports": "/".join(sorted(st["hit_ports"], key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else x))),
            "cnt": st["cnt"], "last": st["last"], "level": st["level"],
            "region": st["region"], "color": color,
        })
    addr_rows.sort(key=lambda x: (-x["cnt"], x["external_ip"]))

    alert_rows = []
    for a in al_rows:
        alert_rows.append({
            "time": a.get("time", ""), "level": int(a.get("level") or 0),
            "rule": a.get("rule", ""), "status": a.get("status", "open"),
            "need_ack": int(a.get("need_ack") or 0),
        })
    unconfirmed = sum(1 for a in alert_rows if a["need_ack"] and a["status"] == "open")

    stats = {
        "external_ips": len(ip_stat),
        "countries": len([c for c in country_cnt if c != "本地出站/内网通信"]),
        "port_hits": len(pa_rows),
        "alerts": len(al_rows),
        "unconfirmed": unconfirmed,
    }
    return {
        "country": country_rows(),
        "china": china_rows(),
        "addr": addr_rows,
        "alerts": alert_rows,
        "lv": [{"level": lv, "name": LV_NAME[lv], "rule": LV_RULE[lv],
                "value": lv_cnt.get(lv, 0), "color": LV_COLOR[lv]}
               for lv in (4, 3, 2, 1)],
        "stats": stats,
    }


# ---------------------------------------------------------------------
# HTML 渲染（自包含、内联 CSS、手机竖屏优先；不依赖任何 CDN）
# ---------------------------------------------------------------------
def esc(s):
    return html.escape(str(s if s is not None else ""))


def cap_bar_rows(rows, limit):
    """柱状图 Top N 闸门（HTML/PNG 同源）：超限截断；若被截断部分含来源不详，保留一位以体现不丢信息。"""
    if limit is None or len(rows) <= limit:
        return rows, False
    head = rows[:limit]
    if any(r.get("unknown") for r in rows[limit:]):
        unk = [r for r in rows if r.get("unknown")][-1]
        head = head[:limit - 1] + [unk]
    return head, True


def bars_html(rows, level_key=True, limit=None):
    """频次柱状图：颜色按当期最高值比例分档；数字统一置于柱内最右侧，按等级指定字色、不加粗。"""
    if not rows:
        return '<div class="empty">本周期无数据</div>'
    total = len(rows)
    rows, truncated = cap_bar_rows(rows, limit)
    mx = max(r["value"] for r in rows) or 1
    out = []
    for r in rows:
        unk = bool(r.get("unknown"))
        # FUNC-15/UI-09：来源不详——柱灰、标签红、数字红，不参与五级暖色档
        color = "#b0b4bb" if unk else freq_color(r["value"], mx)
        num_color_v = "#f53f3f" if unk else num_color(r["value"], mx)
        w = max(8, round(r["value"] * 100.0 / mx, 1))
        num = '<span class="bar-num in" style="color:%s">%d</span>' % (num_color_v, r["value"])
        sub = ""
        if "cities" in r and r["cities"]:
            sub = '<div class="sub">' + " · ".join(
                "%s %d" % (esc(c["name"]), c["value"]) for c in r["cities"]) + "</div>"
        elif "ips" in r:
            sub = '<div class="sub">涉及 %d 个外部地址</div>' % r["ips"]
        label_html = ('<span style="color:#f53f3f">%s</span>' % esc(r["name"])) if unk else esc(r["name"])
        out.append(
            '<div class="bar-row"><div class="bar-label">%s</div>'
            '<div class="bar-track"><div class="bar-fill" style="width:%s%%;min-width:44px;background:%s">%s</div></div>%s</div>'
            % (label_html, w, color, num, sub)
        )
    if truncated:
        out.append('<div style="color:#86909c;font-size:11px;margin-top:4px">'
                   '显示前 %d / 共 %d 条</div>' % (limit, total))
    # 底部红字注释（报告保留在柱状图卡片内）：只要有来源不详条目就加
    if any(r.get("unknown") for r in rows):
        out.append('<div style="color:#f53f3f;font-size:11px;margin-top:4px">'
                   '注：IP 库源无法定位，不计入地图打点</div>')
    return "".join(out)


def render_html(meta, data):
    st = data["stats"]
    title = "安全态势%s · %s" % (PERIOD_CN[meta["period"]], meta["data_date"])
    cards = [
        ("外部地址", st["external_ips"]),
        ("涉及国家/地区", st["countries"]),
        ("重点端口命中", st["port_hits"]),
        ("新增告警", st["alerts"]),
        ("未确认告警", st["unconfirmed"]),
    ]
    card_html = "".join(
        '<div class="k"><div class="kl">%s</div><div class="kn">%d</div></div>' % (esc(k), v)
        for k, v in cards
    )

    # FUNC-58/UI-124：日报柱状图与国外/国内地址清单统一 Top 20 闸门（HTML+PNG 同源）；
    # 周报/月报柱状图维持原全量、地址清单维持公开参数 top_n；不做图像压缩
    daily = meta["period"] == "daily"
    addr_limit = 20 if daily else top_n()
    bar_limit = 20 if daily else None

    def addr_head(region, n):
        if addr_limit is not None and n > addr_limit:
            return "显示前 %d / 共 %d 条" % (addr_limit, n)
        return "%d 条" % n

    def addr_html_of(region):
        rows = [a for a in data["addr"] if a.get("region") == region]
        if not rows:
            return '<div class="empty">本周期无%s访问地址</div>' % region
        shown = rows if addr_limit is None else rows[:addr_limit]
        return "".join(
            '<div class="row"><div class="ip"><span class="sw" style="background:%s"></span>%s</div>'
            '<div class="meta">内部 %s · 端口 %s · %d 次 · %s</div>'
            '<div class="loc">%s</div></div>'
            % (a.get("color", "#FBE4CF"), esc(a["external_ip"]),
               esc(a["internal"]), esc(a["hit_ports"]),
               a["cnt"], esc(a["last"]),
               esc(iploc.gate_location_text(iploc.normalize_location_text(a["location"]), limit=58)))
            for a in shown
        )

    addr_abroad = addr_html_of("国外")
    addr_domestic = addr_html_of("国内")
    n_abroad = sum(1 for a in data["addr"] if a.get("region") == "国外")
    n_domestic = sum(1 for a in data["addr"] if a.get("region") == "国内")
    h_abroad = addr_head("国外", n_abroad)
    h_domestic = addr_head("国内", n_domestic)
    tail_note = ("地址清单按命中次数各显示前 %d 条，其余详见系统明细；<br>" % addr_limit
                 if addr_limit is not None else "")

    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>%s</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,"Microsoft YaHei",sans-serif;background:#f5f6f8;color:#1f2329;padding:12px;line-height:1.5}
.wrap{max-width:760px;margin:0 auto}
h1{font-size:19px;font-weight:600;margin-bottom:4px}
.subtitle{font-size:12px;color:#86909c;margin-bottom:14px}
.hint{font-size:12px;color:#1a9c4a;margin-bottom:14px}
.k-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:8px;margin-bottom:16px}
.k{background:#fff;border:1px solid #e5e6eb;border-radius:8px;padding:10px}
.kl{font-size:12px;color:#86909c}.kn{font-size:22px;font-weight:600;margin-top:2px}
.card{background:#fff;border:1px solid #e5e6eb;border-radius:8px;padding:12px;margin-bottom:12px}
.card h2{font-size:15px;font-weight:600;margin-bottom:10px;padding-bottom:8px;border-bottom:1px solid #f0f1f2}
.bar-row{margin-bottom:9px}
.bar-label{font-size:13px;margin-bottom:3px}
.bar-track{position:relative;background:#f2f3f5;border-radius:5px;height:20px}
.bar-fill{height:100%%;border-radius:5px;opacity:.9}
.bar-num{font-size:12px;line-height:20px;font-weight:400}
.bar-num.in{display:block;width:100%%;text-align:right;padding-right:8px}
.sub{font-size:11px;color:#86909c;margin-top:2px;word-break:break-all}
.row{border-bottom:1px solid #f2f3f5;padding:7px 0}
.row:last-child{border-bottom:none}
.ip{font-size:13px;font-weight:600;word-break:break-all;display:flex;align-items:center;gap:6px}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;flex:none}
.meta{font-size:11px;color:#4e5969;margin-top:2px;word-break:break-all}
.loc{font-size:11px;color:#86909c;margin-top:1px}
.empty{font-size:13px;color:#86909c;padding:12px;text-align:center}
.foot{font-size:11px;color:#86909c;line-height:1.7;padding:8px 2px 20px}
</style></head><body><div class="wrap">
<h1>%s</h1>
<div class="subtitle">统计区间：%s ~ %s　|　报告日期：%s</div>
<div class="hint">命中来源：防火墙实时日志（外部地址）· 本报表不是黑名单，也不是拦截记录</div>
<div class="k-grid">%s</div>
<div class="card"><h2>全球访问来源（国家/地区 · 频次）</h2>%s</div>
<div class="card"><h2>国内访问来源（省级 · 频次）</h2>%s</div>
<div class="card"><h2>外部来源地址清单（国外 · %s）</h2>%s</div>
<div class="card"><h2>内部来源地址清单（国内 · %s）</h2>%s</div>
<div class="foot">
口径说明：频次＝该国家/省份/地址在区间内的连接记录数；<br>
颜色分 5 档，由浅到深＝低 / 中低 / 中 / 中高 / 高（最高恒为高），地址清单色块与来源同档同色；<br>
%s%s系统：%s　|　设备：%s　|　生成时间：%s
</div></div></body></html>
    """ % (
        esc(title), esc(title),
        esc(meta["start"]), esc(meta["end"]), esc(meta["data_date"]),
        card_html,
        bars_html(data["country"], True, bar_limit),
        bars_html(data["china"], False, bar_limit),
        h_abroad, addr_abroad,
        h_domestic, addr_domestic,
        tail_note,
        esc(report_brand_tail()[0]),
        esc(report_brand_tail()[1]),
        esc(report_brand_tail()[2]),
        esc(datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )


# ---------------------------------------------------------------------
# PNG 缩略图（Pillow；失败不影响 HTML 产出）
# ---------------------------------------------------------------------
def render_png(meta, data, path):
    """推送用的完整 PNG：统计数字 + 全球/国内来源 + 内外部地址清单。
    柱状图数字置于柱内最右侧，高/中高/中用白字、中低/低用黑字，不加粗。"""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return None
    W, pad = 760, 28
    C_TEXT, C_SUB, C_LINE = "#1f2329", "#86909c", "#e5e6eb"
    C_TRACK, C_CARD = "#f0f1f3", "#f7f8fa"

    def font(sz, bold=False):
        for fp in ("C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
                   "C:/Windows/Fonts/msyh.ttc",
                   "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"):
            try:
                return ImageFont.truetype(fp, sz)
            except Exception:
                continue
        return ImageFont.load_default()

    f_title, f_sub, f_sec = font(26, True), font(13), font(16, True)
    f_name, f_seq, f_num = font(14), font(13), font(14)
    f_ip, f_meta = font(14, True), font(12)
    f_kl, f_kn = font(12), font(26, True)

    # FUNC-58/UI-124：日报柱状图与国外/国内地址清单统一 Top 20 闸门（HTML+PNG 同源，不做图像压缩）；
    # 周报/月报柱状图维持前 6、地址清单维持公开参数 top_n；画布高度按实际条目动态估算
    daily = meta["period"] == "daily"
    addr_limit = 20 if daily else top_n()
    bar_limit = 20 if daily else 6
    abroad = [a for a in data["addr"] if a.get("region") == "国外"]
    domestic = [a for a in data["addr"] if a.get("region") == "国内"]
    shown_abroad = abroad[:addr_limit]
    shown_domestic = domestic[:addr_limit]
    H = 1200 + 70 * (len(shown_abroad) + len(shown_domestic))
    img = Image.new("RGB", (W, H), "#ffffff")
    dr = ImageDraw.Draw(img)
    y = pad

    def section(title, right=""):
        nonlocal y
        dr.text((pad, y), title, fill=C_TEXT, font=f_sec)
        if right:
            tw = dr.textlength(right, font=f_sub)
            dr.text((W - pad - tw, y + 3), right, fill=C_SUB, font=f_sub)
        y += 34

    def bar_rows(rows, limit=6):
        nonlocal y
        rows, _ = cap_bar_rows(rows, limit)   # 与 HTML bars_html 同源截断
        mx = max([r["value"] for r in rows] or [1])
        bar_x = 118
        bar_w = W - pad - bar_x - 52
        for i, r in enumerate(rows):
            cy = y + i * 40
            unk = bool(r.get("unknown"))
            dr.text((pad, cy + 3), "%02d" % (i + 1),
                    fill=C_SUB if i > 2 else C_TEXT, font=f_seq)
            # FUNC-15/UI-09：来源不详名字红、柱灰、数字红，不参与暖色档
            dr.text((pad + 26, cy + 1), r["name"][:6],
                    fill="#f53f3f" if unk else C_TEXT, font=f_name)
            dr.rounded_rectangle([bar_x, cy + 3, bar_x + bar_w, cy + 21],
                                 radius=8, fill=C_TRACK)
            color = "#b0b4bb" if unk else freq_color(r["value"], mx)
            label = str(r["value"])
            tw = dr.textlength(label, font=f_num)
            bw = max(int(tw) + 20, int(bar_w * r["value"] / mx))
            dr.rounded_rectangle([bar_x, cy + 3, bar_x + bw, cy + 21],
                                 radius=8, fill=color)
            # 数字贴柱内最右侧（右边留 8px），字色按等级硬性指定、不加粗
            dr.text((bar_x + bw - tw - 8, cy + 3), label,
                    fill=("#f53f3f" if unk else num_color(r["value"], mx)), font=f_num)
        y += max(1, len(rows)) * 40 + 18

    def addr_block(title, rows):
        nonlocal y
        section(title)
        if not rows:
            dr.text((pad, y), "本周期无数据", fill=C_SUB, font=f_meta)
            y += 34
            return
        for a in rows:
            dr.rounded_rectangle([pad, y + 3, pad + 8, y + 11], radius=2,
                                 fill=a.get("color", "#FBE4CF"))
            dr.text((pad + 16, y), a["external_ip"], fill=C_TEXT, font=f_ip)
            right = "%d 次" % a["cnt"]
            rw = dr.textlength(right, font=f_meta)
            dr.text((W - pad - rw, y + 3), right, fill=C_SUB, font=f_meta)
            y += 22
            dr.text((pad + 12, y),
                    "内部 %s · 端口 %s · %s" %
                    (a["internal"], a["hit_ports"], a["location"])[:58],
                    fill=C_SUB, font=f_meta)
            y += 18
            dr.text((pad + 12, y), "最近 %s" % a["last"], fill=C_SUB, font=f_meta)
            y += 20
            dr.line([(pad, y), (W - pad, y)], fill=C_LINE, width=1)
            y += 10
        y += 12

    # 标题
    dr.text((pad, y), "安全态势%s · %s" % (PERIOD_CN[meta["period"]], meta["data_date"]),
            fill=C_TEXT, font=f_title); y += 38
    dr.text((pad, y), "统计区间 %s" % range_text(meta, "day"),
            fill=C_SUB, font=f_sub); y += 26
    dr.line([(pad, y), (W - pad, y)], fill=C_LINE, width=1); y += 14

    # 关键数字
    st = data["stats"]
    cards = [("外部地址", st["external_ips"]), ("国家/地区", st["countries"]),
             ("端口命中", st["port_hits"]), ("新增告警", st["alerts"]),
             ("未确认", st["unconfirmed"])]
    gap = 10
    cw = (W - pad * 2 - gap * 4) // 5
    for i, (k, v) in enumerate(cards):
        x = pad + i * (cw + gap)
        dr.rounded_rectangle([x, y, x + cw, y + 68], radius=10, fill=C_CARD)
        dr.text((x + 12, y + 10), k, fill=C_SUB, font=f_kl)
        dr.text((x + 12, y + 30), str(v), fill=C_TEXT, font=f_kn)
    y += 68 + 22

    # 全球 / 国内来源（日报各 Top 20；超限标注「显示前 20 / 共 N 条」）
    def bar_right(rows):
        return ("显示前 %d / 共 %d 条" % (bar_limit, len(rows))
                if len(rows) > bar_limit else "")
    section("全球访问来源（国家/地区 · 频次）", bar_right(data["country"]))
    bar_rows(data["country"], bar_limit)
    section("国内访问来源（省级 · 频次）", bar_right(data["china"]))
    bar_rows(data["china"], bar_limit)

    # 地址清单（日报各前 20；周报/月报各前 10，标题标注「显示前 N / 共 M 条」）
    def addr_title(label, rows):
        if addr_limit is not None and len(rows) > addr_limit:
            return "%s · 显示前 %d / 共 %d 条" % (label, addr_limit, len(rows))
        return "%s · %d 条" % (label, len(rows))

    addr_block(addr_title("外部来源地址清单（国外", abroad) + "）", shown_abroad)
    addr_block(addr_title("内部来源地址清单（国内", domestic) + "）", shown_domestic)

    # 页尾（与 HTML 精简口径一致）
    dr.line([(pad, y), (W - pad, y)], fill=C_LINE, width=1); y += 10
    foot_lines = [
        "口径说明：频次＝区间内连接记录数；",
        "颜色 5 档由浅到深＝低/中低/中/中高/高（最高恒为高），地址色块同档同色；",
    ]
    if addr_limit is not None:
        foot_lines.append("地址清单按命中次数各显示前 %d 条，其余详见系统明细；" % addr_limit)
    _cp, _sys, _dev = report_brand_tail()
    foot_lines.append("%s · 系统：%s · 设备：%s · 生成时间：%s" %
                      (_cp, _sys, _dev, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    for line in foot_lines:
        dr.text((pad, y), line, fill=C_SUB, font=f_sub)
        y += 20

    img = img.crop((0, 0, W, min(H, y + 12)))
    img.save(path)
    return path


# ---------------------------------------------------------------------
# 文字摘要（推送消息正文，Markdown）
# ---------------------------------------------------------------------
def summary_text(meta, data):
    st = data["stats"]
    lines = [
        "**安全态势%s · %s**" % (PERIOD_CN[meta["period"]], meta["data_date"]),
        "统计区间：%s" % range_text(meta, "minute"),
        "",
        "外部地址 %d ｜ 涉及国家/地区 %d ｜ 重点端口命中 %d ｜ 新增告警 %d ｜ 未确认 %d" %
        (st["external_ips"], st["countries"], st["port_hits"], st["alerts"], st["unconfirmed"]),
        "",
        "**全球来源 Top5**",
    ]
    for r in data["country"][:5]:
        lines.append("- %s：%d 次" % (r["name"], r["value"]))
    lines.append("")
    lines.append("**国内来源 Top5**")
    for r in data["china"][:5]:
        lines.append("- %s：%d 次" % (r["name"], r["value"]))
    lines.append("")
    lines.append("详细地址清单见完整报告。数据来源：防火墙实时日志；非黑名单、非拦截。")
    return "\n".join(lines)


# ---------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="安全态势报告生成器（只读）")
    ap.add_argument("--period", choices=("daily", "weekly", "monthly"), default="daily")
    ap.add_argument("--date", dest="anchor", help="锚点日 YYYY-MM-DD，默认昨天")
    ap.add_argument("--out", default=None)
    ap.add_argument("--mock", action="store_true", help="使用模拟数据（本地预览）")
    ap.add_argument("--no-png", action="store_true", help="不生成 PNG")
    args = ap.parse_args()

    anchor = args.anchor or (date.today() - timedelta(days=1)).isoformat()
    start, end = period_bounds(args.period, anchor)
    meta = {
        "period": args.period, "data_date": anchor,
        "start": start, "end": end,
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    out_dir = args.out or str(public_cfg().get("reports_dir") or "").strip() or OUT_DIR
    if not os.path.isabs(out_dir):
        out_dir = os.path.join(BASE, out_dir)
    prefix = re.sub(r"[^\w\u4e00-\u9fff-]", "", str(public_cfg().get("report_prefix") or ""))[:24]
    if args.mock:
        pa_rows, al_rows = mock_data(start, end)
    else:
        pa_rows, al_rows = read_db(start, end)

    data = aggregate(pa_rows, al_rows)
    data["stats"]["_mock"] = bool(args.mock)

    os.makedirs(out_dir, exist_ok=True)
    tag = "%s_%s" % (args.period, anchor)
    html_path = os.path.join(out_dir, "%s安全态势报告_%s.html" % (prefix, tag))
    json_path = os.path.join(out_dir, "%s报告数据_%s.json" % (prefix, tag))
    png_path = os.path.join(out_dir, "%s报告摘要_%s.png" % (prefix, tag))

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(render_html(meta, data))
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({
            "meta": meta, "stats": data["stats"], "country": data["country"],
            "china": data["china"], "addr": data["addr"], "alerts": data["alerts"],
            "lv": data["lv"], "summary": summary_text(meta, data),
            "files": {"html": html_path, "png": png_path},
        }, f, ensure_ascii=False, indent=2)
    if not args.no_png:
        render_png(meta, data, png_path)
    else:
        png_path = ""

    print("OK period=%s date=%s records=%d alerts=%d" %
          (args.period, anchor, len(pa_rows), len(al_rows)))
    print("HTML:", html_path)
    print("JSON:", json_path)
    if png_path:
        print("PNG :", png_path)
    print("SUMMARY:\n" + summary_text(meta, data))


if __name__ == "__main__":
    main()
