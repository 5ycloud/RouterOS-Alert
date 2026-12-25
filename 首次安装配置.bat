@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Public Edition - Setup Check and Start
echo ============================================
echo    公版首次安装配置 · 环境自检并启动
echo ============================================
echo.

rem Check Python availability
python --version >nul 2>&1
if errorlevel 1 (
  echo [错误] 未检测到 Python，请先安装 Python 3.8 及以上并勾选 Add Python to PATH。
  echo.
  pause
  exit /b 1
)

python setup_wizard.py
if errorlevel 1 (
  echo [未通过] 环境自检未通过，请先补齐上方标注的缺失项。
  echo.
  pause
  exit /b 1
)

rem Start main service directly after self-check passes
start "RouterOS Alert Public Service" cmd /k "chcp 65001 >nul && python -u server.py"
echo [完成] 主服务已在新窗口启动，详见该窗口的监听端口与登录地址。
echo        后续停止服务后如需重启，可双击「启动主服务.bat」。
echo.
pause
