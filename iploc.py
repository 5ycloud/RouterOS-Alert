#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
IP 归属地解析（FUNC-14 分级兜底版，2026-12-20；语言分流 2026-12-20）
- 主方案：本地 ip2region 离线库，5 段结构化解析（国家|省|市|运营商|ISO码）
- 备一/备二：省/市缺失时，多源在线补全（ip-api.com -> ipinfo.io），
             结果固化到本地增强库 iploc_enhance.json，同 IP 只补一次
- 语言分流（杜绝中英混合）：国内(CN)补全用中文（省份识别依赖中文省名），
             国外一律用英文（下钻城市级统一英文显示）；命中脏记录自动丢弃重解析
- 特殊方案：全部兜底失败 -> "来源不详"（诚实标记，不伪装坐标）
- 私网 IP：直接标记"内网地址"
零依赖运行；在线仅作增强，断网时主方案照常工作。
"""
import ipaddress, json, os, threading, time, urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
XDB_PATH = os.path.join(_HERE, "ip2region.xdb")
CACHE_FILE = os.path.join(_HERE, "iploc_cache.json")
ENHANCE_FILE = os.path.join(_HERE, "iploc_enhance.json")

# 解析失败（网络超时/限流）的 IP 不永久固化，TTL 后自动重试
FAIL_TTL = 3600
# 在线补全超时（秒）——短超时，避免首条命中长时间阻塞
ONLINE_TIMEOUT = 2
# "来源不详" 统一标签（特殊方案出口，准则十二）
UNKNOWN_LABEL = "来源不详"

_lock = threading.Lock()
_cache = {}
_failed_at = {}
_enhance = {}
_enhance_dirty = False


def _init_offline():
    """初始化离线库。优先级：
    1) 自带 xdbsearch.py（纯标准库，无需 pip）
    2) 已安装的 ip2region 新版 Ip2Region 接口
    3) 已安装的 ip2region 旧版 xdb 接口
    均无 / 文件缺失时返回 (None, None)，自动回退在线接口。"""
    if not os.path.exists(XDB_PATH):
        return None, None

    def _fmt(r):
        return " ".join(p for p in str(r).split("|") if p and p != "0")

    try:
        import xdbsearch
        obj = xdbsearch.XdbSearcher(XDB_PATH)

        # 返回原始管道串 `国家|省|市|运营商|ISO码`，供 parse_raw 结构化解析。
        # 旧版这里返回 _fmt 拼好的字符串，导致下游再按 | 切分失败、误判粒度缺失。
        def _self(ip):
            return str(obj.search(ip))

        return _self, "ip2region 离线库"
    except Exception:
        pass
    try:
        from ip2region import Ip2Region
        obj = Ip2Region(XDB_PATH)

        def _new(ip):
            r = obj.search(ip)
            if isinstance(r, dict):
                return "|".join(str(r.get(k, "")) for k in
                                ("country", "province", "city", "isp", "ISO"))
            return str(r)

        return _new, "ip2region 离线库"
    except Exception:
        pass
    try:
        from ip2region import xdb
        obj = xdb.newWithFileOnly(XDB_PATH)

        def _old(ip):
            return str(obj.searchByStr(ip))

        return _old, "ip2region 离线库"
    except Exception:
        pass
    return None, None


def _load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _load_cache():
    global _cache
    _cache = _load_json(CACHE_FILE, {})


def _save(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


def _load_enhance():
    global _enhance
    _enhance = _load_json(ENHANCE_FILE, {})


def _save_enhance():
    try:
        _save(ENHANCE_FILE, _enhance)
    except Exception:
        pass


def is_public(ip):
    try:
        a = ipaddress.ip_address(ip)
        return not (a.is_private or a.is_loopback or a.is_link_local or a.is_multicast)
    except ValueError:
        return False


def external_of(src_ip, dst_ip, own_public_ips=()):
    """返回"公网对本地重点端口访问"中的公网地址，即外部地址监控项。"""
    s, d = is_public(src_ip), is_public(dst_ip)
    if s:
        return src_ip
    if d and dst_ip in own_public_ips:
        return dst_ip
    return ""


def parse_raw(raw):
    """把 xdb 的 5 段 `国家|省|市|运营商|ISO码` 结构化。
    返回 {country, province, city, isp, iso, coarse}；coarse=省市是否缺失。"""
    parts = str(raw or "").split("|")
    parts += [""] * (5 - len(parts))
    country, province, city, isp, iso = parts[0], parts[1], parts[2], parts[3], parts[4]
    clean = lambda x: "" if x in ("0", "0.0.0.0", "N/A", "null", "None") else (x or "").strip()
    country, province, city, isp, iso = map(clean, (country, province, city, isp, iso))
    coarse = not province or not city
    return {"country": country, "province": province, "city": city,
            "isp": isp, "iso": iso.upper() if len(iso) == 2 else "", "coarse": coarse}


def _join_text(d):
    """结构化字段拼成归属地文本（保留国家+省+市+运营商+ISO 顺序，供下游 geodata 解析）。"""
    segs = [d.get("country", ""), d.get("province", ""), d.get("city", ""),
            d.get("isp", ""), d.get("iso", "")]
    return " ".join(s for s in segs if s)


def _online(ip, iso=""):
    """备一：ip-api.com。语言分流：国内(CN)用中文（省份识别依赖中文省名），
    国外用英文（下钻城市级统一英文，杜绝中英混合）。"""
    lang = "zh-CN" if iso == "CN" else "en"
    try:
        url = ("http://ip-api.com/json/%s?lang=%s&fields="
               "status,country,countryCode,regionName,city,isp" % (ip, lang))
        req = urllib.request.Request(url, headers={"User-Agent": "routeros-alert/1.0"})
        d = json.loads(urllib.request.urlopen(req, timeout=ONLINE_TIMEOUT).read().decode())
        if d.get("status") == "success":
            return {"country": d.get("country", ""), "province": d.get("regionName", ""),
                    "city": d.get("city", ""), "isp": d.get("isp", ""),
                    "iso": (d.get("countryCode") or "").upper(), "src": "ip-api"}
    except Exception:
        pass
    return None


def _online2(ip):
    """备二：ipinfo.io，独立来源；附赠经纬度。"""
    try:
        url = "https://ipinfo.io/%s/json" % ip
        req = urllib.request.Request(url, headers={"User-Agent": "routeros-alert/1.0"})
        d = json.loads(urllib.request.urlopen(req, timeout=ONLINE_TIMEOUT).read().decode())
        if d.get("country"):
            loc = (d.get("loc") or "").split(",")
            coord = None
            if len(loc) == 2:
                try:
                    coord = [float(loc[1]), float(loc[0])]  # 转 [lon, lat]
                except ValueError:
                    pass
            return {"country": d.get("country", ""), "province": d.get("region", ""),
                    "city": d.get("city", ""), "isp": (d.get("org") or "").split(" ", 1)[-1],
                    "iso": (d.get("country") or "").upper(), "coord": coord, "src": "ipinfo"}
    except Exception:
        pass
    return None


def _has_cjk(s):
    """文本是否含中文字符。"""
    return any("\u4e00" <= ch <= "\u9fff" for ch in (s or ""))


def normalize_location_text(loc):
    """FUNC-17：国外地址归一为纯英文；国内原样保留（含 CN 后缀）。

    规则（国内例外，不做一刀切）：
      - 末尾 ISO 码为空或 CN -> 原样返回（国内中文 / 内网 / 来源不详都不动）；
      - 已纯英文 -> 原样返回；
      - 国外且含中文 -> 用 ISO 码取权威英文国名替换中文国名，其余中文段
        剔除中文字符保留英文部分，输出「英文国名 省 市 ISP ISO」。
    纯文本处理，不触发任何在线查询，可直接用于历史脏数据展示兜底。
    """
    if not loc or loc in ("-", "未知", "内网地址", "本地出站/内网通信", UNKNOWN_LABEL):
        return loc
    toks = str(loc).split()
    if not toks:
        return loc
    last = toks[-1]
    iso = last.upper() if (len(last) == 2 and last.isalpha()) else ""
    if not iso or iso == "CN":
        return loc
    if not _has_cjk(loc):
        return loc
    try:
        import geodata
        en_country = geodata.ISO_COUNTRY.get(iso, "")
    except Exception:
        en_country = ""
    out = []
    for i, t in enumerate(toks):
        if _has_cjk(t):
            eng = "".join(ch for ch in t if not ("\u4e00" <= ch <= "\u9fff"))
            if eng:
                out.append(eng)
            elif en_country and i == 0:
                out.append(en_country)
        else:
            out.append(t)
    if en_country and (not out or out[0].lower() != en_country.lower()):
        out = [en_country] + out
    return " ".join(out) if out else loc


def _is_mixed(d):
    """中英混合脏数据判定：国外记录(ISO非CN)的省/市却是中文，
    来自旧版 lang=zh-CN 补全，会导致下钻城市名中英混合。"""
    iso = (d.get("iso") or "").upper()
    if not iso or iso == "CN":
        return False
    return _has_cjk(d.get("province")) or _has_cjk(d.get("city"))


def _do_enhance(ip, iso=""):
    """分级在线补全并固化：备一 ip-api -> 备二 ipinfo。成功写增强库，同类只补一次。
    国内只用中文源（省份识别依赖中文省名），国外统一英文源（避免中英混合）。"""
    sources = (lambda x: _online(x, iso),) if iso == "CN" else (lambda x: _online(x, iso), _online2)
    for fn in sources:
        d = fn(ip)
        if d and (d.get("province") or d.get("city") or d.get("iso")):
            if _is_mixed(d):
                continue
            with _lock:
                _enhance[ip] = d
                _enhance_dirty = True
            _save_enhance()
            return d
    return None


def _lookup_detail(ip):
    """返回 (结构化dict, label字符串)。三级兜底，全部失败返回来源不详。"""
    if not ip:
        return ({}, "-")
    if not is_public(ip):
        return ({}, "内网地址")

    with _lock:
        if ip in _enhance:
            d = dict(_enhance[ip])
            # 历史脏缓存（旧版中文补全的国外IP）自动丢弃，走下方重新解析为英文
            if not _is_mixed(d):
                return (d, _join_text(d))
            _enhance.pop(ip, None)
            _save_enhance()
        if time.time() - _failed_at.get(ip, 0) < FAIL_TTL:
            return ({}, UNKNOWN_LABEL)

    # 主方案：离线库结构化解析
    detail = None
    if _search is not None:
        try:
            raw = _search(ip)
            if raw:
                detail = parse_raw(raw)
        except Exception:
            pass

    # 备一/备二：离线粒度不足（省市缺失）或有缓存但需补全时，走增强
    if detail is None or detail.get("coarse"):
        enhanced = _do_enhance(ip, (detail or {}).get("iso", ""))
        if enhanced:
            merged = dict(detail or {})
            for k in ("country", "province", "city", "isp", "iso", "coord"):
                if enhanced.get(k) and not merged.get(k):
                    merged[k] = enhanced[k]
            merged["coarse"] = not (merged.get("province") and merged.get("city"))
            return (merged, _join_text(merged))

    if detail:
        # 离线有结果但已尽力补全仍缺省市：诚实标注，不伪装精确中心
        with _lock:
            _cache[ip] = _join_text(detail)
            try:
                _save(CACHE_FILE, _cache)
            except Exception:
                pass
        return (detail, _join_text(detail))

    # 特殊方案：全部失败
    with _lock:
        _failed_at[ip] = time.time()
    return ({}, UNKNOWN_LABEL)


def lookup(ip):
    """兼容旧接口：返回归属地文本字符串。新增分级兜底与结构化增强。
    FUNC-17：出口统一归一化，国外地址纯英文、国内原样（含 CN）。"""
    _, label = _lookup_detail(ip)
    return normalize_location_text(label)


def lookup_detail(ip):
    """新接口：返回结构化 dict（含 coord/province/city/iso/coarse）与标签。
    FUNC-17：label 出口归一化，dict 的省市保留原值供内部解析使用。"""
    d, label = _lookup_detail(ip)
    return d, normalize_location_text(label)


def enhance_count():
    with _lock:
        return len(_enhance)


def enhance_one(ip):
    """后台批量在线增强单条：已固化→cached；离线库已精确到省市→offline_ok；
    否则复用 _do_enhance 在线补全并固化到同一 iploc_enhance.json。"""
    if not ip or not is_public(ip):
        return "skip"
    with _lock:
        if ip in _enhance and not _is_mixed(_enhance[ip]):
            return "cached"
    detail = None
    if _search is not None:
        try:
            raw = _search(ip)
            if raw:
                detail = parse_raw(raw)
        except Exception:
            pass
    if detail and not detail.get("coarse"):
        return "offline_ok"
    d = _do_enhance(ip, (detail or {}).get("iso", ""))
    return "enhanced" if d else "failed"


def clear_enhance():
    """清空本地增强缓存（用户本地运行数据，不入仓、不回传）。"""
    global _enhance
    with _lock:
        _enhance = {}
    try:
        os.remove(ENHANCE_FILE)
    except Exception:
        pass


def mode():
    return (_mode_label or "在线接口") + " + 增强层(多源补全)"


_search, _mode_label = _init_offline()
_load_cache()
_load_enhance()
