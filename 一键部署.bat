@echo off
chcp 65001 >nul
title Fornax - one-click install
echo ==================================================
echo    Fornax  one-click install / update
echo    No Python, no admin rights needed. Just wait.
echo ==================================================
echo.
set "PS1=%~dp0deploy.ps1"
if not exist "%PS1%" set "PS1=%TEMP%\Fornax_deploy.ps1"
if not exist "%~dp0deploy.ps1" powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/0000000042/Fornax/main/deploy.ps1' -OutFile '%TEMP%\Fornax_deploy.ps1'"
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"
echo.
pause
