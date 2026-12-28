@echo off
title Signal Radar Pro
cd /d "%~dp0"

set "PY="
where py >nul 2>&1 && set "PY=py"
if not defined PY (
  if exist "%LOCALAPPDATA%\Python\bin\python.exe" set "PY=%LOCALAPPDATA%\Python\bin\python.exe"
)
if not defined PY (
  where python >nul 2>&1 && set "PY=python"
)

if not defined PY (
  echo [ERROR] Python not found. Install Python 3.10+ from https://python.org
  pause
  exit /b 1
)

echo ========================================
echo   SIGNAL RADAR PRO  (LIVE REAL DATA)
echo ========================================
echo Using: %PY%
echo Checking core packages...
"%PY%" -c "import bleak, aiohttp" >nul 2>&1
if errorlevel 1 (
  echo Installing requirements...
  "%PY%" -m pip install -r requirements.txt
)

echo Starting server on http://127.0.0.1:8765 ...
"%PY%" ble_radar.py
pause
