import json
from pathlib import Path
from flask import Blueprint, current_app, jsonify, render_template, request
from core.coach_summary import build_coach_summary

core_home_bp = Blueprint("core_home", __name__)


def _get_base_dir() -> Path:
    cfg_base = current_app.config.get("BASE_DIR")
    if cfg_base:
        return Path(cfg_base).resolve()
    return Path(__file__).resolve().parent.parent


def _load_config(base_dir: Path) -> dict:
    cfg_file = base_dir / "config.json"
    if cfg_file.exists():
        with cfg_file.open("r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return data
    return {
        "coach": {
            "id": "MARTINO_CAZZORLA",
            "name": "Martino Cazzorla",
            "role": "Coach",
            "usb_id": "MARTINO_CAZZORLA",
            "teams": [],
        },
        "plugins": ["scouting"],
    }


def _get_coach_teams(cfg: dict) -> list[dict]:
    coach = cfg.get("coach") if isinstance(cfg.get("coach"), dict) else {}
    raw_teams = coach.get("teams")
    if not isinstance(raw_teams, list):
        raw_teams = cfg.get("teams")
    if not isinstance(raw_teams, list):
        return []

    normalized: list[dict] = []
    for item in raw_teams:
        if isinstance(item, dict):
            slug = str(item.get("slug") or "").strip()
            if not slug:
                continue
            normalized.append({
                "slug": slug,
                "label": str(item.get("label") or slug).strip(),
                "team_file": str(item.get("team_file") or "team.json").strip(),
            })
        elif isinstance(item, str) and item.strip():
            slug = item.strip()
            normalized.append({
                "slug": slug,
                "label": slug,
                "team_file": "team.json",
            })
    return normalized


def _load_team_from_entry(base_dir: Path, entry: dict) -> dict:
    slug = Path(str(entry.get("slug") or "U17M")).name
    team_filename = Path(str(entry.get("team_file") or "team.json")).name
    team_path = base_dir / "teams" / slug / team_filename

    players = []
    team_name = str(entry.get("label") or slug)

    if team_path.exists():
        with team_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            team_name = str(data.get("team_name") or entry.get("label") or slug)
            raw_players = data.get("players")
            players = raw_players if isinstance(raw_players, list) else []

    return {
        "slug": slug,
        "label": str(entry.get("label") or slug),
        "team_name": team_name,
        "team_file": team_filename,
        "players": players,
    }


@core_home_bp.get("/")
def home():
    base_dir = _get_base_dir()
    cfg = _load_config(base_dir)
    coach = cfg.get("coach") if isinstance(cfg.get("coach"), dict) else {
        "id": "MARTINO_CAZZORLA",
        "name": "Martino Cazzorla",
        "role": "Coach",
        "usb_id": "MARTINO_CAZZORLA",
    }

    teams_entries = _get_coach_teams(cfg)
    slugs = [t["slug"] for t in teams_entries]

    requested = (request.args.get("team") or "").strip()
    if requested and requested in slugs:
        selected_slug = requested
    elif slugs:
        selected_slug = slugs[0]
    else:
        selected_slug = ""

    selected_entry = next(
        (t for t in teams_entries if t["slug"] == selected_slug),
        {"slug": selected_slug, "label": selected_slug, "team_file": "team.json"},
    )
    selected_team = _load_team_from_entry(base_dir, selected_entry) if selected_slug else {
        "slug": "",
        "label": "",
        "team_name": "",
        "team_file": "team.json",
        "players": [],
    }

    summary = build_coach_summary()
    plugins = cfg.get("plugins") if isinstance(cfg.get("plugins"), list) else []

    return render_template(
        "home.html",
        coach=coach,
        summary=summary,
        teams=teams_entries,
        selected_team=selected_team,
        plugins=plugins,
    )


@core_home_bp.post("/api/select-team")
def api_select_team():
    try:
        d = request.get_json(silent=True) or {}
        slug = str(d.get("team") or "").strip()
        if not slug:
            return jsonify({"error": "Squadra non specificata"}), 400

        base_dir = _get_base_dir()
        cfg = _load_config(base_dir)
        teams_entries = _get_coach_teams(cfg)
        entry = next(
            (t for t in teams_entries if t["slug"] == slug),
            {"slug": slug, "label": slug, "team_file": "team.json"},
        )
        team_data = _load_team_from_entry(base_dir, entry)
        current_app.config["SELECTED_TEAM_SLUG"] = team_data["slug"]
        return jsonify({"status": "ok", **team_data})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@core_home_bp.get("/api/team/<team_slug>/players")
def api_team_players(team_slug: str):
    try:
        base_dir = _get_base_dir()
        cfg = _load_config(base_dir)
        teams_entries = _get_coach_teams(cfg)
        entry = next(
            (t for t in teams_entries if t["slug"] == team_slug),
            {"slug": team_slug, "label": team_slug, "team_file": "team.json"},
        )
        return jsonify(_load_team_from_entry(base_dir, entry))
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500