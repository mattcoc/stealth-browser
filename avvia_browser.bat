@echo off
cd /d "%~dp0"
python -c "import PyQt6.QtWebEngineWidgets" 2>nul
if errorlevel 1 (
    echo Installazione di PyQt6 e Chromium WebEngine in corso...
    pip install -r requirements.txt
)
start "" pythonw browser.py
