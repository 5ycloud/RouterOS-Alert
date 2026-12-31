# -*- coding: utf-8 -*-
"""开源版本一键打包（仅标准库）：产出绿色版 zip，并在检测到 Inno Setup 时编译 exe。"""
import os
import re
import sys
import glob
import shutil
import zipfile
import subprocess

BASE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(BASE, "dist")
def version_tag():
    try:
        return subprocess.check_output(
            ["git", "describe", "--tags", "--abbrev=0"], cwd=BASE,
            text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "V2.0.0"


ZIP_NAME = "routeros-alert-public_%s.zip" % version_tag()
EXE_NAME = "RouterOS-Alert-Public-Setup.exe"
PREFIX = "RouterOS-Alert-Public/"

EXCLUDE_DIRS = {".git", "backups", "dist", "__pycache__", "_pub_test", "_wiz_test"}
EXCLUDE_FILES = {".gitignore", "iploc_enhance.json", "安装器.iss",
                 "一键打包.bat", "package_public.py", "公版交付说明.md"}


def excluded(rel):
    parts = rel.replace("\\", "/").split("/")
    if any(p in EXCLUDE_DIRS for p in parts):
        return True
    fn = parts[-1]
    if fn in EXCLUDE_FILES:
        return True
    if fn.endswith((".pyc", ".db")) or ".bak_" in fn:
        return True
    return False


def collect():
    items = []
    for root, dirs, files in os.walk(BASE):
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
        for fn in sorted(files):
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, BASE)
            if not excluded(rel):
                items.append((full, rel.replace("\\", "/")))
    return items


def build_zip():
    os.makedirs(DIST, exist_ok=True)
    items = collect()
    out = os.path.join(DIST, ZIP_NAME)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for full, rel in items:
            z.write(full, PREFIX + rel)
    # 成品自查：零数据库、零真实 key、必需文件齐全
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        for must in ("server.py", "ip2region.xdb", "branding.json", "public_config.json",
                     "config.json", "首次安装配置.bat", "启动主服务.bat", "LICENSE",
                     "README.md", "requirements.txt", "THIRD_PARTY_NOTICES.md"):
            assert PREFIX + must in names, "缺失必需文件：" + must
        for n in names:
            assert not n.endswith(".db"), "包内不得含数据库：" + n
            assert ".bak_" not in n, "包内不得含备份：" + n
            if n.endswith((".json", ".py", ".md", ".iss", ".rsc", ".ps1", ".bat")):
                txt = z.read(n).decode("utf-8", "replace")
                assert not re.search(r"key=[0-9a-f]{8,}", txt, re.I), "包内发现真实 key：" + n
    print("[绿色版完成] %s（%d 个文件，%.1f MB）" % (out, len(items), os.path.getsize(out) / 1048576))
    return out


def find_iscc():
    p = shutil.which("ISCC")
    if p:
        return p
    for c in (r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
              r"C:\Program Files\Inno Setup 6\ISCC.exe",
              r"C:\Program Files (x86)\Inno Setup 5\ISCC.exe"):
        if os.path.isfile(c):
            return c
    # 尝试通过注册表定位
    try:
        import winreg
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for key in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1",
                        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1"):
                try:
                    with winreg.OpenKey(hive, key) as k:
                        loc, _ = winreg.QueryValueEx(k, "InstallLocation")
                        cand = os.path.join(loc, "ISCC.exe")
                        if os.path.isfile(cand):
                            return cand
                except OSError:
                    pass
    except ImportError:
        pass
    return None


def build_exe():
    iscc = find_iscc()
    if not iscc:
        print("[提示] 未检测到 Inno Setup 6，跳过 .exe 编译。")
        print("       请到 https://jrsoftware.org/isdl.php 安装 Inno Setup 6 后重新双击「一键打包.bat」。")
        return None
    r = subprocess.run([iscc, "/Q", os.path.join(BASE, "安装器.iss")], cwd=BASE)
    exe = os.path.join(DIST, EXE_NAME)
    if r.returncode == 0 and os.path.isfile(exe):
        print("[安装器完成] %s（%.1f MB）" % (exe, os.path.getsize(exe) / 1048576))
        return exe
    print("[错误] Inno Setup 编译失败，返回码 %d" % r.returncode)
    return None


def main():
    build_zip()
    build_exe()
    return 0


if __name__ == "__main__":
    sys.exit(main())
