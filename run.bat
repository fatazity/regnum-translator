@echo off
rem Launch the chat translator with the project venv.
rem No arguments means the GUI, so use pythonw and skip the console window;
rem --selftest and friends print to stdout, so those need python.exe.
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo venv not found. Create it first:
    echo.
    echo     py -m venv venv
    echo     venv\Scripts\python -m pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

if "%~1"=="" (
    start "" "venv\Scripts\pythonw.exe" regnum_translator.py
) else (
    "venv\Scripts\python.exe" regnum_translator.py %*
)
