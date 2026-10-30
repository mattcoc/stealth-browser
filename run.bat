@echo off
setlocal
cd /d "%~dp0"

set "PYTHON_EXE=python"
set "PYTHONW_EXE=pythonw"

:: Check if default python already has PyQt6-WebEngine
%PYTHON_EXE% -c "import PyQt6.QtWebEngineWidgets" >nul 2>&1
if not errorlevel 1 goto :launch

:: Otherwise check Python 3.13 explicitly if installed
if exist "C:\Program Files\Python313\python.exe" (
    "C:\Program Files\Python313\python.exe" -c "import PyQt6.QtWebEngineWidgets" >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_EXE=C:\Program Files\Python313\python.exe"
        set "PYTHONW_EXE=C:\Program Files\Python313\pythonw.exe"
        goto :launch
    )
)

echo Installing required packages (PyQt6 and PyQt6-WebEngine)...
"%PYTHON_EXE%" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
    echo.
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

:launch
start "" "%PYTHONW_EXE%" "%~dp0browser.py"
