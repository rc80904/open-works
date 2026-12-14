@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
call "%~dp0Setup.bat" /quiet
if errorlevel 1 (
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 launcher.py start %*
if errorlevel 1 pause

