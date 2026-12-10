@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if not errorlevel 1 (
    start "Foodie server" cmd /k py server.py
    goto open_site
)

where python >nul 2>nul
if not errorlevel 1 (
    start "Foodie server" cmd /k python server.py
    goto open_site
)

echo Python was not found. Install Python 3.10 or newer, then try again.
pause
exit /b 1

:open_site
timeout /t 2 /nobreak >nul
start "" "http://127.0.0.1:8000"
endlocal
