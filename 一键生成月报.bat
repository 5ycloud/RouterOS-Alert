@echo off
chcp 65001 >nul
REM One-click MONTHLY report - no params, no commands needed.
REM Task Scheduler: just point to this file, no arguments to fill in.
call "%~dp0生成并推送报告.bat" monthly
