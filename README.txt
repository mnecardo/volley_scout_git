VOLLEY SCOUT WEB

1. Personalizza team.json (rosa e formazione iniziale Z1-Z6).
2. Installa Python 3.10+ e Flask.

Windows PowerShell:
  py -m venv .venv
  .venv\Scripts\activate
  py -m pip install -r requirements.txt
  py app.py

Linux/macOS:
  python3 -m venv .venv
  source .venv/bin/activate
  python3 -m pip install -r requirements.txt
  python3 app.py

Apri: http://127.0.0.1:5000

SOSTITUZIONI
- Seleziona una zona del campo.
- Premi un giocatore in panchina.
- Il giocatore entrante occupa quella zona; l'uscente va in panchina.
- La sostituzione viene memorizzata nel report.
- Annulla ultimo ripristina anche le sostituzioni e le rotazioni.

Nota: team.json viene letto all'avvio. Dopo le modifiche, riavvia app.py.
