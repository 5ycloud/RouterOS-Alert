@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Public Edition - Start Main Service

rem Check Python availability
python --version >nul 2>&1
if errorlevel 1 (
  echo [错误] 未检测到 Python，请先安装 Python 3.8 及以上并勾选 Add Python to PATH。
  echo.
  pause
  exit /b 1
)

rem Start service in a separate window; stop it with the Stop bat
start "RouterOS Alert Public Service" cmd /k "chcp 65001 >nul && python -u server.py"
echo [完成] 主服务已在新窗口启动，详见该窗口输出。
echo.
pause
