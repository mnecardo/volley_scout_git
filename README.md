# Volley Scout

## Avvio

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Aprire `http://localhost:5000`.

## Modalita
- SEMPLICE: punto (`#`) ed errore (`=`) per i fondamentali principali.
- COMPLETA: valutazioni `# + ! - =` per Serve, Reception, Set, Attack, Block e Dig.

## Importante
I numeri di maglia in `team.json` devono essere univoci. I numeri 13, 14, 16, 17, 18 e 19 presenti nel file consegnato sono placeholder per eliminare i duplicati della rosa fornita: sostituirli con i numeri reali.

## Salvataggio OVS
Il pulsante `Salva OVS` crea in `data/` un file `.ovs` testuale UTF-8 con metadati, rosa, formazione iniziale, stato corrente ed eventi.

Nota: questo e il formato OVS aperto del progetto Volley Scout. Non e una copia binaria nativa dei file interni di ovscout2; per interoperabilita completa con OpenVolley va aggiunto e validato l'export DVW.
