@echo off
cd /d "%~dp0.."
python tools\make_package.py
echo.
pause
