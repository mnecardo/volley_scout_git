import os
import json
from datetime import datetime
from flask import Blueprint, render_template, request, jsonify, current_app

scouting_bp = Blueprint("scouting", __name__, template_folder="templates")

# Stato in-memory della partita attiva
state = {
    "set": 1,
    "home": 0,
    "away": 0,
    "events": [],
    "set_scores": [],
    "court": {},
    "bench": [],
    "lineup_required": True,
    "serving": "home",
}

def load_team():
    team_json_path = current_app.config["TEAM_JSON"]
    if os.path.exists(team_json_path):
        with open(team_json_path, encoding="utf-8") as f:
            return json.load(f)
    return {"team_name": "Squadra", "players": [], "starting_lineup": {}}

def rebuild_bench():
    team = load_team()
    on_court = {int(p["number"]) for p in state["court"].values()}
    state["bench"] = [p for p in team.get("players", []) if int(p["number"]) not in on_court]

@scouting_bp.route("/")
def index():
    return render_template("index.html", team=load_team())

@scouting_bp.get("/api/state")
def get_state():
    return jsonify(state)

@scouting_bp.post("/api/action")
def action():
    d = request.json or {}
    zone = d.get("zone")
    if zone not in state["court"]:
        return jsonify({"error": "Zona non valida"}), 400
        
    player = state["court"][zone]
    mode = d.get("mode", "simple")
    skill = d.get("skill")
    evaluation = d.get("evaluation")

    before = [state["home"], state["away"]]
    before_serving = state.get("serving", "away")
    rotated = False
    before_court = None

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

@scouting_bp.post("/api/rotate")
def rotate():
    before = {z: p.copy() for z, p in state["court"].items()}
    chain = ["Z1", "Z6", "Z5", "Z4", "Z3", "Z2"]
    state["court"] = {chain[(i + 1) % 6]: before[z] for i, z in enumerate(chain)}
    state["events"].append({
        "set": state["set"],
        "kind": "rotation",
        "before_court": before,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    })
    return jsonify(state)