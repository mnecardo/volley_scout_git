import os
import json
import sqlite3
from flask import Flask

def create_app():
    app = Flask(__name__, static_folder="../static", template_folder="../templates")
    
    # 1. Caricamento configurazione globale
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            app.config["GLOBAL_CONFIG"] = json.load(f)
    else:
        app.config["GLOBAL_CONFIG"] = {"active_team": "u17m", "plugins": ["scouting", "coach", "calendar_mod"]}

    # 2. Isolamento Multi-Team
    active_team = app.config["GLOBAL_CONFIG"].get("active_team", "u17m")
    team_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "teams", active_team)
    app.config["TEAM_DIR"] = team_dir
    app.config["TEAM_JSON"] = os.path.join(team_dir, "team.json")
    app.config["DB_PATH"] = os.path.join(team_dir, "scout.db")

    # 3. Inizializzazione Database SQLite Locale per il Team
    os.makedirs(team_dir, exist_ok=True)
    conn = sqlite3.connect(app.config["DB_PATH"])
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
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
            player_number INTEGER NOT NULL,
            player_name TEXT NOT NULL,
            set_number INTEGER NOT NULL,
            note_text TEXT NOT NULL,
            timestamp TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

    # 4. Registrazione Dinamica dei Plugin (Plug & Play)
    enabled_plugins = app.config["GLOBAL_CONFIG"].get("plugins", [])
    
    if "scouting" in enabled_plugins:
        from plugins.scouting.routes import scouting_bp
        app.register_blueprint(scouting_bp)
        
    if "coach" in enabled_plugins:
        from plugins.coach.routes import coach_bp
        app.register_blueprint(coach_bp)
        
    if "calendar_mod" in enabled_plugins:
        from plugins.calendar_mod.routes import calendar_bp
        app.register_blueprint(calendar_bp)

    return app