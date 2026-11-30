@echo off
setlocal
cd /d "%~dp0"
if exist "..\Fornax.bat" if exist "..\runtime\python.exe" (
  call "..\Fornax.bat" %*
  exit /b
)
if not exist "runtime\python\python.exe" goto prepare
if not exist "models\yolo11n.onnx" goto prepare
if not exist "models\clip_vitb32_visual_int8.onnx" goto prepare
goto run
:prepare
powershell -NoProfile -ExecutionPolicy Bypass -File "tools\prepare-cpu.ps1"
if errorlevel 1 (
  pause
  exit /b 1
)
:run
"runtime\python\python.exe" "app\main.py" %*
if errorlevel 1 (
  pause
  exit /b 1
)
