import json
from pathlib import Path
from flask import Blueprint, current_app, jsonify, render_template, request

home_bp = Blueprint("home", __name__)


def _base_dir() -> Path:
    configured = current_app.config.get("BASE_DIR")
    if configured:
        return Path(configured).resolve()
    return Path(__file__).resolve().parent.parent


def _read_config(base_dir: Path) -> dict:
    config_file = base_dir / "config.json"
    if config_file.exists():
        with config_file.open("r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "coach": {"name": "Allenatore", "role": "Coach"},
        "active_team": "u17m",
        "teams": ["u17m"],
        "plugins": ["scouting", "coach", "calendar_mod"],
    }


def _load_team_card(base_dir: Path, slug: str) -> dict:
    team_dir = base_dir / "teams" / slug
    team_file = team_dir / "team.json"
    db_file = team_dir / "scout.db"

    team_name = slug.upper()
    players_count = 0

    if team_file.exists():
        with team_file.open("r", encoding="utf-8") as f:
            data = json.load(f)
        team_name = data.get("team_name") or team_name
        players_count = len(data.get("players", []))

    return {
        "slug": slug,
        "team_name": team_name,
        "players_count": players_count,
        "has_team_file": team_file.exists(),
        "has_db": db_file.exists(),
    }


@home_bp.get("/")
def home():
    base_dir = _base_dir()
    cfg = _read_config(base_dir)
    current_app.config["GLOBAL_CONFIG"] = cfg

    coach = cfg.get("coach") or {"name": "Allenatore", "role": "Coach"}
    raw_teams = cfg.get("teams")
    if not isinstance(raw_teams, list) or not raw_teams:
        raw_teams = [cfg.get("active_team", "u17m")]

    team_slugs = [str(t).strip() for t in raw_teams if str(t).strip()]
    teams = [_load_team_card(base_dir, slug) for slug in team_slugs]
    active_team = cfg.get("active_team") or (team_slugs[0] if team_slugs else "u17m")

    return render_template(
        "home.html",
        coach=coach,
        teams=teams,
        active_team=active_team,
        plugins=cfg.get("plugins", []),
    )


@home_bp.post("/api/select-team")
def select_team():
    payload = request.json or {}
    slug = (payload.get("team") or "").strip()
    if not slug:
        return jsonify({"error": "Squadra non specificata"}), 400

    base_dir = _base_dir()
    cfg = _read_config(base_dir)

    team_dir = base_dir / "teams" / slug
    team_dir.mkdir(parents=True, exist_ok=True)
    team_file = team_dir / "team.json"
    db_file = team_dir / "scout.db"

    cfg["active_team"] = slug
    current_app.config["GLOBAL_CONFIG"] = cfg
    current_app.config["TEAM_DIR"] = str(team_dir)
    current_app.config["TEAM_JSON"] = str(team_file)
    current_app.config["DB_PATH"] = str(db_file)

    with (base_dir / "config.json").open("w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)

    return jsonify({"status": "ok", "active_team": slug})