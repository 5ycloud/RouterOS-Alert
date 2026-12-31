#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
安全态势报告推送模块（服务器直连，不依赖 WorkBuddy）
=====================================================================
运行环境：部署服务器（无 WorkBuddy、无需公网、无需开放入站端口）。
原理：服务器主动 HTTPS POST 到微信/企业微信官方接口，手机端接收。

支持的通道（在 report_push_config.json 配置，留空即跳过）：
  1) wecom_bot  : 企业微信群机器人 Webhook
                  - 只需一个 Webhook URL，最简单，群内每个成员（含微信）可收
                  - 支持 文字摘要 + PNG 图片（base64 直传，无需公网 URL）
  2) wecom_app  : 企业微信自建应用（corp_id/secret/agent_id/user_id）
                  - 可推送到指定成员；成员在企业微信/微信均可见
                  - 支持 文字摘要；图片需先上传临时素材（本版先发文字+摘要图链接说明）
  3) wxpusher   : WxPusher（个人微信，通过公众号服务号推送到个人微信）
                  - 只需 token + uid，支持文字/HTML；图片需公网 URL，本版发文字摘要
  4) serverchan : Server酱（个人微信，微信推送），只需 sendkey，发文字摘要

凭证为空时不发送任何消息，仅打印"通道未配置，跳过"，安全可重复运行。

用法：
  python report_sender.py --data reports/报告数据_daily_2026-12-17.json
  python report_sender.py --data <json> --only wecom_bot      # 只发某通道
  python report_sender.py --data <json> --dry-run             # 只打印不发送
=====================================================================
"""
import argparse
import base64
import hashlib
import json
import os
import sys
import urllib.request
import urllib.parse

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, "report_push_config.json")
STATE_FILE = os.path.join(BASE, "module_state.json")


def write_module_state(ok, status, output):
    """自动运行时也写 module_state.json，与后台手动触发共用同一份状态。"""
    try:
        from datetime import datetime
        st = {}
        if os.path.exists(STATE_FILE):
            with open(STATE_FILE, encoding="utf-8") as f:
                st = json.load(f)
        st["report"] = {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "ok": ok, "status": status, "output": output[-800:],
                        "source": "自动运行"}
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE_FILE)
    except Exception as e:
        print("写入模块状态失败：%s" % e)


def load_config(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        try:
            return json.load(f)
        except Exception:
            return {}


LOG_FILE = os.path.join(BASE, "报告推送_运行日志.txt")


def check_wecom_errcode(body):
    """企业微信返回 HTTP 200 但 errcode≠0 时也必须判定为失败，不再静默吞错。"""
    try:
        j = json.loads(body or "")
        code = j.get("errcode", 0)
        if code not in (0, None, "0"):
            return False, "errcode=%s errmsg=%s" % (code, j.get("errmsg", ""))
    except Exception:
        pass
    return True, ""


def append_run_log(line):
    """显式写入运行日志，失败行带「推送失败」标记，便于后台与人工核查。"""
    try:
        from datetime import datetime
        tag = "推送失败" if "失败：" in line else "推送完成"
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write("[%s] %s %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), tag, line))
    except Exception as e:
        print("写入运行日志失败：%s" % e)


def post_json(url, payload, timeout=15):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read().decode("utf-8", "ignore")


def post_form(url, fields, timeout=15):
    data = urllib.parse.urlencode(fields).encode("utf-8")
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read().decode("utf-8", "ignore")


# ---------------------------------------------------------------------
# 通道 1：企业微信群机器人（推荐，支持图片）
# ---------------------------------------------------------------------
def send_wecom_bot(cfg, summary, png_path):
    url = (cfg.get("wecom_bot") or {}).get("webhook", "").strip()
    if not url:
        return "跳过（未配置 webhook）"
    limit = int((cfg.get("wecom_bot") or {}).get("text_limit", 3800))
    text = summary[:limit]
    msg = {"msgtype": "markdown", "markdown": {"content": text}}
    st, body = post_json(url, msg)
    ok, err = check_wecom_errcode(body)
    out = "markdown:%s/%s" % (st, body[:120])
    if not ok:
        return "失败：企业微信摘要推送被拒（%s）" % err

    if (cfg.get("wecom_bot") or {}).get("send_image", True) and png_path and os.path.exists(png_path):
        with open(png_path, "rb") as f:
            raw = f.read()
        b64 = base64.b64encode(raw).decode("ascii")
        md5 = hashlib.md5(raw).hexdigest()
        st2, body2 = post_json(url, {
            "msgtype": "image", "image": {"base64": b64, "md5": md5}})
        ok2, err2 = check_wecom_errcode(body2)
        out += " | image:%s/%s" % (st2, body2[:120])
        if not ok2:
            out += " | 失败：企业微信图片推送被拒（%s；PNG %d 字节，超过 2MB 上限会被拒）" % (err2, len(raw))
    return out


# ---------------------------------------------------------------------
# 通道 2：企业微信自建应用（推送到成员，微信可收）
# ---------------------------------------------------------------------
def send_wecom_app(cfg, summary):
    c = cfg.get("wecom_app") or {}
    if not all(str(c.get(k, "")).strip() for k in ("corp_id", "secret", "agent_id", "user_id")):
        return "跳过（企业微信应用凭证不全）"
    token_url = "https://qyapi.weixin.qq.com/cgi-bin/gettoken?corpid=%s&corpsecret=%s" % (
        urllib.parse.quote(c["corp_id"]), urllib.parse.quote(c["secret"]))
    with urllib.request.urlopen(token_url, timeout=15) as r:
        tj = json.loads(r.read().decode("utf-8", "ignore"))
    token = tj.get("access_token")
    if not token:
        return "取 token 失败：%s" % str(tj)[:120]
    payload = {
        "touser": c["user_id"], "msgtype": "text",
        "agentid": int(c["agent_id"]),
        "text": {"content": summary[:2000]},
        "safe": 0,
    }
    st, body = post_json(
        "https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token=%s" % token, payload)
    return "%s/%s" % (st, body[:120])


# ---------------------------------------------------------------------
# 通道 3：WxPusher（个人微信）
# ---------------------------------------------------------------------
def send_wxpusher(cfg, summary):
    c = cfg.get("wxpusher") or {}
    token, uid = str(c.get("token", "")).strip(), str(c.get("uid", "")).strip()
    if not token or not uid:
        return "跳过（WxPusher token/uid 未配置）"
    st, body = post_json("https://wxpusher.zjiecode.com/api/send/message", {
        "appToken": token,
        "content": summary,
        "summary": summary.splitlines()[0][:100],
        "contentType": 1,
        "uids": [uid],
    })
    return "%s/%s" % (st, body[:120])


# ---------------------------------------------------------------------
# 通道 4：Server酱（个人微信）
# ---------------------------------------------------------------------
def send_serverchan(cfg, summary):
    c = cfg.get("serverchan") or {}
    key = str(c.get("sendkey", "")).strip()
    if not key:
        return "跳过（Server酱 sendkey 未配置）"
    title = summary.splitlines()[0]
    st, body = post_form("https://sctapi.ftqq.com/%s.send" % urllib.parse.quote(key), {
        "title": title[:100], "desp": summary,
    })
    return "%s/%s" % (st, body[:120])


CHANNELS = {
    "wecom_bot": ("企业微信群机器人", lambda c, s, p: send_wecom_bot(c, s, p)),
    "wecom_app": ("企业微信应用", lambda c, s, p: send_wecom_app(c, s)),
    "wxpusher": ("WxPusher 个人微信", lambda c, s, p: send_wxpusher(c, s)),
    "serverchan": ("Server酱 个人微信", lambda c, s, p: send_serverchan(c, s)),
}


def main():
    ap = argparse.ArgumentParser(description="安全态势报告推送（服务器直连）")
    ap.add_argument("--data", required=True, help="report_generator 输出的 JSON 路径")
    ap.add_argument("--config", default=CONFIG_PATH)
    ap.add_argument("--only", help="只发指定通道，逗号分隔")
    ap.add_argument("--dry-run", action="store_true", help="只打印，不实际发送")
    args = ap.parse_args()

    with open(args.data, encoding="utf-8") as f:
        d = json.load(f)
    summary = d.get("summary", "")
    png = (d.get("files") or {}).get("png", "")
    cfg = load_config(args.config)

    print("报告：%s · %s" % (d.get("meta", {}).get("period"), d.get("meta", {}).get("data_date")))
    print("摘要：\n%s\n" % summary)
    if args.dry_run:
        print("[dry-run] 未实际发送。")
        return

    only = set(x.strip() for x in args.only.split(",")) if args.only else None
    lines = []
    ok = True
    for key, (label, fn) in CHANNELS.items():
        if only and key not in only:
            continue
        try:
            res = fn(cfg, summary, png)
        except Exception as e:
            res = "失败：%s" % e
            ok = False
        if "失败：" in res:
            ok = False
        line = "[%s] %s" % (label, res)
        lines.append(line)
        print(line)
        append_run_log(line)
    out = "\n".join(lines)
    status = ("通道未配置，已跳过" if "跳过（未配置" in out else
              ("成功" if ok else "失败"))
    write_module_state(ok, status, out)


if __name__ == "__main__":
    main()
