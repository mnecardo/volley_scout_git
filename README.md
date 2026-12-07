# Volley Scout

## Avvio Windows (USB)
Eseguire `start.bat`. Lo script avvia l'applicazione plugin (`app_plugin.py`) che usa la rosa configurata in `teams/<active_team>/team.json`.

## Avvio manuale
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app_plugin.py
```
Aprire `http://localhost:5000`.

## Nuova partita
Premere **Nuova partita**, completare i nomi delle squadre e verificare la rosa (almeno sei giocatori, numeri da 1 a 99 senza duplicati). Dopo la conferma della rosa si apre la configurazione della formazione: assegnare un giocatore distinto a ognuna delle sei zone e scegliere chi serve per primo. La partita parte solo dopo la conferma di formazione e servizio.

## Modalità scout
- **Semplice**: punto (`#`) ed errore (`=`) per i fondamentali principali.
- **Completa**: valutazioni `# + ! - =` per Serve, Reception, Set, Attack, Block e Dig.

I salvataggi vengono conservati nella cartella dati della squadra attiva.
