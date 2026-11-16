from flask import Flask, render_template, request, jsonify
import json
import os
from datetime import datetime

app = Flask(__name__)
BASE = os.path.dirname(os.path.abspath(__file__))
TEAM_FILE = os.path.join(BASE, "team.json")
DATA_DIR = os.path.join(BASE, "data")

state = {
    "set": 1,
    "home": 0,
    "away": 0,
    "events": [],
    "set_scores": [],
    "court": {},
    "bench": [],
    "lineup_required": True,
    "serving": "away",
}


def load_team():
    with open(TEAM_FILE, encoding="utf-8") as f:
        return json.load(f)


def save_team(team):
    validate_team(team)
    with open(TEAM_FILE, "w", encoding="utf-8") as f:
        json.dump(team, f, ensure_ascii=False, indent=2)


def validate_team(team):
    numbers = [int(p["number"]) for p in team["players"]]
    duplicates = sorted({n for n in numbers if numbers.count(n) > 1})
    if duplicates:
        raise ValueError(f"Numeri di maglia duplicati in team.json: {duplicates}")
    if len(team.get("starting_lineup", {})) != 6:
        raise ValueError("starting_lineup deve contenere esattamente 6 zone")


def rebuild_bench():
    players = load_team()["players"]
    on_court = {int(p["number"]) for p in state["court"].values()}
    state["bench"] = [p for p in players if int(p["number"]) not in on_court]


def reset_lineup():
    team = load_team()
    validate_team(team)
    by_number = {int(p["number"]): p for p in team["players"]}
    state["court"] = {
        zone: by_number[int(number)]
        for zone, number in team["starting_lineup"].items()
    }
    rebuild_bench()


reset_lineup()


@app.get("/")
def index():
    return render_template("index.html", team=load_team())


@app.get("/api/state")
def get_state():
    return jsonify(state)


@app.post("/api/action")
def action():
    d = request.json or {}
    zone = d["zone"]
    player = state["court"][zone]
    mode = d.get("mode", "simple")
    skill = d["skill"]
    evaluation = d["evaluation"]

    before = [state["home"], state["away"]]
    before_serving = state.get("serving", "away")
    rotated = False
    before_court = None

    point_skills = {"Serve", "Attack", "Block"}

    if mode == "simple":
        if evaluation == "#":
            state["home"] += 1
            if state.get("serving", "away") == "away":
                before_court = {z: p.copy() for z, p in state["court"].items()}
                state["court"] = {
                    "Z1": before_court["Z2"],
                    "Z2": before_court["Z3"],
                    "Z3": before_court["Z4"],
                    "Z4": before_court["Z5"],
                    "Z5": before_court["Z6"],
                    "Z6": before_court["Z1"],
                }
                state["serving"] = "home"
                rotated = True
                rebuild_bench()
        elif evaluation == "=":
            state["away"] += 1
            state["serving"] = "away"
    else:
        if evaluation == "#" and skill in point_skills:
            state["home"] += 1
            if state.get("serving", "away") == "away":
                before_court = {z: p.copy() for z, p in state["court"].items()}
                state["court"] = {
                    "Z1": before_court["Z2"],
                    "Z2": before_court["Z3"],
                    "Z3": before_court["Z4"],
                    "Z4": before_court["Z5"],
                    "Z5": before_court["Z6"],
                    "Z6": before_court["Z1"],
                }
                state["serving"] = "home"
                rotated = True
                rebuild_bench()
        elif evaluation == "=" and skill in point_skills:
            state["away"] += 1
            state["serving"] = "away"

    state["events"].append({
        "before": before,
        "before_serving": before_serving,
        "before_court": before_court,
        "set": state["set"],
        "kind": "player",
        "zone": zone,
        "player": player.copy(),
        "mode": mode,
        "skill": skill,
        "evaluation": evaluation,
        "rotated": rotated,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    })
    return jsonify(state)

@app.post("/api/opponent")
def opponent():
    d = request.json or {}

    event_type = d["type"]

    before = [
        state["home"],
        state["away"]
    ]

    before_serving = state["serving"]

    before_court = None
    rotated = False

    if event_type == "point":
        # Punto avversari
        state["away"] += 1

        # Qualunque fosse la situazione precedente,
        # dopo il punto il servizio passa agli avversari.
        state["serving"] = "away"

        label = "Punto avversari"

    elif event_type == "error":
        # Errore avversari = punto nostro
        state["home"] += 1

        label = "Errore avversari"

        # Se stavano servendo gli avversari,
        # conquistiamo il servizio e dobbiamo ruotare.
        if before_serving == "away":
            before_court = {
                z: p.copy()
                for z, p in state["court"].items()
            }

            state["court"] = {
                "Z1": before_court["Z2"],
                "Z2": before_court["Z3"],
                "Z3": before_court["Z4"],
                "Z4": before_court["Z5"],
                "Z5": before_court["Z6"],
                "Z6": before_court["Z1"],
            }

            state["serving"] = "home"
            rotated = True

            rebuild_bench()

        else:
            # Stavamo già servendo noi.
            # Manteniamo il servizio senza ruotare.
            state["serving"] = "home"

    state["events"].append({
        "set": state["set"],
        "kind": "opponent",
        "type": event_type,
        "label": label,
        "before": before,
        "before_serving": before_serving,
        "before_court": before_court,
        "rotated": rotated,
        "serving_after": state["serving"],
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    })

    return jsonify(state)



@app.post("/api/rotate")
def rotate():
    before = {z: p.copy() for z, p in state["court"].items()}
    state["court"] = {
        "Z1": before["Z2"],
        "Z2": before["Z3"],
        "Z3": before["Z4"],
        "Z4": before["Z5"],
        "Z5": before["Z6"],
        "Z6": before["Z1"],
    }
    state["events"].append({
        "set": state["set"],
        "kind": "rotation",
        "before_court": before,
    })
    rebuild_bench()
    return jsonify(state)


@app.post("/api/substitution")
def substitution():
    d = request.json or {}
    zone = d["zone"]
    bench_number = int(d["bench_number"])
    team = load_team()
    incoming = next(
        (p for p in team["players"] if int(p["number"]) == bench_number),
        None,
    )
    if incoming is None:
        return jsonify({"error": "Giocatore non trovato nella rosa"}), 400

    on_court = {int(p["number"]) for p in state["court"].values()}
    if bench_number in on_court:
        return jsonify({"error": "Il giocatore e gia in campo"}), 400

    before_court = {z: p.copy() for z, p in state["court"].items()}
    before_bench = [p.copy() for p in state["bench"]]
    outgoing = state["court"][zone].copy()
    state["court"][zone] = incoming.copy()
    rebuild_bench()
    state["events"].append({
        "set": state["set"],
        "kind": "substitution",
        "zone": zone,
        "in": incoming.copy(),
        "out": outgoing,
        "before_court": before_court,
        "before_bench": before_bench,
    })
    return jsonify(state)


@app.post("/api/undo")
def undo():
    if not state["events"]:
        return jsonify(state)
    e = state["events"].pop()
    if "before" in e:
        state["home"], state["away"] = e["before"]
    if "before_serving" in e:
        state["serving"] = e["before_serving"]
    if e.get("kind") == "player" and e.get("rotated") and e.get("before_court"):
        state["court"] = e["before_court"]
        rebuild_bench()
    if e["kind"] == "rotation":
        state["court"] = e["before_court"]
        rebuild_bench()
    elif e["kind"] == "substitution":
        state["court"] = e["before_court"]
        state["bench"] = e["before_bench"]
    elif e["kind"] == "set_lineup":
        state["court"] = e["before_court"]
        rebuild_bench()
    return jsonify(state)


@app.post("/api/close-set")
def close_set():
    state["set_scores"].append([state["home"], state["away"]])
    state["set"] += 1
    state["home"] = 0
    state["away"] = 0
    state["lineup_required"] = True
    state["serving"] = "away"
    return jsonify(state)


@app.post("/api/set-lineup")
def set_lineup():
    d = request.json or {}
    lineup = d.get("lineup", {})
    serving = d.get("serving")
    required = {"Z1", "Z2", "Z3", "Z4", "Z5", "Z6"}

    if serving not in {"home", "away"}:
        return jsonify({"error": "Seleziona chi batte all'inizio del set"}), 400
    if set(lineup) != required:
        return jsonify({"error": "Seleziona un giocatore per tutte le 6 posizioni"}), 400

    try:
        numbers = [int(lineup[z]) for z in sorted(required)]
    except (TypeError, ValueError):
        return jsonify({"error": "Formazione non valida"}), 400

    if len(set(numbers)) != 6:
        return jsonify({"error": "Lo stesso giocatore non puo occupare due posizioni"}), 400

    team = load_team()
    by_number = {int(p["number"]): p for p in team["players"]}
    if any(n not in by_number for n in numbers):
        return jsonify({"error": "Uno o piu giocatori non appartengono alla rosa"}), 400

    before_court = {z: p.copy() for z, p in state["court"].items()}
    state["court"] = {z: by_number[int(lineup[z])].copy() for z in required}
    rebuild_bench()
    state["serving"] = serving
    state["lineup_required"] = False
    state["events"].append({
        "set": state["set"],
        "kind": "set_lineup",
        "serving": serving,
        "lineup": {z: state["court"][z].copy() for z in sorted(required)},
        "before_court": before_court,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    })
    return jsonify(state)


@app.post("/api/new-match")
def new_match():
    d = request.json or {}
    team_name = str(d.get("team_name", "Mia Squadra")).strip() or "Mia Squadra"
    players = d.get("players", [])

    if len(players) < 6:
        return jsonify({"error": "Inserisci almeno 6 giocatori nella rosa"}), 400

    normalized = []
    numbers = set()
    for raw in players:
        try:
            number = int(raw.get("number"))
        except (TypeError, ValueError):
            return jsonify({"error": "Ogni giocatore deve avere un numero di maglia valido"}), 400
        name = str(raw.get("name", "")).strip()
        role = str(raw.get("role", "")).strip()
        if not name:
            return jsonify({"error": f"Nome mancante per il giocatore #{number}"}), 400
        if number in numbers:
            return jsonify({"error": f"Numero di maglia duplicato: #{number}"}), 400
        numbers.add(number)
        normalized.append({"number": number, "name": name, "role": role})

    # La prima formazione e solo un prefill tecnico: l'utente la confermera col drag & drop.
    first_six = normalized[:6]
    zones = ["Z4", "Z3", "Z2", "Z5", "Z6", "Z1"]
    team = {
        "team_name": team_name,
        "players": normalized,
        "starting_lineup": {z: p["number"] for z, p in zip(zones, first_six)},
    }
    save_team(team)

    state.update({
        "set": 1,
        "home": 0,
        "away": 0,
        "events": [],
        "set_scores": [],
        "lineup_required": True,
        "serving": "away",
    })
    reset_lineup()
    return jsonify(state)


@app.post("/api/reset")
def reset_game():
    state.update({"set": 1, "home": 0, "away": 0, "events": [], "set_scores": [], "lineup_required": True, "serving": "away"})
    reset_lineup()
    return jsonify(state)


@app.get("/report")
def report():
    stats = {}
    for e in state["events"]:
        if e.get("kind") != "player":
            continue
        p = e["player"]
        key = f"#{p['number']} {p['name']}"
        stats.setdefault(key, {})
        skill = e["skill"]
        stats[key].setdefault(skill, {"#": 0, "+": 0, "!": 0, "-": 0, "=": 0})
        stats[key][skill][e["evaluation"]] += 1
    return render_template("report.html", state=state, stats=stats, team=load_team())


@app.post("/api/save")
def save():
    os.makedirs(DATA_DIR, exist_ok=True)
    name = datetime.now().strftime("partita_%Y%m%d_%H%M%S.json")
    with open(os.path.join(DATA_DIR, name), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    return jsonify({"file": name})


@app.post("/api/save-ovs")
def save_ovs():
    os.makedirs(DATA_DIR, exist_ok=True)
    team = load_team()
    created_at = datetime.now().isoformat(timespec="seconds")
    name = datetime.now().strftime("partita_%Y%m%d_%H%M%S.ovs")

    ovs = {
        "file_format": "volley-scout-ovs",
        "file_format_version": "1.0",
        "generator": {
            "name": "Volley Scout",
            "version": "1.1",
            "created_at": created_at
        },
        "match": {
            "home_team": team.get("team_name", "Mia Squadra"),
            "visiting_team": "Avversari",
            "current_set": state["set"],
            "current_score": {
                "home": state["home"],
                "visiting": state["away"]
            },
            "set_scores": state["set_scores"]
        },
        "roster": team["players"],
        "starting_lineup": team["starting_lineup"],
        "current_state": {
            "court": state["court"],
            "bench": state["bench"]
        },
        "plays": state["events"]
    }

    path = os.path.join(DATA_DIR, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(ovs, f, ensure_ascii=False, indent=2)

    return jsonify({"file": name, "format": "OVS"})
    
@app.post("/api/player-note")
def player_note():
    d = request.json or {}
    player_number = int(d["number"])
    note_text = d.get("note", "").strip()
    
    if not note_text:
        return jsonify(state)
        
    new_note = {
        "text": note_text,
        "set": state["set"],
        "timestamp": datetime.now().isoformat(timespec="minutes")
    }
    
    # Aggiorna nello stato corrente (court)
    for zone, p in state["court"].items():
        if int(p["number"]) == player_number:
            if "notes" not in p:
                p["notes"] = []
            p["notes"].append(new_note)
            
    # Aggiorna nello stato corrente (bench)
    for p in state["bench"]:
        if int(p["number"]) == player_number:
            if "notes" not in p:
                p["notes"] = []
            p["notes"].append(new_note)
            
    # Aggiorna anche nel team.json di riferimento
    team = load_team()
    for p in team["players"]:
        if int(p["number"]) == player_number:
            if "notes" not in p:
                p["notes"] = []
            p["notes"].append(new_note)
    save_team(team)
    
    return jsonify(state)
 
@app.post("/api/close-match")
def close_match():
    os.makedirs(DATA_DIR, exist_ok=True)
    name = datetime.now().strftime("match_concluso_%Y%m%d_%H%M%S.ovs.json")
    path = os.path.join(DATA_DIR, name)
    
    team = load_team()
    ovs_data = {
        "file_format": "volley-scout-ovs",
        "file_format_version": "1.0",
        "generator": {"name": "Volley Scout", "version": "1.1", "created_at": datetime.now().isoformat(timespec="seconds")},
        "match": {
            "home_team": team.get("team_name", "Mia Squadra"),
            "visiting_team": "Avversari",
            "current_set": state["set"],
            "current_score": {"home": state["home"], "visiting": state["away"]},
            "set_scores": state["set_scores"],
            "status": "conclusa"
        },
        "roster": team["players"],
        "plays": state["events"],
    }
    
    with open(path, "w", encoding="utf-8") as f:
        json.dump(ovs_data, f, ensure_ascii=False, indent=2)
        
    state["match_closed"] = True
    return jsonify({"message": "Partita chiusa con successo", "file": name, "state": state})
    
@app.post("/api/load-match")
def load_match():
    global state
    d = request.json or {}
    
    # Supporto per il formato OVS o JSON standard
    if d.get("file_format") == "volley-scout-ovs":
        match_info = d.get("match", {})
        current_state = d.get("current_state", {})
        
        # Se il file OVS contiene lo stato corrente della corte
        if current_state and "court" in current_state:
            state = {
                "set": match_info.get("current_set", 1),
                "home": match_info.get("current_score", {}).get("home", 0),
                "away": match_info.get("current_score", {}).get("visiting", 0),
                "events": d.get("plays", []),
                "set_scores": match_info.get("set_scores", []),
                "court": current_state.get("court", {}),
                "bench": current_state.get("bench", {}),
                "lineup_required": False,
                "serving": "home"
            }
        else:
            # Fallback se l'OVS contiene roster e giocate ma non lo stato campo
            team_data = load_team()
            players = d.get("roster", team_data["players"])
            by_num = {int(p["number"]): p for p in players}
            starting = d.get("starting_lineup", team_data.get("starting_lineup", {}))
            
            court = {z: by_num[int(num)] for z, num in starting.items() if int(num) in by_num}
            on_court_nums = {int(p["number"]) for p in court.values()}
            bench = [p for p in players if int(p["number"]) not in on_court_nums]
            
            state = {
                "set": match_info.get("current_set", 1),
                "home": match_info.get("current_score", {}).get("home", 0),
                "away": match_info.get("current_score", {}).get("visiting", 0),
                "events": d.get("plays", []),
                "set_scores": match_info.get("set_scores", []),
                "court": court,
                "bench": bench,
                "lineup_required": False,
                "serving": "home"
            }
    else:
        # Formato JSON standard salvato dall'app
        state = d
        
    return jsonify(state)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
