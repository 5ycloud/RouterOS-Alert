@echo off
chcp 65001 >nul
title 停止 RouterOS 日志监控主服务
echo ============================================
echo    停止 RouterOS 日志监控主服务
echo ============================================
echo.

rem Read configured HTTP port from config.json (no hardcoded port)
set "PORT="
for /f "usebackq tokens=1 delims=," %%a in (`powershell -NoProfile -Command "(Get-Content -Raw -Encoding UTF8 'config.json' | ConvertFrom-Json).HTTP_PORT"`) do set "PORT=%%a"
if not defined PORT set "PORT=18080"

set "PID="
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%PORT%" ^| findstr "LISTENING"') do set "PID=%%a"

if not defined PID (
  echo [提示] 未找到占用 %PORT% 端口的服务进程，可能已经停止。
  echo.
  pause
  exit /b
)

echo 找到服务进程 PID: %PID%
taskkill /PID %PID% /F /T >nul 2>&1
if errorlevel 1 (
  echo [错误] 终止失败，请右键本文件选"以管理员身份运行"。
) else (
  echo [成功] 主服务已终止。
)
echo.
pause
