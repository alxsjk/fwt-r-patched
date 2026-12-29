@echo off
setlocal EnableExtensions EnableDelayedExpansion
title FWT Reborn - Client Patcher
cd /d "%~dp0"

echo ========================================================
echo   FWT Reborn - Offline Client Patcher Launcher
echo ========================================================
echo.

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.12 or newer was not found on your PATH.
    echo Please install Python 3.12+ from https://www.python.org/
    echo Make sure to check "Add Python to PATH" during installation.
    echo Note: the Microsoft Store "python" alias is not a real interpreter.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [*] Creating virtual environment (.venv)...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
    echo [*] Installing required dependencies...
    .venv\Scripts\python.exe -m pip install --upgrade pip
    if errorlevel 1 (
        echo [ERROR] Failed to upgrade pip in .venv.
        pause
        exit /b 1
    )
    .venv\Scripts\python.exe -m pip install -e ".[assets]"
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies into .venv.
        echo Delete the .venv folder and run this script again.
        pause
        exit /b 1
    )
)

echo [*] Starting FWT Reborn GUI...
start "" .venv\Scripts\python.exe fwt_patcher.py --gui
