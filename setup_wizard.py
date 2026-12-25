# -*- coding: utf-8 -*-
"""公版首次安装自检（仅 Python 标准库，零交互，双击 bat 运行）。

只做三件事：检查部署环境、展示部署目录与默认端口等信息、罗列前置条件。
不询问任何参数、不写任何配置、不创建或修改数据库；全部调参在后台 UI 完成。
"""
import os
import sys
import json
import socket

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(BASE, "config.json")


def line(char="=", n=64):
    print(char * n)


def port_free(port):
    s = socket.socket()
    try:
        s.bind(("0.0.0.0", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def load_cfg():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def check_env():
    line()
    print("公版首次安装配置 · 环境自检")
    line()
    ok = True
    py = sys.version.split()[0]
    print("  部署目录      : %s" % BASE)
    print("  Python        : %s" % py)
    if sys.version_info < (3, 8):
        print("  [错误] 需要 Python 3.8 及以上，请升级并勾选 Add Python to PATH")
        ok = False
    try:
        import PIL
        print("  Pillow        : %s（报告 PNG 生成必需）" % PIL.__version__)
    except ImportError:
        print("  [警告] 未安装 Pillow，报告 PNG 将静默跳过；执行 python -m pip install -r requirements.txt")
    xdb = os.path.join(BASE, "ip2region.xdb")
    has_xdb = os.path.isfile(xdb)
    print("  离线归属地库  : %s" % ("已就绪" if has_xdb else "缺失，请将 ip2region.xdb 放在本目录"))
    if not has_xdb:
        ok = False
    missing = [n for n in ("server.py", "branding.json", "public_config.json",
                           "report_push_config.json") if not os.path.isfile(os.path.join(BASE, n))]
    print("  核心文件      : %s" % ("已就绪" if not missing else "缺少 " + ", ".join(missing)))
    if missing:
        ok = False
    return ok


def show_info():
    cfg = load_cfg()
    sp = int(cfg.get("SYSLOG_PORT", 514))
    hp = int(cfg.get("HTTP_PORT", 18080))
    ports = cfg.get("WATCH_PORTS", [80, 443])
    print()
    line("-")
    print("默认部署信息")
    line("-")
    print("  部署目录      : %s" % BASE)
    print("  默认端口      : syslog UDP %d  |  Web 管理 TCP %d" % (sp, hp))
    print("  端口占用      : UDP %d %s  |  TCP %d %s" % (
        sp, "空闲" if port_free(sp) else "已占用（若服务已在运行可忽略）",
        hp, "空闲" if port_free(hp) else "已占用（若服务已在运行可忽略）"))
    print("  重点监听端口  : %s（后台可增删）" % (",".join(str(x) for x in ports) if ports else "全部端口"))
    print("  登录地址      : http://127.0.0.1:%d" % hp)
    print("  默认账号      : root / root（首次登录请在后台自行改密）")
    line("-")


def show_prereq():
    print("部署前置条件：")
    print("  1) Windows + Python 3.8+（安装时勾选 Add Python to PATH）")
    print("  2) Pillow：python -m pip install -r requirements.txt（报告 PNG 必需）")
    print("  3) ip2region.xdb 与本脚本同目录（离线归属地库，已随包）")
    print("  4) 防火墙放行 UDP 514（syslog）与 TCP 18080（Web 管理）")
    print("  5) 计划任务 / 防火墙规则自动配置需管理员权限")
    print()
    print("说明：设备、公网出口 IP（自动自检本机出口）、品牌 Logo、阈值、推送等")
    print("      全部在后台 UI 设置；联网后可在后台点一次「联网补全离线归属地库」。")
    line()


def main():
    ok = check_env()
    show_info()
    show_prereq()
    if ok:
        print("[OK] 环境就绪，正在启动主服务...")
        return 0
    print("[未通过] 请先补齐上方标注的缺失项后再启动服务。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
