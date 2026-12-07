import json
import os
from datetime import datetime
from flask import Blueprint, current_app, jsonify, redirect, request, url_for

scouting_bp = Blueprint("scouting", __name__, template_folder="templates")
ZONES = ("Z1", "Z2", "Z3", "Z4", "Z5", "Z6")

state = {
    "set": 1,
    "home": 0,
    "away": 0,
    "events": [],
    "set_scores": [],
    "court": {},
    "bench": [],
    "lineup_required": False,
    "serving": "away",
    "opponent_name": "Avversari",
}


def load_team():
    path = current_app.config["TEAM_JSON"]
    if os.path.exists(path):
        with open(path, encoding="utf-8") as team_file:
            return json.load(team_file)
    return {"team_name": "Squadra", "players": [], "starting_lineup": {}}


def save_team(team):
    path = current_app.config["TEAM_JSON"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as team_file:
        json.dump(team, team_file, ensure_ascii=False, indent=2)


def rebuild_bench():
    team = load_team()
    on_court = {int(player["number"]) for player in state["court"].values()}
    state["bench"] = [p for p in team.get("players", []) if int(p["number"]) not in on_court]


def initialize_lineup():
    team = load_team()
    by_number = {int(p["number"]): p for p in team.get("players", [])}
    court = {}
    for zone, number in team.get("starting_lineup", {}).items():
        try:
            player = by_number.get(int(number))
        except (TypeError, ValueError):
            player = None
        if zone in ZONES and player:
            court[zone] = player.copy()
    state["court"] = court
    rebuild_bench()


initialize_lineup()


@scouting_bp.route("/")
def index():
    # The configured root template is used by the main Flask application.
    from flask import render_template
    return render_template("index.html", team=load_team())


@scouting_bp.get("/api/state")
def get_state():
    return jsonify(state)


@scouting_bp.post("/api/action")
def action():
    data = request.get_json(silent=True) or {}
    zone = data.get("zone")
    if zone not in state["court"]:
        return jsonify({"error": "Zona non valida"}), 400
    player = state["court"][zone]
    evaluation = data.get("evaluation")
    before = [state["home"], state["away"]]
    before_serving = state["serving"]
    before_court = None
    rotated = False

    if evaluation == "#":
        state["home"] += 1
        if before_serving == "away":
            before_court = {z: p.copy() for z, p in state["court"].items()}
            chain = ["Z1", "Z6", "Z5", "Z4", "Z3", "Z2"]
            state["court"] = {chain[(i + 1) % 6]: before_court[z] for i, z in enumerate(chain)}
            state["serving"] = "home"
            rotated = True
            rebuild_bench()
    elif evaluation == "=":
        state["away"] += 1
        state["serving"] = "away"

    state["events"].append({
        "set": state["set"], "kind": "player", "zone": zone,
        "player": player.copy(), "mode": data.get("mode", "simple"),
        "skill": data.get("skill"), "evaluation": evaluation,
        "before": before, "before_serving": before_serving,
        "before_court": before_court, "rotated": rotated,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    })
    return jsonify(state)


@scouting_bp.post("/api/opponent")
def opponent():
    data = request.get_json(silent=True) or {}
    event_type = data.get("type")
    if event_type not in {"point", "error"}:
        return jsonify({"error": "Tipo di azione avversaria non valido"}), 400
    before = [state["home"], state["away"]]
    before_serving = state["serving"]
    before_court = None
    rotated = False
    if event_type == "point":
        state["away"] += 1
        state["serving"] = "away"
        label = "Punto avversari"
    else:
        state["home"] += 1
        label = "Errore avversari"
        if before_serving == "away":
            before_court = {z: p.copy() for z, p in state["court"].items()}
            chain = ["Z1", "Z6", "Z5", "Z4", "Z3", "Z2"]
            state["court"] = {chain[(i + 1) % 6]: before_court[z] for i, z in enumerate(chain)}
            state["serving"] = "home"
            rotated = True
            rebuild_bench()
    state["events"].append({
        "set": state["set"], "kind": "opponent", "type": event_type,
        "label": label, "before": before, "before_serving": before_serving,
        "before_court": before_court, "rotated": rotated,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    })
    return jsonify(state)


@scouting_bp.post("/api/rotate")
def rotate():
    before = {z: p.copy() for z, p in state["court"].items()}
    if set(before) != set(ZONES):
        return jsonify({"error": "La formazione non è completa"}), 400
    chain = ["Z1", "Z6", "Z5", "Z4", "Z3", "Z2"]
    state["court"] = {chain[(i + 1) % 6]: before[z] for i, z in enumerate(chain)}
    state["events"].append({"set": state["set"], "kind": "rotation", "before_court": before})
    rebuild_bench()
    return jsonify(state)


@scouting_bp.post("/api/substitution")
def substitution():
    data = request.get_json(silent=True) or {}
    zone = data.get("zone")
    try:
        number = int(data.get("bench_number"))
    except (TypeError, ValueError):
        return jsonify({"error": "Numero giocatore non valido"}), 400
    if zone not in state["court"]:
        return jsonify({"error": "Zona non valida"}), 400
    incoming = next((p for p in state["bench"] if int(p["number"]) == number), None)
    if not incoming:
        return jsonify({"error": "Giocatore non disponibile in panchina"}), 400
    before_court = {z: p.copy() for z, p in state["court"].items()}
    before_bench = [p.copy() for p in state["bench"]]
    outgoing = state["court"][zone].copy()
    state["court"][zone] = incoming.copy()
    rebuild_bench()
    state["events"].append({"set": state["set"], "kind": "substitution", "zone": zone,
                             "before_court": before_court, "before_bench": before_bench,
                             "in": incoming.copy(), "out": outgoing})
    return jsonify(state)


@scouting_bp.post("/api/undo")
def undo():
    if not state["events"]:
        return jsonify(state)
    event = state["events"].pop()
    if event.get("before"):
        state["home"], state["away"] = event["before"]
    if event.get("before_serving"):
        state["serving"] = event["before_serving"]
    if event.get("before_court"):
        state["court"] = event["before_court"]
        rebuild_bench()
    if event.get("kind") == "substitution":
        state["bench"] = event["before_bench"]
    elif event.get("kind") == "set_lineup":
        state["lineup_required"] = True
    return jsonify(state)


@scouting_bp.post("/api/close-set")
def close_set():
    state["set_scores"].append([state["home"], state["away"]])
    state["set"] += 1
    state["home"] = state["away"] = 0
    state["lineup_required"] = True
    state["serving"] = "away"
    return jsonify(state)


@scouting_bp.post("/api/new-match")
def new_match():
    data = request.get_json(silent=True) or {}
    raw_players = data.get("players")
    if not isinstance(raw_players, list):
        return jsonify({"error": "Inserisci una rosa valida"}), 400
    players = []
    numbers = set()
    for row in raw_players:
        try:
            number = int(row.get("number"))
        except (AttributeError, TypeError, ValueError):
            return jsonify({"error": "Ogni giocatore deve avere un numero di maglia valido"}), 400
        name = str(row.get("name", "")).strip()
        if not 1 <= number <= 99:
            return jsonify({"error": "I numeri di maglia devono essere compresi tra 1 e 99"}), 400
        if not name:
            return jsonify({"error": f"Nome mancante per il giocatore #{number}"}), 400
        if number in numbers:
            return jsonify({"error": f"Numero di maglia duplicato: #{number}"}), 400
        numbers.add(number)
        players.append({"number": number, "name": name, "role": str(row.get("role", "")).strip(),
                        "notes": row.get("notes", [])})
    if len(players) < 6:
        return jsonify({"error": "Inserisci almeno 6 giocatori completi nella rosa"}), 400

    team_name = str(data.get("team_name", "Squadra di casa")).strip() or "Squadra di casa"
    opponent_name = str(data.get("opponent_name", "Avversari")).strip() or "Avversari"
    zones_in_order = ["Z4", "Z3", "Z2", "Z5", "Z6", "Z1"]
    team = {"team_name": team_name, "players": players,
            "starting_lineup": {zone: player["number"] for zone, player in zip(zones_in_order, players[:6])}}
    save_team(team)
    state.update({"set": 1, "home": 0, "away": 0, "events": [], "set_scores": [],
                  "lineup_required": True, "serving": "away", "opponent_name": opponent_name,
                  "court": {}, "bench": players.copy()})
    return jsonify(state)


@scouting_bp.post("/api/set-lineup")
def set_lineup():
    data = request.get_json(silent=True) or {}
    lineup = data.get("lineup") or {}
    serving = data.get("serving")
    if serving not in {"home", "away"}:
        return jsonify({"error": "Seleziona chi batte all'inizio del set"}), 400
    if set(lineup) != set(ZONES):
        return jsonify({"error": "Assegna un giocatore a tutte le 6 posizioni"}), 400
    try:
        assigned = [int(lineup[zone]) for zone in ZONES]
    except (TypeError, ValueError):
        return jsonify({"error": "Formazione non valida"}), 400
    if len(set(assigned)) != 6:
        return jsonify({"error": "Lo stesso giocatore non può occupare due posizioni"}), 400
    team = load_team()
    by_number = {int(p["number"]): p for p in team.get("players", [])}
    if any(number not in by_number for number in assigned):
        return jsonify({"error": "Un giocatore assegnato non appartiene alla rosa"}), 400
    before_court = {z: p.copy() for z, p in state["court"].items()}
    state["court"] = {zone: by_number[int(lineup[zone])].copy() for zone in ZONES}
    rebuild_bench()
    state["serving"] = serving
    state["lineup_required"] = False
    team["starting_lineup"] = {zone: int(lineup[zone]) for zone in ZONES}
    save_team(team)
    state["events"].append({"set": state["set"], "kind": "set_lineup", "serving": serving,
                            "before_court": before_court, "timestamp": datetime.now().isoformat(timespec="seconds")})
    return jsonify(state)


@scouting_bp.post("/api/reset")
def reset_game():
    state.update({"set": 1, "home": 0, "away": 0, "events": [], "set_scores": [],
                  "lineup_required": True, "serving": "away"})
    initialize_lineup()
    return jsonify(state)


@scouting_bp.post("/api/player-note")
def player_note():
    data = request.get_json(silent=True) or {}
    try:
        number = int(data.get("number"))
    except (TypeError, ValueError):
        return jsonify({"error": "Numero giocatore non valido"}), 400
    note_text = str(data.get("note", "")).strip()
    team = load_team()
    player = next((p for p in team.get("players", []) if int(p["number"]) == number), None)
    if not player:
        return jsonify({"error": "Giocatore non trovato"}), 404
    if note_text:
        note = {"text": note_text, "set": state["set"], "timestamp": datetime.now().isoformat(timespec="minutes")}
        player.setdefault("notes", []).append(note)
        save_team(team)
        for p in list(state["court"].values()) + state["bench"]:
            if int(p["number"]) == number:
                p.setdefault("notes", []).append(note)
    return jsonify(state)


def match_payload(status=None):
    team = load_team()
    match = {"home_team": team.get("team_name", "Squadra"),
             "visiting_team": state.get("opponent_name", "Avversari"),
             "current_set": state["set"],
             "current_score": {"home": state["home"], "visiting": state["away"]},
             "set_scores": state["set_scores"]}
    if status:
        match["status"] = status
    return {"file_format": "volley-scout-ovs", "file_format_version": "1.0",
            "generator": {"name": "Volley Scout", "version": "1.1",
                          "created_at": datetime.now().isoformat(timespec="seconds")},
            "match": match, "roster": team.get("players", []),
            "starting_lineup": team.get("starting_lineup", {}),
            "current_state": {"court": state["court"], "bench": state["bench"], "serving": state["serving"]},
            "plays": state["events"]}


def save_payload(payload, suffix):
    data_dir = os.path.join(current_app.config["TEAM_DIR"], "data")
    os.makedirs(data_dir, exist_ok=True)
    filename = datetime.now().strftime("partita_%Y%m%d_%H%M%S") + suffix
    with open(os.path.join(data_dir, filename), "w", encoding="utf-8") as output:
        json.dump(payload, output, ensure_ascii=False, indent=2)
    return filename


@scouting_bp.post("/api/save")
def save_game():
    return jsonify({"file": save_payload(state, ".json")})


@scouting_bp.post("/api/save-ovs")
def save_ovs():
    return jsonify({"file": save_payload(match_payload(), ".ovs"), "format": "OVS"})


@scouting_bp.post("/api/close-match")
def close_match():
    filename = save_payload(match_payload("conclusa"), ".ovs.json")
    state["match_closed"] = True
    return jsonify({"message": "Partita conclusa", "file": filename, "state": state})


@scouting_bp.post("/api/load-match")
def load_match():
    data = request.get_json(silent=True) or {}
    global state
    if data.get("file_format") == "volley-scout-ovs":
        match = data.get("match", {})
        score = match.get("current_score", {})
        current = data.get("current_state", {})
        team = {"team_name": match.get("home_team", "Squadra"),
                "players": data.get("roster", []),
                "starting_lineup": data.get("starting_lineup", {})}
        save_team(team)
        court = current.get("court") or {}
        state = {"set": match.get("current_set", 1), "home": score.get("home", 0),
                 "away": score.get("visiting", 0), "events": data.get("plays", []),
                 "set_scores": match.get("set_scores", []), "court": court,
                 "bench": current.get("bench", []), "lineup_required": not bool(court),
                 "serving": current.get("serving", "away"),
                 "opponent_name": match.get("visiting_team", "Avversari")}
        if not court:
            initialize_lineup()
    elif isinstance(data, dict) and {"set", "court", "events"}.issubset(data):
        state = data
        state.setdefault("opponent_name", "Avversari")
        state.setdefault("lineup_required", False)
    else:
        return jsonify({"error": "Formato partita non valido"}), 400
    return jsonify(state)


@scouting_bp.get("/report")
def report():
    return redirect(url_for("scouting.index"))
