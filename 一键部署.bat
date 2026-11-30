@echo off
chcp 65001 >nul
if exist "%~dp0app\main.py" if exist "%~dp0tools\prepare-cpu.ps1" (
  call "%~dp0启动 存在必要性.bat" %*
  exit /b
)
title Fornax - one-click install
echo ==================================================
echo    Fornax  one-click install / update
echo    No Python, no admin rights needed. Just wait.
echo ==================================================
echo.
set "PS1=%~dp0deploy.ps1"
if exist "%PS1%" goto run
set "PS1=%TEMP%\Fornax_deploy.ps1"
if exist "%PS1%" del /q "%PS1%"
echo Downloading installer script...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/0000000042/Fornax/releases/latest/download/deploy.ps1' -OutFile '%PS1%'"
if not exist "%PS1%" (
  echo.
  echo Download failed. Check your internet connection and run this file again.
  goto end
)
:run
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"
:end
echo.
pause
