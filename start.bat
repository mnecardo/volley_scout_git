@echo off
cd /d "%~dp0"
echo ===================================================
echo    AVVIO VOLLEY SCOUT - MODALITA PORTATILE USB
echo ===================================================

if not exist .venv (
    echo Creazione ambiente virtuale locale (.venv)...
    python -m venv .venv
)

echo Attivazione ambiente virtuale...
call .venv\Scripts\activate.bat

echo Controllo e aggiornamento dipendenze...
python -m pip install --upgrade pip >nul 2>&1
if exist requirements.txt (
    python -m pip install -r requirements.txt >nul 2>&1
)

echo Apertura automatica del browser...
start http://127.0.0.1:5000

echo Avvio server Flask in corso...
python app.py
pause