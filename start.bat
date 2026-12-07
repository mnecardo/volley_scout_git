@echo off
cd /d "%~dp0"
echo ===================================================
echo    AVVIO VOLLEY SCOUT - MODALITA PORTATILE USB
echo ===================================================

if not exist .venv (
    echo Creazione ambiente virtuale locale (.venv)...
    python -m venv .venv
)

call .venv\Scripts\activate.bat
if exist requirements.txt python -m pip install -r requirements.txt

start "Volley Scout" http://127.0.0.1:5000
echo Avvio server Flask (app_plugin.py)...
python app_plugin.py
pause
