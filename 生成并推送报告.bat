@echo off
chcp 65001 >nul
REM ============================================================
REM CORE entry for security report. Kept for existing scheduled tasks.
REM Optional param: daily / weekly / monthly (default daily).
REM New zero-param entries: yi-jian_ri-bao.bat / yi-jian_zhou-bao.bat / yi-jian-yue-bao.bat
REM Everything built in: no manual commands, no manual args, no manual cd.
REM Errors are appended to the run log txt file for review.
REM ============================================================
setlocal
cd /d "%~dp0"

set "LOG=报告推送_运行日志.txt"
set "PERIOD=%~1"
if "%PERIOD%"=="" set "PERIOD=daily"

echo [%date% %time%] === START period=%PERIOD% === >> "%LOG%"

REM ---- 1. check python ----
python --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python not found. Install Python 3 and tick "Add Python to PATH" during setup. >> "%LOG%"
  echo [ERROR] Python not installed. Details in 报告推送_运行日志.txt
  exit /b 1
)

REM ---- 2. check Pillow, auto-install if missing ----
python -c "import PIL" >nul 2>&1
if errorlevel 1 (
  echo [INFO] Pillow missing, installing automatically... >> "%LOG%"
  python -m pip install pillow >> "%LOG%" 2>&1
  python -c "import PIL" >nul 2>&1
  if errorlevel 1 (
    echo [ERROR] Auto-install Pillow failed. Check network / pip. >> "%LOG%"
    echo [ERROR] Pillow install failed. Details in 报告推送_运行日志.txt
    exit /b 1
  )
  echo [INFO] Pillow installed OK. >> "%LOG%"
)

REM ---- 3. check required files ----
if not exist "alerts.db" (
  echo [ERROR] alerts.db missing. Put the bat in the same folder as alerts.db. >> "%LOG%"
  exit /b 1
)
if not exist "report_generator.py" (
  echo [ERROR] report_generator.py missing. >> "%LOG%"
  exit /b 1
)
if not exist "report_sender.py" (
  echo [ERROR] report_sender.py missing. >> "%LOG%"
  exit /b 1
)
if not exist "geodata.py" (
  echo [ERROR] geodata.py missing. >> "%LOG%"
  exit /b 1
)
if not exist "report_push_config.json" (
  echo [ERROR] report_push_config.json missing. Copy it into this folder. >> "%LOG%"
  echo [ERROR] report_push_config.json missing. Details in 报告推送_运行日志.txt
  exit /b 1
)

REM ---- 4. warn if webhook empty (no push will happen) ----
for /f "delims=" %%W in ('powershell -NoProfile -Command "(Get-Content -Raw -Encoding UTF8 'report_push_config.json' | ConvertFrom-Json).wecom_bot.webhook"') do set "WEBHOOK=%%W"
if "%WEBHOOK%"=="" (
  echo [WARN] wecom_bot.webhook is empty - report generated but NOT pushed. >> "%LOG%"
)

REM ---- 5. compute anchor date ----
for /f "delims=" %%D in ('powershell -NoProfile -Command "$t=Get-Date; if('%PERIOD%' -eq 'daily'){$d=$t.AddDays(-1)} elseif('%PERIOD%' -eq 'weekly'){$d=$t.AddDays(-7)} else {$d=$t.AddMonths(-1)}; $d.ToString('yyyy-MM-dd')"') do set "ANCHOR=%%D"
echo [%date% %time%] Generating period=%PERIOD% anchor=%ANCHOR% >> "%LOG%"

REM ---- 6. generate report ----
python report_generator.py --period %PERIOD% --date %ANCHOR% >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ERROR] Report generation failed. >> "%LOG%"
  exit /b 1
)

REM ---- 7. locate data json ----
set "DATAJSON="
for /f "delims=" %%J in ('powershell -NoProfile -Command "Get-ChildItem -Path .\reports -Filter '报告数据_%PERIOD%_*.json' | Sort-Object LastWriteTime -Descending | Select-Object -First 1 -ExpandProperty FullName"') do set "DATAJSON=%%J"
if "%DATAJSON%"=="" (
  echo [ERROR] No report JSON found in .\reports >> "%LOG%"
  exit /b 1
)

REM ---- 8. push ----
python report_sender.py --data "%DATAJSON%" >> "%LOG%" 2>&1
if errorlevel 1 (
  echo [ERROR] Push failed. >> "%LOG%"
  exit /b 1
)

echo [%date% %time%] === DONE === >> "%LOG%"
endlocal
exit /b 0
