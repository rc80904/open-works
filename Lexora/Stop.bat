@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [Lexora] 尚未安装。
  exit /b 0
)
".venv\Scripts\python.exe" -X utf8 launcher.py stop
if errorlevel 1 pause

