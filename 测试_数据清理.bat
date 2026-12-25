@echo off
chcp 65001 >nul
REM Manual test: shows how many rows WOULD be deleted (dry-run, no real delete).
REM Safe to double-click any time. Window kept open. No commands needed.
echo.
echo ============================================================
echo   Testing data cleanup in DRY-RUN mode - NOTHING is deleted.
echo   This shows how many rows would be removed.
echo ============================================================
echo.
python --version
echo.
python data_cleanup.py
echo.
echo ============================================================
echo   Dry-run finished. Nothing was deleted.
echo   To actually clean, the scheduled 每日数据清理.bat does it daily.
echo   Window kept open for reading.
echo ============================================================
pause
