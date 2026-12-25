@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Public Edition - Build Zip and Installer
echo ============================================
echo    打包公版绿色版与安装器
echo ============================================
echo.

rem Check Python availability
python --version >nul 2>&1
if errorlevel 1 (
  echo [错误] 未检测到 Python，请先安装 Python 3.8 及以上。
  echo.
  pause
  exit /b 1
)

python package_public.py
echo.
pause
