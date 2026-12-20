import os
import json
from pathlib import Path
from datetime import datetime
from flask import Blueprint, current_app, jsonify, render_template, request
from core.team_storage import (
    list_team_saved_files,
    load_team_match_file,
    record_match_in_coach_db,
    save_team_match_file,
    save_team_report_file,
)

from core.coach_summary import build_coach_summary

scouting_bp = Blueprint("scouting", __name__, template_folder="templates")

FRONT_ROW_ZONES = {"Z4", "Z3", "Z2"}
BACK_ROW_ZONES = {"Z5", "Z6", "Z1"}
POINT_SKILLS = {"Serve", "Attack", "Block"}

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


def get_project_root() -> Path:
    try:
        if current_app and current_app.root_path:
            root = Path(current_app.root_path).resolve()
            if (root / "config.json").exists() or (root / "teams").exists():
                return root
    except RuntimeError:
        pass
    # plugins/scouting/routes.py -> 2 livelli su = root progetto
    return Path(__file__).resolve().parents[2]


def load_project_config() -> dict:
    cfg_path = get_project_root() / "config.json"
    if cfg_path.exists():
        try:
            with open(cfg_path, encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {"active_team": "U17M", "plugins": ["scouting"]}


def save_project_config(cfg: dict) -> None:
    cfg_path = get_project_root() / "config.json"
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def get_active_team_code() -> str:
    cfg = load_project_config()
    return str(cfg.get("active_team") or "U17M").strip()


def set_active_team_code(code: str) -> None:
    code = str(code or "").strip()
    if not code:
        return
    cfg = load_project_config()
    if cfg.get("active_team") != code:
        cfg["active_team"] = code
        save_project_config(cfg)


def get_team_file_path(team_code: str | None = None) -> str:
    root = get_project_root()
    code = str(team_code or get_active_team_code()).strip()
    team_path = root / "teams" / code / "team.json"
    if team_path.exists():
        return str(team_path)

    try:
        cfg_path = current_app.config.get("TEAM_JSON")
        if cfg_path and os.path.exists(cfg_path):
            return cfg_path
    except RuntimeError:
        pass

    return str(root / "team.json")


def load_configured_teams() -> list[dict]:
    teams_dir = get_project_root() / "teams"
    teams: list[dict] = []

    if teams_dir.exists() and teams_dir.is_dir():
        for folder in sorted(teams_dir.iterdir(), key=lambda p: p.name.lower()):
            if not folder.is_dir():
                continue
            team_file = folder / "team.json"
            if not team_file.exists():
                continue
            try:
                with open(team_file, encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    continue
                code = folder.name
                entry = dict(data)
                entry["id"] = code
                entry["folder"] = code
                entry["team_name"] = data.get("team_name") or data.get("name") or code
                entry["category"] = data.get("category") or code
                entry["players"] = data.get("players") if isinstance(data.get("players"), list) else []
                teams.append(entry)
            except Exception:
                continue

    return teams


def load_team(team_code: str | None = None) -> dict:
    path = get_team_file_path(team_code)
    code = str(team_code or get_active_team_code()).strip()
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("id", code)
                data.setdefault("folder", code)
                data.setdefault("team_name", code)
                data.setdefault("players", [])
                data.setdefault("starting_lineup", {})
                return data
    return {
        "id": code,
        "folder": code,
        "team_name": code or "Squadra",
        "players": [],
        "starting_lineup": {},
    }


def save_team(team: dict, team_code: str | None = None) -> None:
    path = Path(get_team_file_path(team_code))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(team, f, ensure_ascii=False, indent=2)


def _role(player: dict | None) -> str:
    if not isinstance(player, dict):
        return ""
    return str(player.get("role", "")).strip().lower()


def is_libero(player: dict | None) -> bool:
    return _role(player) == "libero"


def is_middle(player: dict | None) -> bool:
    return _role(player) == "centrale"


def _find_paired_middle_for_libero(libero_number: int, team: dict, court: dict) -> dict | None:
    on_court = {int(p["number"]) for p in court.values() if isinstance(p, dict) and p.get("number") is not None}

    for ev in reversed(state.get("events", [])):
        swap = ev.get("libero_swap")
        if isinstance(swap, dict) and int((swap.get("libero") or {}).get("number", -1)) == int(libero_number):
            rep = swap.get("replaced_player")
            if isinstance(rep, dict) and rep.get("number") is not None and is_middle(rep) and int(rep["number"]) not in on_court:
                cand = next(
                    (p for p in team.get("players", []) if int(p["number"]) == int(rep["number"])),
                    rep,
                )
                return cand.copy()

    for p in state.get("bench", []):
        if isinstance(p, dict) and p.get("number") is not None and is_middle(p) and int(p["number"]) not in on_court:
            return p.copy()

    for p in state.get("bench", []):
        if isinstance(p, dict) and p.get("number") is not None and not is_libero(p) and int(p["number"]) not in on_court:
            return p.copy()

    return None


def _rotate_zones_back_map(court_map: dict) -> dict:
    chain = ["Z1", "Z6", "Z5", "Z4", "Z3", "Z2"]
    return {chain[(i - 1) % 6]: court_map[z].copy() for i, z in enumerate(chain) if z in court_map}


def _rotate_zones_map(court_map: dict) -> dict:
    chain = ["Z1", "Z6", "Z5", "Z4", "Z3", "Z2"]
    return {chain[(i + 1) % 6]: court_map[z].copy() for i, z in enumerate(chain) if z in court_map}


def plan_rotation_libero_swap(rotated_court: dict, team: dict, serving: str) -> dict | None:
    """
    Gestisce ingresso e uscita del Libero accoppiato al Centrale:
    - Ingresso: quando un Centrale si trova in Z1 e la battuta è degli avversari (serving == 'away').
    - Uscita: quando il Libero ruota in prima linea (Z4, Z3, Z2).
    """
    try:
        bench = state.get("bench", [])
        libero_in_bench = next((p for p in bench if is_libero(p)), None)

        libero_zone = None
        libero_in_court = None
        for z, p in rotated_court.items():
            if is_libero(p):
                libero_zone = z
                libero_in_court = p
                break

        if libero_in_court and libero_zone and libero_in_court.get("number") is not None:
            if libero_zone in FRONT_ROW_ZONES:
                middle_in = _find_paired_middle_for_libero(int(libero_in_court["number"]), team, rotated_court)
                if middle_in:
                    return {
                        "direction": "out",
                        "zone": libero_zone,
                        "libero": libero_in_court.copy(),
                        "replaced_player": middle_in,
                        "message": (
                            f"Confermi la rotazione e l'uscita del Libero #{libero_in_court['number']} {libero_in_court['name']} "
                            f"per il Centrale #{middle_in['number']} {middle_in['name']} in {libero_zone}?"
                        ),
                    }
            return None

        if libero_in_bench and serving == "away":
            p = rotated_court.get("Z1")
            if is_middle(p):
                return {
                    "direction": "in",
                    "zone": "Z1",
                    "libero": libero_in_bench.copy(),
                    "replaced_player": p.copy(),
                    "message": (
                        f"Centrale #{p['number']} {p['name']} in Z1 e battuta agli avversari: "
                        f"confermi l'ingresso del Libero #{libero_in_bench['number']} {libero_in_bench['name']}?"
                    ),
                }
    except Exception:
        return None

    return None


def apply_rotation_to_court(court_map: dict, team: dict, serving: str, apply_libero_swap: bool = True):
    """
    Calcola la formazione ruotata e, se richiesto, applica l'eventuale scambio Libero <-> Centrale.
    Restituisce (final_court, swap_plan, executed_swap).
    """
    rotated_court = _rotate_zones_map(court_map)
    swap_plan = plan_rotation_libero_swap(rotated_court, team, serving)
    final_court = {z: p.copy() for z, p in rotated_court.items()}
    executed_swap = None

    if swap_plan and apply_libero_swap:
        z = swap_plan["zone"]
        if swap_plan["direction"] in {"in", "out"}:
            target_player = (
                swap_plan["libero"] if swap_plan["direction"] == "in" else swap_plan["replaced_player"]
            )
            final_court[z] = target_player.copy()
            executed_swap = {
                "direction": swap_plan["direction"],
                "zone": z,
                "libero": swap_plan["libero"].copy(),
                "replaced_player": swap_plan["replaced_player"].copy(),
            }

    return final_court, swap_plan, executed_swap


def rebuild_bench():
    team = load_team()
    on_court = {int(p["number"]) for p in state["court"].values() if isinstance(p, dict) and p.get("number") is not None}
    state["bench"] = [
        p for p in team.get("players", [])
        if isinstance(p, dict) and p.get("number") is not None and int(p["number"]) not in on_court
    ]


def reset_lineup():
    team = load_team()
    by_number = {
        int(p["number"]): p
        for p in team.get("players", [])
        if isinstance(p, dict) and p.get("number") is not None
    }
    starting = team.get("starting_lineup", {})

    if starting and by_number:
        state["court"] = {
            zone: by_number[int(number)].copy()
            for zone, number in starting.items()
            if int(number) in by_number
        }
    else:
        zones = ["Z4", "Z3", "Z2", "Z5", "Z6", "Z1"]
        first_six = team.get("players", [])[:6]
        state["court"] = {z: p.copy() for z, p in zip(zones, first_six)}

    rebuild_bench()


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
    mode = d.get("mode", "full")
    skill = d.get("skill")
    evaluation = d.get("evaluation")
    note = str(d.get("note") or "").strip()
    preview_only = bool(d.get("preview_only", False))
    apply_libero_swap = bool(d.get("apply_libero_swap", True))

    before = [state["home"], state["away"]]
    before_serving = state.get("serving", "away")
    will_score_home = (
        (mode == "simple" and evaluation == "#")
        or (mode != "simple" and evaluation == "#" and skill in POINT_SKILLS)
    )
    will_rotate = bool(will_score_home and before_serving == "away")

    if will_rotate:
        team = load_team()
        _, swap_plan, _ = apply_rotation_to_court(state["court"], team, "home", apply_libero_swap=True)
        if preview_only:
            return jsonify({
                "needs_confirmation": bool(swap_plan),
                "swap_plan": swap_plan,
            })

    rotated = False
    before_court = None
    executed_swap = None

    if mode == "simple":
        if evaluation == "#":
            state["home"] += 1
            if before_serving == "away":
                before_court = {z: p.copy() for z, p in state["court"].items()}
                team = load_team()
                state["court"], _, executed_swap = apply_rotation_to_court(
                    before_court, team, "home", apply_libero_swap=apply_libero_swap
                )
                state["serving"] = "home"
                rotated = True
            rebuild_bench()
        elif evaluation == "=":
            state["away"] += 1
            state["serving"] = "away"
    else:
        if evaluation == "#" and skill in POINT_SKILLS:
            state["home"] += 1
            if before_serving == "away":
                before_court = {z: p.copy() for z, p in state["court"].items()}
                team = load_team()
                state["court"], _, executed_swap = apply_rotation_to_court(
                    before_court, team, "home", apply_libero_swap=apply_libero_swap
                )
                state["serving"] = "home"
                rotated = True
                rebuild_bench()
        elif evaluation == "=" and skill in POINT_SKILLS:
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
        "note": note,
        "rotated": rotated,
        "libero_swap": executed_swap,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    })
    return jsonify(state)


@scouting_bp.post("/api/opponent")
def opponent():
    d = request.json or {}
    event_type = d.get("type")
    if event_type not in {"point", "error"}:
        return jsonify({"error": "Tipo evento avversario non valido"}), 400

    note = str(d.get("note") or "").strip()
    preview_only = bool(d.get("preview_only", False))
    apply_libero_swap = bool(d.get("apply_libero_swap", True))

    before = [state["home"], state["away"]]
    before_serving = state.get("serving", "away")
    will_rotate = bool(event_type == "error" and before_serving == "away")

    if will_rotate:
        team = load_team()
        _, swap_plan, _ = apply_rotation_to_court(state["court"], team, "home", apply_libero_swap=True)
        if preview_only:
            return jsonify({
                "needs_confirmation": bool(swap_plan),
                "swap_plan": swap_plan,
            })

    before_court = None
    rotated = False
    executed_swap = None
    label = ""

    if event_type == "point":
        state["away"] += 1
        state["serving"] = "away"
        label = "Punto avversari"
    elif event_type == "error":
        state["home"] += 1
        label = "Errore avversari"
        if before_serving == "away":
            before_court = {z: p.copy() for z, p in state["court"].items()}
            team = load_team()
            state["court"], _, executed_swap = apply_rotation_to_court(
                before_court, team, "home", apply_libero_swap=apply_libero_swap
            )
            state["serving"] = "home"
            rotated = True
            rebuild_bench()
        else:
            state["serving"] = "home"

    state["events"].append({
        "set": state["set"],
        "kind": "opponent",
        "type": event_type,
        "label": label,
        "note": note,
        "before": before,
        "before_serving": before_serving,
        "before_court": before_court,
        "rotated": rotated,
        "libero_swap": executed_swap,
        "serving_after": state["serving"],
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    })
    return jsonify(state)


@scouting_bp.post("/api/rotate")
def rotate():
    d = request.json or {}
    preview_only = bool(d.get("preview_only", False))
    apply_libero_swap = bool(d.get("apply_libero_swap", True))

    before = {z: p.copy() for z, p in state["court"].items()}
    team = load_team()

    if preview_only:
        rotated_court = _rotate_zones_map(before)
        swap_plan = plan_rotation_libero_swap(rotated_court, team, state.get("serving", "away"))
        return jsonify({
            "needs_confirmation": bool(swap_plan),
            "swap_plan": swap_plan,
        })

    final_court, _, executed_swap = apply_rotation_to_court(
        before, team, state.get("serving", "away"), apply_libero_swap=apply_libero_swap
    )
    state["court"] = final_court
    state["events"].append({
        "set": state["set"],
        "kind": "rotation",
        "before_court": before,
        "libero_swap": executed_swap,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    })
    rebuild_bench()
    return jsonify(state)


@scouting_bp.post("/api/rotate-back")
def rotate_back():
    d = request.json or {}
    preview_only = bool(d.get("preview_only", False))
    apply_libero_swap = bool(d.get("apply_libero_swap", True))

    before = {z: p.copy() for z, p in state["court"].items()}
    team = load_team()
    rotated_court = _rotate_zones_back_map(before)

    if preview_only:
        swap_plan = plan_rotation_libero_swap(rotated_court, team, state.get("serving", "away"))
        return jsonify({
            "needs_confirmation": bool(swap_plan),
            "swap_plan": swap_plan,
        })

    swap_plan = plan_rotation_libero_swap(rotated_court, team, state.get("serving", "away"))
    final_court = {z: p.copy() for z, p in rotated_court.items()}
    executed_swap = None

    if swap_plan and apply_libero_swap:
        z = swap_plan["zone"]
        if swap_plan["direction"] in {"in", "out"}:
            target_player = (
                swap_plan["libero"] if swap_plan["direction"] == "in" else swap_plan["replaced_player"]
            )
            final_court[z] = target_player.copy()
            executed_swap = {
                "direction": swap_plan["direction"],
                "zone": z,
                "libero": swap_plan["libero"].copy(),
                "replaced_player": swap_plan["replaced_player"].copy(),
            }

    state["court"] = final_court
    state["events"].append({
        "set": state["set"],
        "kind": "rotation",
        "direction": "backward",
        "before_court": before,
        "libero_swap": executed_swap,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    })
    rebuild_bench()
    return jsonify(state)


@scouting_bp.post("/api/substitution")
def substitution():
    d = request.json or {}
    zone = d.get("zone")
    if zone not in state["court"]:
        return jsonify({"error": "Seleziona prima una zona valida in campo"}), 400

    bench_number = int(d.get("bench_number", 0))
    team = load_team()
    incoming = next((p for p in team.get("players", []) if int(p["number"]) == bench_number), None)

    if incoming is None:
        return jsonify({"error": "Giocatore non trovato nella rosa"}), 400

    on_court = {int(p["number"]) for p in state["court"].values() if isinstance(p, dict) and p.get("number") is not None}
    if bench_number in on_court:
        return jsonify({"error": "Il giocatore è già in campo"}), 400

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
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    })
    return jsonify(state)


@scouting_bp.post("/api/undo")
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
    elif e.get("kind") == "rotation":
        state["court"] = e["before_court"]
        rebuild_bench()
    elif e.get("kind") == "substitution":
        state["court"] = e["before_court"]
        state["bench"] = e["before_bench"]
    elif e.get("kind") == "set_lineup":
        state["court"] = e["before_court"]
        rebuild_bench()
    return jsonify(state)


@scouting_bp.post("/api/close-set")
def close_set():
    state["set_scores"].append([state["home"], state["away"]])
    state["set"] += 1
    state["home"] = 0
    state["away"] = 0
    state["lineup_required"] = True
    state["serving"] = "away"
    return jsonify(state)


@scouting_bp.post("/api/set-lineup")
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
        return jsonify({"error": "Lo stesso giocatore non può occupare due posizioni"}), 400

    team = load_team()
    by_number = {int(p["number"]): p for p in team.get("players", [])}
    if any(n not in by_number for n in numbers):
        return jsonify({"error": "Uno o più giocatori non appartengono alla rosa"}), 400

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


@scouting_bp.post("/api/new-match")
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


@scouting_bp.post("/api/reset")
def reset_game():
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

@scouting_bp.route("/scout")
def index():
    """La schermata principale di scouting della partita attiva"""
    selected_code = request.args.get("team")
    if selected_code and selected_code != get_active_team_code():
        set_active_team_code(selected_code)
        state.update({
            "set": 1,
            "home": 0,
            "away": 0,
            "events": [],
            "set_scores": [],
            "court": {},
            "bench": [],
            "lineup_required": True,
            "serving": "away",
        })

    if not state["court"]:
        reset_lineup()
    return render_template("index.html", team=load_team())


@scouting_bp.get("/api/saved-matches")
def list_saved_matches():
    """Elenca i file salvati (.json e .ovs.json) nella cartella exports/ della squadra attiva"""
    slug = get_active_team_code()
    files_info = list_team_saved_files(slug)
    return jsonify(files_info.get("exports", []))


@scouting_bp.post("/api/load-match")
def load_match_from_upload():
    """Carica un file JSON/OVS inviato dal browser dalla sezione Recupera file."""
    global state
    data = request.json or {}
    team_slug = str(request.args.get("team") or "").strip()

    if team_slug:
        set_active_team_code(team_slug)

    slug = get_active_team_code()

    if data.get("file_format") == "volley-scout-ovs":
        match_info = data.get("match", {})
        current_state = data.get("current_state", {})
        match_score = match_info.get("current_score", {})

        if current_state and "court" in current_state:
            court = current_state.get("court", {})
            bench = current_state.get("bench", [])
        else:
            team = load_team(slug)
            players = data.get("roster", team.get("players", []))
            by_number = {int(p["number"]): p for p in players if p.get("number") is not None}
            starting = data.get("starting_lineup", team.get("starting_lineup", {}))
            court = {
                zone: by_number[int(number)].copy()
                for zone, number in starting.items()
                if int(number) in by_number
            }
            on_court_numbers = {int(p["number"]) for p in court.values()}
            bench = [
                p.copy()
                for p in players
                if p.get("number") is not None and int(p["number"]) not in on_court_numbers
            ]

        state = {
            "set": match_info.get("current_set", 1),
            "home": match_score.get("home", 0),
            "away": match_score.get("visiting", 0),
            "events": data.get("plays", []),
            "set_scores": match_info.get("set_scores", []),
            "court": court,
            "bench": bench,
            "lineup_required": False,
            "serving": match_info.get("serving", "home"),
        }
    else:
        state = dict(data)
        state.setdefault("set", 1)
        state.setdefault("home", 0)
        state.setdefault("away", 0)
        state.setdefault("events", [])
        state.setdefault("set_scores", [])
        state.setdefault("court", {})
        state.setdefault("bench", [])
        state.setdefault("lineup_required", False)
        state.setdefault("serving", "home")

    return jsonify(state)


@scouting_bp.post("/api/load-saved-match")
def load_saved_match():
    """Carica una partita salvata dalla cartella exports/ della squadra attiva"""
    global state
    d = request.json or {}
    filename = (d.get("filename") or "").strip()
    if not filename:
        return jsonify({"error": "Nome file mancante"}), 400

    slug = get_active_team_code()
    try:
        data = load_team_match_file(slug, filename)
    except FileNotFoundError:
        return jsonify({"error": "File non trovato nella cartella della squadra"}), 404

    if data.get("file_format") == "volley-scout-ovs":
        match_info = data.get("match", {})
        current_state = data.get("current_state", {})

        if current_state and "court" in current_state:
            state = {
                "set": match_info.get("current_set", 1),
                "home": match_info.get("current_score", {}).get("home", 0),
                "away": match_info.get("current_score", {}).get("visiting", 0),
                "events": data.get("plays", []),
                "set_scores": match_info.get("set_scores", []),
                "court": current_state.get("court", {}),
                "bench": current_state.get("bench", []),
                "lineup_required": False,
                "serving": "home",
            }
        else:
            team_data = load_team(slug)
            players = data.get("roster", team_data.get("players", []))
            by_num = {int(p["number"]): p for p in players}
            starting = data.get("starting_lineup", team_data.get("starting_lineup", {}))

            court = {z: by_num[int(num)] for z, num in starting.items() if int(num) in by_num}
            on_court_nums = {int(p["number"]) for p in court.values()}
            bench = [p for p in players if int(p["number"]) not in on_court_nums]

            state = {
                "set": match_info.get("current_set", 1),
                "home": match_info.get("current_score", {}).get("home", 0),
                "away": match_info.get("current_score", {}).get("visiting", 0),
                "events": data.get("plays", []),
                "set_scores": match_info.get("set_scores", []),
                "court": court,
                "bench": bench,
                "lineup_required": False,
                "serving": "home",
            }
    else:
        state = data

    return jsonify(state)


@scouting_bp.post("/api/save-match-files")
def save_match_files():
    """Salva partita (.json e .ovs.json) nella cartella della squadra attiva e registra su coach.db"""
    slug = get_active_team_code()
    team = load_team(slug)
    team_name = team.get("team_name", slug)
    d = request.json or {}
    opponent_name = str(d.get("opponent_name") or "Avversari").strip()

    ovs_payload = {
        "file_format": "volley-scout-ovs",
        "file_format_version": "1.0",
        "generator": {
            "name": "Volley Scout",
            "version": "1.1",
            "created_at": datetime.now().isoformat(timespec="seconds"),
        },
        "team_slug": slug,
        "match": {
            "home_team": team_name,
            "visiting_team": opponent_name,
            "current_set": state["set"],
            "current_score": {"home": state["home"], "visiting": state["away"]},
            "set_scores": state["set_scores"],
        },
        "roster": team.get("players", []),
        "starting_lineup": team.get("starting_lineup", {}),
        "current_state": {
            "court": state["court"],
            "bench": state["bench"],
        },
        "plays": state["events"],
    }

    ovs_path = save_team_match_file(slug, ovs_payload, ext="ovs.json", prefix="scout")
    json_path = save_team_match_file(slug, state, ext="json", prefix="partita")
    record_match_in_coach_db(slug, team_name, opponent_name, ovs_payload)

    return jsonify({
        "status": "ok",
        "team": slug,
        "ovs_file": f"teams/{slug}/exports/{ovs_path.name}",
        "json_file": f"teams/{slug}/exports/{json_path.name}",
    })


@scouting_bp.post("/api/save-report")
def save_report():
    """Salva il report nella cartella reports/ della squadra attiva"""
    slug = get_active_team_code()
    d = request.json or {}
    content = d.get("content", "")
    ext = d.get("ext", "html")
    saved_path = save_team_report_file(slug, content, ext=ext, prefix="report")
    return jsonify({
        "status": "ok",
        "team": slug,
        "report_file": f"teams/{slug}/reports/{saved_path.name}",
    })


SKILL_LABELS_IT = {
    "Serve": "Battuta",
    "Reception": "Ricezione",
    "Attack": "Attacco",
    "Block": "Muro",
    "Dig": "Difesa",
}


@scouting_bp.route("/report")
def report():
    """Visualizza le statistiche della partita corrente"""
    stats = {}
    for e in state["events"]:
        if e.get("kind") != "player":
            continue
        p = e["player"]
        key = f"#{p['number']} {p['name']}"
        stats.setdefault(key, {})
        raw_skill = e.get("skill")
        skill = SKILL_LABELS_IT.get(raw_skill, raw_skill)
        if skill:
            stats[key].setdefault(skill, {"#": 0, "+": 0, "!": 0, "-": 0, "=": 0})
            eval_val = e.get("evaluation")
            if eval_val in stats[key][skill]:
                stats[key][skill][eval_val] += 1
    return render_template("report.html", state=state, stats=stats, team=load_team())