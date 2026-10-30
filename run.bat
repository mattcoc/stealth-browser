@echo off
cd /d "%~dp0"
python -c "import PyQt6.QtWebEngineWidgets" 2>nul
if errorlevel 1 (
    echo Installing PyQt6 and Chromium WebEngine...
    pip install -r requirements.txt
)
start "" pythonw browser.py
