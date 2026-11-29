@echo off
rem DocTranslator launcher. First start: shows requirements (docs\first_run.txt),
rem checks Python, installs packages. Later starts: opens the app directly.
setlocal
chcp 65001 >nul
title DocTranslator
cd /d "%~dp0"
set "FLAG=%~dp0.first_run_done"
set "FIRST="
if not exist "%FLAG%" set "FIRST=1"

if not defined FIRST goto checkpython
cls
type "docs\first_run.txt"
type "docs\msg_continue.txt"
pause >nul

:checkpython
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 3)" >nul 2>nul
if errorlevel 1 goto nopython

python -c "import sys, importlib.util as u; sys.exit(any(u.find_spec(m) is None for m in 'gradio pymupdf openai anthropic bs4 lxml PIL httpx'.split()))" >nul 2>nul
if not errorlevel 1 goto checklatex

type "docs\msg_installing.txt"
python -m pip install --upgrade -r requirements.txt
if errorlevel 1 goto installfail
type "docs\msg_ocr.txt"
python -m pip install -r requirements-optional.txt
if errorlevel 1 type "docs\msg_ocr_failed.txt"

:checklatex
if not defined FIRST goto run
where xelatex >nul 2>nul
if not errorlevel 1 goto firstdone
type "docs\no_miktex.txt"
type "docs\msg_start.txt"
pause >nul

:firstdone
echo done> "%FLAG%"
type "docs\msg_starting.txt"

:run
where pythonw >nul 2>nul
if errorlevel 1 goto runconsole
start "" pythonw app.py
goto started
:runconsole
start "DocTranslator" /min python app.py
:started
if defined FIRST ping -n 5 127.0.0.1 >nul
endlocal
exit /b 0

:nopython
type "docs\no_python.txt"
start "" https://www.python.org/downloads/
pause
endlocal
exit /b 1

:installfail
type "docs\msg_install_failed.txt"
pause
endlocal
exit /b 1
