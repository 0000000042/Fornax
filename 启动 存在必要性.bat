@echo off
setlocal
cd /d "%~dp0"
if exist "Fornax.exe" (
  "Fornax.exe" %*
  exit /b
)
if exist "..\runtime\python.exe" if exist "..\models\yolo11n.onnx" (
  set "FORNAX_MODEL_DIR=%~dp0..\models"
  "..\runtime\python.exe" "app\desktop.py" %*
  exit /b
)
set "EXE=%USERPROFILE%\DFY\Fornax\desktop\v1.2.0\Fornax.exe"
if not exist "%EXE%" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy.ps1" -NoLaunch
  if errorlevel 1 (
    pause
    exit /b 1
  )
)
"%EXE%" %*
exit /b %errorlevel%
