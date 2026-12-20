import json
import sqlite3
from pathlib import Path
from flask import Flask, request


def create_app():
    base_dir = Path(__file__).resolve().parent.parent
    app = Flask(
        __name__,
        static_folder=str(base_dir / "static"),
        template_folder=str(base_dir / "templates"),
    )

    @app.after_request
    def prevent_stale_content(response):
        if (
            request.path.startswith("/static/")
            or response.headers.get("Content-Type", "").startswith("text/html")
        ):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

    # 1. Caricamento configurazione globale (dati coach, teams, plugins)
    config_path = base_dir / "config.json"
    if config_path.exists():
        with config_path.open("r", encoding="utf-8") as f:
            loaded_cfg = json.load(f)
            app.config["GLOBAL_CONFIG"] = loaded_cfg if isinstance(loaded_cfg, dict) else {}
    else:
        app.config["GLOBAL_CONFIG"] = {
            "coach": {"name": "Martino Cazzorla", "role": "Coach"},
            "teams": ["u17m"],
            "plugins": ["scouting", "coach", "calendar_mod"],
        }

    cfg = app.config["GLOBAL_CONFIG"]
    app.config["BASE_DIR"] = str(base_dir)
    app.config["TEAMS_DIR"] = str(base_dir / "teams")

    # 2. Preparazione cartelle per ciascuna squadra configurata
    raw_teams = cfg.get("teams")
    team_slugs = (
        [str(t).strip() for t in raw_teams if str(t).strip()]
        if isinstance(raw_teams, list) and raw_teams
        else ["u17m"]
    )

    for slug in team_slugs:
        safe_slug = Path(slug).name
        team_dir = base_dir / "teams" / safe_slug
        team_dir.mkdir(parents=True, exist_ok=True)
        (team_dir / "exports").mkdir(parents=True, exist_ok=True)
        (team_dir / "reports").mkdir(parents=True, exist_ok=True)

    default_slug = Path(team_slugs[0]).name
    default_team_dir = base_dir / "teams" / default_slug
    app.config["TEAM_DIR"] = str(default_team_dir)
    app.config["TEAM_JSON"] = str(default_team_dir / "team.json")
    app.config["EXPORTS_DIR"] = str(default_team_dir / "exports")
    app.config["REPORTS_DIR"] = str(default_team_dir / "reports")

    # 3. Database SQLite UNICO dell'allenatore nella root del progetto
    db_name = str(cfg.get("coach_db") or "coach.db").strip() or "coach.db"
    db_path = base_dir / db_name
    app.config["DB_PATH"] = str(db_path)
    app.config["COACH_DB_PATH"] = str(db_path)

    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            team_slug TEXT NOT NULL,
            match_date TEXT NOT NULL,
            team_name TEXT NOT NULL,
            opponent_name TEXT,
            match_data TEXT NOT NULL,
            synced INTEGER DEFAULT 0
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS player_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            team_slug TEXT NOT NULL,
            player_number INTEGER NOT NULL,
            player_name TEXT NOT NULL,
            set_number INTEGER NOT NULL,
            note_text TEXT NOT NULL,
            timestamp TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS schedule (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            team_slug TEXT NOT NULL,
            event_date TEXT NOT NULL,
            event_time TEXT,
            event_type TEXT NOT NULL,
            title TEXT NOT NULL,
            notes TEXT
        )
    """)
    conn.commit()
    conn.close()

    # 4. Registrazione rotta principale del Core (/)
    try:
        from core.home_routes import core_home_bp
        app.register_blueprint(core_home_bp)
    except ImportError:
        pass

    # 5. Registrazione dinamica dei plugin (Plug & Play)
    enabled_plugins = cfg.get("plugins", [])

    if "scouting" in enabled_plugins:
        from plugins.scouting.routes import scouting_bp
        app.register_blueprint(scouting_bp)

    if "coach" in enabled_plugins:
        try:
            from plugins.coach.routes import coach_bp
            app.register_blueprint(coach_bp)
        except ImportError:
            pass

    if "calendar_mod" in enabled_plugins:
        try:
            from plugins.calendar_mod.routes import calendar_bp
            app.register_blueprint(calendar_bp)
        except ImportError:
            pass

    return app