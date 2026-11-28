@echo off
title Necessity
cd /d "%~dp0"
if not exist "runtime\python\python.exe" (
  echo [1/2] First run: unpacking runtime.zip, about one minute...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath runtime.zip -DestinationPath runtime -Force"
)
if not exist "runtime\python\python.exe" (
  echo Unpack failed. Please send a screenshot of this window to Claude.
  pause
  exit /b 1
)
echo [2/2] Starting. The browser will open automatically. Close this window to quit.
"runtime\python\python.exe" "app\main.py"
if errorlevel 1 pause
