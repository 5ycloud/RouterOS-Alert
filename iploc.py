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
import ipaddress, json, os, queue, re, threading, time, urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
XDB_PATH = os.path.join(_HERE, "ip2region.xdb")
CACHE_FILE = os.path.join(_HERE, "iploc_cache.json")
ENHANCE_FILE = os.path.join(_HERE, "iploc_enhance.json")
CLOUD_RANGES_FILE = os.path.join(_HERE, "cloud_ranges.json")

# 解析失败（网络超时/限流）的 IP 不永久固化，TTL 后自动重试
FAIL_TTL = 3600
# 在线补全超时（秒）——短超时，避免首条命中长时间阻塞
ONLINE_TIMEOUT = 2
# "来源不详" 统一标签（特殊方案出口，准则十二）
UNKNOWN_LABEL = "来源不详"

# 归属地入口安全闸门（FUNC-53）：阈值由 1:1 最佳态归属地列实测宽度反推
# 560px ≈ 86 个半角字符（13px 系统字体），取 96 字符等价留安全余量。
# 仅超阈值触发分级保留，正常长度一次 O(1) 快判原样直通、零解析开销。
LOCATION_GATE_CHARS = 96
LOCATION_GATE_SEG = 5

# 在线补全后台限速队列：移出请求同步链路，按源令牌桶限速避免免费源 429
ENHANCE_RATE_SEC = 0.4   # 兼容旧引用；实际限速由 _rate_wait 按源控制
RATE_CN_PER_MIN = 40
RATE_IPAPI_PER_MIN = 40
RATE_IPINFO_PER_MIN = 30
# 防联网验证死循环：每 IP 尝试上限 + 429/失败指数退避 + 队列容量上限
MAX_ATTEMPTS = 3
BACKOFF_BASE = 300       # 5 分钟起
BACKOFF_MAX = 3600
QUEUE_MAXSIZE = 2000
_enhance_q = queue.Queue(maxsize=QUEUE_MAXSIZE)
_enhance_queued = set()
_enhance_worker = None
_enhance_cb = None
_enhance_cb_lock = threading.Lock()
_web_state_lock = threading.Lock()
_rate_next = {}
_attempts = {}
_retry_at = {}
_abandoned = set()
_conflict_iso = {}


def _rate_wait(source, per_min):
    """按源令牌桶计算本次请求需等待秒数（后台线程睡眠，不阻塞请求线程）。"""
    interval = 60.0 / max(1, per_min)
    with _web_state_lock:
        now = time.monotonic()
        allowed = max(now, _rate_next.get(source, 0.0))
        _rate_next[source] = allowed + interval
        return max(0.0, allowed - now)


def _can_enqueue(ip):
    """防死循环闸门：已放弃 / 排队中 / 已固化 / 达尝试上限 / 退避期内，一律不再入队。"""
    with _web_state_lock:
        if ip in _abandoned or ip in _enhance_queued or ip in _enhance:
            return False
        if _attempts.get(ip, 0) >= MAX_ATTEMPTS:
            _abandoned.add(ip)
            return False
        if time.monotonic() < _retry_at.get(ip, 0.0):
            return False
    return True


def _mark_failure(ip):
    """失败指数退避（5m→10m→20m），达 MAX_ATTEMPTS 永久放弃在线验证。"""
    with _web_state_lock:
        n = _attempts.get(ip, 0) + 1
        _attempts[ip] = n
        delay = min(BACKOFF_MAX, BACKOFF_BASE * (2 ** (n - 1)))
        _retry_at[ip] = time.monotonic() + delay
        if n >= MAX_ATTEMPTS:
            _abandoned.add(ip)


def _mark_success(ip):
    with _web_state_lock:
        _attempts.pop(ip, None)
        _retry_at.pop(ip, None)
        _abandoned.discard(ip)
        _conflict_iso.pop(ip, None)

_lock = threading.Lock()
_cache = {}
_cache_dirty = False
_cache_saved_at = 0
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
    global _cache, _cache_dirty
    _cache = _load_json(CACHE_FILE, {})
    _cache_dirty = False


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
    return gate_location_text(" ".join(s for s in segs if s))


def gate_location_text(text, limit=LOCATION_GATE_CHARS, max_seg=LOCATION_GATE_SEG):
    """FUNC-53 入口安全闸门：仅文本长度超阈值时触发分级保留。
    正常长度一次 O(1) 长度快判原样直通（不切分、不正则、不重拼）。
    超长时保留国家/省/市与运营商前 2~5 层语义段，末位 ISO 两字码必须保留
    （geodata.is_domestic() 末位 ISO 优先，截断 ISO 会造成国内/国外归类错误）。"""
    if not text or len(text) <= limit:
        return text
    toks = str(text).split()
    iso = ""
    if len(toks) >= 2 and len(toks[-1]) == 2 and toks[-1].isalpha():
        iso = toks[-1].upper()
        body = " ".join(toks[:-1])
    else:
        body = str(text)
    parts = [p.strip() for p in re.split(r"[;,/]+", body) if p.strip()]
    keep = "; ".join(parts[:max_seg]) if parts else body
    if len(keep) > limit:
        keep = keep[:limit].rstrip(" ,;") + "…"
    return (keep + " " + iso).strip() if iso else keep


def _gate_isp(isp, limit=64, max_seg=LOCATION_GATE_SEG):
    """入库闸门：限制在线源 ISP/org 超长注册描述，保留前 2~5 层语义段。"""
    s = (isp or "").strip()
    if not s or len(s) <= limit:
        return s
    parts = [p.strip() for p in re.split(r"[;,/]+", s) if p.strip()]
    keep = "; ".join(parts[:max_seg]) if parts else s
    if len(keep) > limit:
        keep = keep[:limit].rstrip(" ,;") + "…"
    return keep


def _online(ip, iso=""):
    """备一：ip-api.com。语言分流：国内(CN/HK/MO/TW，港澳台属中国)用中文（省份识别依赖中文省名），
    国外用英文（下钻城市级统一英文，杜绝中英混合）。"""
    lang = "zh-CN" if iso in ("CN", "HK", "MO", "TW") else "en"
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
      - 末尾 ISO 码为空或 CN/HK/MO/TW -> 原样返回（港澳台属中国国内，文字保持原始归属地、不追加任何前缀）；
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
    if not iso or iso in ("CN", "HK", "MO", "TW"):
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
    """中英混合脏数据判定：国外英文国家名却配中文省/市（旧版 lang=zh-CN 残留）。
    中文源合法结果（中文国名与 ISO 对应国家一致，如「巴基斯坦 / 旁遮普省 / PK」）
    属结构化自洽，不判脏，避免刚纠错的归属被读取链路淘汰。"""
    iso = (d.get("iso") or "").upper()
    if not iso or iso in ("CN", "HK", "MO", "TW"):
        return False
    if not (_has_cjk(d.get("province")) or _has_cjk(d.get("city"))):
        return False
    country = d.get("country") or ""
    if _has_cjk(country):
        try:
            import geodata
            en = geodata.country_of(country)
            if en and en == geodata.ISO_COUNTRY.get(iso):
                return False
        except Exception:
            pass
    return True


def _is_suspect_enhance(d):
    """识别需重新双源验证的旧脏增强条目：中英混合，或无 ISO 的中文歧义串
    （如「泰国清迈」这类无国家码的连写文本，会造成归类失败）。"""
    if _is_mixed(d):
        return True
    if (d.get("iso") or "").strip():
        return False
    return any(_has_cjk(d.get(k)) for k in ("country", "province", "city"))


def _flush_cache(force=False):
    """离线缓存节流落盘：请求链路只标脏，不逐条全量写 JSON（避免 O(N²) 磁盘开销）。"""
    global _cache_dirty, _cache_saved_at
    if not _cache_dirty:
        return
    now = time.time()
    if not force and now - _cache_saved_at < 10:
        return
    with _lock:
        if not _cache_dirty:
            return
        snap = dict(_cache)
        _cache_dirty = False
    try:
        _save(CACHE_FILE, snap)
        _cache_saved_at = now
    except Exception:
        _cache_dirty = True


def _save_enhance_ip(ip, d):
    """固化单条在线结果到增强库（可用于纠错覆盖离线主方案的错误归属）。"""
    if not d:
        return None
    d = dict(d)
    # 入口安全闸门：仅超长 ISP/org 做分级保留，正常长度零改动
    d["isp"] = _gate_isp(d.get("isp") or "")
    with _lock:
        _enhance[ip] = d
        _enhance_dirty = True
        _failed_at.pop(ip, None)
    _save_enhance()
    _flush_cache(force=True)
    return d


def _do_enhance(ip, iso=""):
    """在线纠错与双源交叉验证（按源令牌桶限速）：
    - 国内 hint（CN/HK/MO/TW）先查中文源；若其 ISO 明确非中国且与 hint 冲突，
      说明离线把国外 IP 误标中国，中文源本身结构化自洽，直接纠错固化，
      不再死等 ipinfo 双源（避免免费源限流导致长期误标国内）；
    - 国外统一英文源，两独立源 ISO 一致才固化（允许覆盖离线错误归属），
      杜绝单源误判覆盖离线正确结果。"""
    hint = (iso or "").upper()
    if hint in ("CN", "HK", "MO", "TW"):
        time.sleep(_rate_wait("cn", RATE_CN_PER_MIN))
        zh = _online(ip, hint)
        zh_iso = ((zh or {}).get("iso") or "").upper()
        if zh and zh_iso:
            if zh_iso not in ("CN", "HK", "MO", "TW"):
                with _web_state_lock:
                    _conflict_iso[ip] = zh_iso
            return _save_enhance_ip(ip, zh)
    time.sleep(_rate_wait("ipapi", RATE_IPAPI_PER_MIN))
    a = _online(ip, "")
    time.sleep(_rate_wait("ipinfo", RATE_IPINFO_PER_MIN))
    b = _online2(ip)
    ia = ((a or {}).get("iso") or "").upper()
    ib = ((b or {}).get("iso") or "").upper()
    if a and b and ia and ia == ib:
        if hint in ("CN", "HK", "MO", "TW") and ia not in ("CN", "HK", "MO", "TW"):
            with _web_state_lock:
                _conflict_iso[ip] = ia
        d = dict(a)
        for k in ("province", "city", "isp", "coord"):
            if not d.get(k) and b.get(k):
                d[k] = b[k]
        return _save_enhance_ip(ip, d)
    return None


def set_enhance_callback(cb):
    """注册补全完成回调（server 注入 bump_version，触发快照自然刷新）。"""
    global _enhance_cb
    with _enhance_cb_lock:
        _enhance_cb = cb


def _enqueue_enhance(ip, iso=""):
    """把粒度不足的公网 IP 排入后台限速队列：非阻塞入队 + 容量上限 + 五道防循环闸门。"""
    if not ip or not _can_enqueue(ip):
        return
    with _web_state_lock:
        if ip in _enhance_queued or ip in _enhance:
            return
        _enhance_queued.add(ip)
    try:
        _enhance_q.put_nowait((ip, iso or ""))
    except queue.Full:
        with _web_state_lock:
            _enhance_queued.discard(ip)


_enhance_notify_at = 0


def _notify_enhanced():
    """后台补全成功后合并触发快照刷新（2 秒内只失效一次，防逐 IP 抖动）。"""
    global _enhance_notify_at
    now = time.time()
    if now - _enhance_notify_at < 2.0:
        return
    _enhance_notify_at = now
    with _enhance_cb_lock:
        cb = _enhance_cb
    if cb:
        try:
            cb()
        except Exception:
            pass


def _enhance_worker_loop():
    while True:
        ip, iso = _enhance_q.get()
        try:
            with _lock:
                already = ip in _enhance
            if not already:
                d = _do_enhance(ip, iso)
                if d:
                    _mark_success(ip)
                    _notify_enhanced()
                else:
                    _mark_failure(ip)
                    with _lock:
                        _failed_at[ip] = time.time()
        except Exception:
            pass
        finally:
            with _lock:
                _enhance_queued.discard(ip)
            _enhance_q.task_done()
            _flush_cache()
            time.sleep(ENHANCE_RATE_SEC)


def start_enhance_worker():
    """启动后台限速补全线程（daemon，仅一次）。"""
    global _enhance_worker
    if _enhance_worker is not None and _enhance_worker.is_alive():
        return
    _enhance_worker = threading.Thread(
        target=_enhance_worker_loop, name="iploc-enhance", daemon=True)
    _enhance_worker.start()


def _lookup_detail(ip):
    """返回 (结构化dict, label字符串)。准则十二分级兜底：
    ① 增强库（在线双源交叉验证后的纠错固化结果）；
    ② 主方案本地离线库（稳定无外部依赖，绝不被在线失败短路）；
    ③ 离线粒度不足时后台限速异步补全、绝不阻塞请求；
    ④ 仅离线也无结果才诚实返回「来源不详」，_failed_at 只作重试限流。"""
    if not ip:
        return ({}, "-")
    if not is_public(ip):
        return ({}, "内网地址")

    need_recheck = False
    with _lock:
        if ip in _enhance:
            d = dict(_enhance[ip])
            # 历史脏缓存（中英混合 / 无 ISO 中文歧义串）自动丢弃，走下方离线兜底并入队重验
            if not _is_suspect_enhance(d):
                return (d, _join_text(d))
            _enhance.pop(ip, None)
            _save_enhance()
            need_recheck = True
    if need_recheck:
        _enqueue_enhance(ip, "")

    # 主方案：本地离线库结构化解析（无论在线补全是否失败，始终兜底）
    detail = None
    if _search is not None:
        try:
            raw = _search(ip)
            if raw:
                detail = parse_raw(raw)
        except Exception:
            pass

    with _web_state_lock:
        conflict = _conflict_iso.get(ip, "")

    if detail:
        # 合规闸门：离线误标中国而在线源已证实非中国、纠错尚未固化时，
        # 禁止计为「国内」，宁可诚实标「来源不详」（准则十五合规红线）。
        if conflict and conflict not in ("CN", "HK", "MO", "TW") \
                and (detail.get("iso") or "").upper() in ("CN", "HK", "MO", "TW"):
            _enqueue_enhance(ip, "")
            return ({}, UNKNOWN_LABEL)
        # 离线粒度不足：按五道防循环闸门排入后台限速队列，不阻塞请求。
        if detail.get("coarse"):
            _enqueue_enhance(ip, detail.get("iso", ""))
        with _lock:
            _cache[ip] = _join_text(detail)
            _cache_dirty = True
        return (detail, _join_text(detail))

    # 特殊方案：离线也无结果才「来源不详」；入队受防循环闸门约束
    _enqueue_enhance(ip, "")
    return ({}, UNKNOWN_LABEL)


def lookup(ip):
    """兼容旧接口：返回归属地文本字符串。新增分级兜底与结构化增强。
    FUNC-17：出口统一归一化，国外地址纯英文、国内原样（含 CN）。"""
    _, label = _lookup_detail(ip)
    return gate_location_text(normalize_location_text(label))


def lookup_detail(ip):
    """新接口：返回结构化 dict（含 coord/province/city/iso/coarse）与标签。
    FUNC-17：label 出口归一化；FUNC-53：超长串入口闸门兜底。"""
    d, label = _lookup_detail(ip)
    return d, gate_location_text(normalize_location_text(label))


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
start_enhance_worker()


# ===== 云商静态段库（IPv4 only，本地匹配、零在线查询）=====
_cloud_by_octet = {}


def _init_cloud():
    """加载 cloud_ranges.json，按首字节分桶；仅接受 IPv4 CIDR。"""
    buckets = {}
    try:
        with open(CLOUD_RANGES_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        codes = data.get("codes") or {}
        entries = []
        for vendor, cidrs in (data.get("vendors") or {}).items():
            code = str(codes.get(vendor, "") or "")
            for cidr in (cidrs or []):
                try:
                    net = ipaddress.IPv4Network(cidr, strict=False)
                except ValueError:
                    continue
                ni, mi = int(net.network_address), int(net.netmask)
                entries.append((net.prefixlen, ni, mi, vendor, code))
        # 长前缀优先，避免重叠段被宽段抢先命中
        entries.sort(key=lambda x: -x[0])
        for _plen, ni, mi, vendor, code in entries:
            first, last = ni >> 24, (ni | (~mi & 0xFFFFFFFF)) >> 24
            for octet in range(first, last + 1):
                buckets.setdefault(octet, []).append((ni, mi, vendor, code))
    except Exception:
        buckets = {}
    return buckets


_cloud_by_octet = _init_cloud()


def cloud_of(ip):
    """返回 (云商名, ASCII 代码)；未命中或 IPv6 返回 ('', '')。仅本地静态段匹配。"""
    try:
        v = int(ipaddress.IPv4Address(ip))
    except ValueError:
        return "", ""
    for ni, mi, vendor, code in _cloud_by_octet.get(v >> 24, ()):
        if (v & mi) == ni:
            return vendor, code
    return "", ""
