@echo off
rem Double-click to install (first run) and start Spring on Windows.
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
if errorlevel 1 (
  echo.
  echo Spring could not start. Make sure Docker Desktop is installed and running.
)
pause
