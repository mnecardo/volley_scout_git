@echo off
cd /d "%~dp0"

set "ROOT_DIR=%~dp0"
set "PY_EXE=%ROOT_DIR%python_embed\python.exe"
set "APP_FILE=%ROOT_DIR%app_plugin.py"
set "WHEELS_DIR=%ROOT_DIR%wheels"
set "REQ_FILE=%ROOT_DIR%requirements.txt"

:: Mantiene la cartella radice del progetto nel PYTHONPATH per trovare core/ e plugins/
set "PYTHONPATH=%ROOT_DIR%"

echo ==================================================
echo    AVVIO VOLLEY SCOUT USB (PYTHON EMBEDDABLE)
echo ==================================================

if not exist "%PY_EXE%" (
    echo [ERRORE] Interprete portabile non trovato:
    echo          "%PY_EXE%"
    pause
    exit /b 1
)

if not exist "%APP_FILE%" (
    echo [ERRORE] File di avvio non trovato:
    echo          "%APP_FILE%"
    pause
    exit /b 1
)

:: Controlla se Flask e' presente; se manca, installa offline dalla cartella wheels\
"%PY_EXE%" -c "import flask" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Flask non trovato: avvio installazione offline da wheels\ ...
    if exist "%WHEELS_DIR%" (
        if exist "%REQ_FILE%" (
            "%PY_EXE%" -m pip install --no-index --find-links="%WHEELS_DIR%" -r "%REQ_FILE%"
        ) else (
            "%PY_EXE%" -m pip install --no-index --find-links="%WHEELS_DIR%" flask
        )
    ) else (
        echo [ERRORE] Cartella wheels\ non trovata in "%ROOT_DIR%".
        pause
        exit /b 1
    )
)

echo [INFO] Apertura browser su http://127.0.0.1:5000 ...
start "" "http://127.0.0.1:5000"

echo [INFO] Avvio server Flask in corso (chiudi questa finestra o premi CTRL+C per uscire)...
"%PY_EXE%" "%APP_FILE%"

pause