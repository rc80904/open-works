@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Lexora iPhone
call "%~dp0Start.bat" --no-browser
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -X utf8 phone.py start
pause
