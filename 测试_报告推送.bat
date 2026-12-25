@echo off
chcp 65001 >nul
REM Manual test entry: pick daily / weekly / monthly, then generate and push.
REM Double-click this file. No commands, no params needed. Window stays open.
setlocal
:MENU
cls
echo.
echo ============================================================
echo   Report push test - choose a period
echo ------------------------------------------------------------
echo    1  Daily report
echo    2  Weekly report
echo    3  Monthly report
echo    0  Exit
echo ============================================================
set "SEL="
set /p SEL=Enter 1 / 2 / 3 / 0 and press Enter: 
if "%SEL%"=="1" goto DAILY
if "%SEL%"=="2" goto WEEKLY
if "%SEL%"=="3" goto MONTHLY
if "%SEL%"=="0" goto END
echo.
echo   Invalid input. Please enter 1, 2, 3 or 0.
pause
goto MENU

:DAILY
echo.
echo   Testing DAILY report. Self-check + generate + push.
echo   Results also saved to the run log txt file.
call "%~dp0生成并推送报告.bat" daily
goto DONE

:WEEKLY
echo.
echo   Testing WEEKLY report. Self-check + generate + push.
echo   Results also saved to the run log txt file.
call "%~dp0生成并推送报告.bat" weekly
goto DONE

:MONTHLY
echo.
echo   Testing MONTHLY report. Self-check + generate + push.
echo   Results also saved to the run log txt file.
call "%~dp0生成并推送报告.bat" monthly
goto DONE

:DONE
echo.
echo ============================================================
echo   Test finished. If anything failed, read the [ERROR] lines above
echo   or open the run log txt file. Window kept open for reading.
echo ============================================================
pause
goto END

:END
endlocal
