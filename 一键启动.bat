@echo off
title Nana System Launcher
cd /d "%~dp0"

echo ==========================================
echo       Starting Nana System...
echo ==========================================

:: 1. Start Backend (Port 5050)
start "Backend_API" python server.py

:: 2. Wait 3 seconds
timeout /t 3 /nobreak >nul

:: 3. Start Frontend (Port 8000)
start "Web_Interface" python -m http.server 8000

echo.
echo ==========================================
echo       Success! Service is running.
echo ==========================================
echo.
echo Please open: http://localhost:8000
echo.
pause