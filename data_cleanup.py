#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据自动清理（独立模块，不改动 server.py）
=====================================================================
用途：按保留天数清理 alerts.db 的业务表 + reports 目录的过期报告文件，
      清理后 VACUUM 回收磁盘空间（SQLite 删除后文件不会自动变小）。

安全设计：
  * 默认 dry-run：只统计"将要删除多少"，不真正删除。
  * 只有加 --apply 参数才会真的 DELETE / 删除文件。
  * 定时任务的 bat 默认带 --apply（保留期已配置好），手动排查可先跑 dry-run。

清理范围（保留天数从 data_cleanup_config.json 读取）：
  logs         全量 syslog，默认保留 90 天（空间大头）
  alerts       告警记录，默认保留 365 天（需支撑历史报表/追溯）
  port_access  重点端口访问，默认保留 365 天（报告数据源，保留更长）
  import_seen  导入去重标记，默认保留 90 天
  reports/     过期报告 HTML/PNG/JSON，默认保留 90 天

不动的表：ip_status（黑名单，用户手工维护）、audit_log（审计，长期保留）、
          users（用户库独立文件）。

时间口径：
  logs/alerts/import_seen 用 ts（Unix 时间戳）判断；
  port_access 只有 time 字符串，用 time < 截止日期（字典序即时间序）判断。

用法：
  python data_cleanup.py                    # dry-run，只看会删多少
  python data_cleanup.py --apply            # 真正清理
  python data_cleanup.py --apply --no-vacuum  # 清理但不 VACUUM（大库避免长时间锁）
=====================================================================
"""
import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "alerts.db")
REPORTS_DIR = os.path.join(BASE, "reports")
CONFIG_PATH = os.path.join(BASE, "data_cleanup_config.json")
STATE_FILE = os.path.join(BASE, "module_state.json")


def write_module_state(stats, n_db, n_rep):
    """真实清理时写 module_state.json，与后台手动触发共用同一份状态。"""
    try:
        st = {}
        if os.path.exists(STATE_FILE):
            with open(STATE_FILE, encoding="utf-8") as f:
                st = json.load(f)
        out = "\n".join(stats)
        st["cleanup"] = {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                         "ok": True, "status": "成功", "output": out[-800:],
                         "source": "自动运行"}
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE_FILE)
    except Exception as e:
        print("写入模块状态失败：%s" % e)

DEFAULT_CONFIG = {
    "keep_days": {
        "logs": 90,
        "alerts": 365,
        "port_access": 365,
        "import_seen": 90,
    },
    "reports_keep_days": 90,
    "vacuum": True,
}


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # 深拷贝默认值
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                user = json.load(f)
            if isinstance(user.get("keep_days"), dict):
                cfg["keep_days"].update(user["keep_days"])
            for k in ("reports_keep_days", "vacuum"):
                if k in user:
                    cfg[k] = user[k]
        except Exception as e:
            print("警告：配置文件读取失败，使用默认值：%s" % e)
    return cfg


def cutoff_epoch(days):
    """返回 N 天前的 Unix 时间戳（浮点），用于 ts 列比较。"""
    return (datetime.now() - timedelta(days=days)).timestamp()


def cutoff_str(days):
    """返回 N 天前的 'YYYY-MM-DD HH:MM:SS' 字符串，用于 time 列比较。"""
    return (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


def table_columns(con, table):
    return {row[1] for row in con.execute("PRAGMA table_info(%s)" % table)}


def clean_table(con, table, days, apply, stats):
    """按保留天数清理单表。返回 (删除条数, 口径)。"""
    cols = table_columns(con, table)
    if not cols:
        stats.append("%s: 表不存在，跳过" % table)
        return 0
    if "ts" in cols:
        col, cutoff = "ts", cutoff_epoch(days)
    elif "time" in cols:
        col, cutoff = "time", cutoff_str(days)
    else:
        stats.append("%s: 无 ts/time 列，跳过（不误删）" % table)
        return 0
    where = "%s < ?" % col
    if apply:
        cur = con.execute("DELETE FROM %s WHERE %s" % (table, where), (cutoff,))
        n = cur.rowcount
        stats.append("%s: 已删除 %d 条（%s < %s）" % (
            table, n, col, ("%.0f" % cutoff if col == "ts" else cutoff)))
    else:
        n = con.execute("SELECT COUNT(*) FROM %s WHERE %s" % (table, where), (cutoff,)).fetchone()[0]
        stats.append("%s: 将删除 %d 条（%s < %s）[dry-run]" % (
            table, n, col, ("%.0f" % cutoff if col == "ts" else cutoff)))
    return n


def clean_db(apply, cfg, stats):
    if not os.path.exists(DB_PATH):
        stats.append("数据库不存在：%s，跳过" % DB_PATH)
        return 0
    con = sqlite3.connect(DB_PATH, timeout=30)
    total = 0
    try:
        for table, days in cfg["keep_days"].items():
            total += clean_table(con, table, int(days), apply, stats)
        if apply:
            con.commit()
            if cfg.get("vacuum", True):
                try:
                    con.execute("VACUUM")
                    stats.append("VACUUM: 已回收空间")
                except Exception as e:
                    stats.append("VACUUM: 失败（不影响删除）：%s" % e)
    finally:
        con.close()
    return total


def clean_reports(apply, days, stats):
    """删除 reports 目录里 mtime 早于保留期的报告文件（html/png/json）。"""
    if not os.path.isdir(REPORTS_DIR):
        stats.append("reports 目录不存在，跳过")
        return 0
    import time
    cutoff = time.time() - int(days) * 86400
    exts = (".html", ".png", ".json")
    total = 0
    for name in os.listdir(REPORTS_DIR):
        p = os.path.join(REPORTS_DIR, name)
        if not os.path.isfile(p) or not name.lower().endswith(exts):
            continue
        if os.path.getmtime(p) < cutoff:
            total += 1
            if apply:
                try:
                    os.remove(p)
                except Exception as e:
                    stats.append("删除失败 %s：%s" % (name, e))
    stats.append("reports: %s %d 个过期文件（保留 %d 天）" % (
        "已删除" if apply else "将删除", total, days))
    return total


def main():
    ap = argparse.ArgumentParser(description="数据自动清理（默认 dry-run，--apply 才真删）")
    ap.add_argument("--apply", action="store_true", help="真正执行删除（默认只预览）")
    ap.add_argument("--no-vacuum", action="store_true", help="清理后不执行 VACUUM")
    ap.add_argument("--skip-reports", action="store_true", help="不清理 reports 目录")
    args = ap.parse_args()

    cfg = load_config()
    if args.no_vacuum:
        cfg["vacuum"] = False
    apply = args.apply

    print("=" * 60)
    print("模式：%s" % ("真实清理 --apply" if apply else "dry-run（只预览，不删除）"))
    print("数据库：%s" % DB_PATH)
    print("保留期：%s" % ", ".join("%s=%d天" % (k, v) for k, v in cfg["keep_days"].items()))
    print("=" * 60)

    stats = []
    n_db = clean_db(apply, cfg, stats)
    n_rep = 0 if args.skip_reports else clean_reports(apply, cfg["reports_keep_days"], stats)
    for line in stats:
        print("  " + line)
    print("-" * 60)
    print("合计：数据库 %d 条，报告文件 %d 个" % (n_db, n_rep))
    if not apply:
        print("提示：以上仅为预览。确认无误后加 --apply 真正执行。")
    else:
        write_module_state(stats, n_db, n_rep)
    print("完成时间：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


if __name__ == "__main__":
    main()
