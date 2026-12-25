@echo off
chcp 65001 >nul
REM ============================================================
REM Data auto-cleanup - Task Scheduler entry. No params needed.
REM Self-check: python / required files. Real cleanup with --apply.
REM Errors and results are appended to the run log txt file.
REM ============================================================
setlocal
cd /d "%~dp0"

set "LOG=数据清理_运行日志.txt"

echo [%date% %time%] === START cleanup === >> "%LOG%"

REM ---- 1. check python ----
python --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python not found. Install Python 3 and tick "Add Python to PATH". >> "%LOG%"
  exit /b 1
)

REM ---- 2. check required files ----
if not exist "data_cleanup.py" (
  echo [ERROR] data_cleanup.py missing. >> "%LOG%"
  exit /b 1
)
if not exist "data_cleanup_config.json" (
  echo [ERROR] data_cleanup_config.json missing. Copy it into this folder. >> "%LOG%"
  exit /b 1
)
if not exist "alerts.db" (
  echo [ERROR] alerts.db missing. >> "%LOG%"
  exit /b 1
)

REM ---- 3. run real cleanup ----
python data_cleanup.py --apply >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ERROR] Cleanup failed. >> "%LOG%"
  exit /b 1
)

echo [%date% %time%] === DONE === >> "%LOG%"
endlocal
exit /b 0
