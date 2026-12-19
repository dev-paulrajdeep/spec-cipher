@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo SpecCipher needs the project virtual environment. See README.md for setup.
    exit /b 1
)
".venv\Scripts\python.exe" -m scripts.launch_local %*
if errorlevel 1 pause
