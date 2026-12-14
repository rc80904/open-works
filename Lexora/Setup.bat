@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [Lexora] 正在创建 Python 虚拟环境…
  where py.exe >nul 2>&1
  if not errorlevel 1 (
    py -3.11 -m venv .venv
  ) else (
    python -m venv .venv
  )
)
if not exist ".venv\Scripts\python.exe" (
  echo [Lexora] 需要 Python 3.11。请安装后双击 Start.bat。
  if not "%~1"=="/quiet" pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 launcher.py setup
if errorlevel 1 (
  if not "%~1"=="/quiet" pause
  exit /b 1
)
if not "%~1"=="/quiet" pause
exit /b 0

