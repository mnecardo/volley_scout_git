import json
import os
import sqlite3
from flask import Flask


def create_app():
    base_dir = os.path.dirname(os.path.dirname(__file__))
    app = Flask(__name__, static_folder=os.path.join(base_dir, "static"),
                template_folder=os.path.join(base_dir, "templates"))

    config_path = os.path.join(base_dir, "config.json")
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as config_file:
            app.config["GLOBAL_CONFIG"] = json.load(config_file)
    else:
        app.config["GLOBAL_CONFIG"] = {"active_team": "U17M", "plugins": ["scouting"]}

    config = app.config["GLOBAL_CONFIG"]
    active_team = str(config.get("active_team", "U17M"))
    teams_dir = os.path.join(base_dir, "teams")
    # Resolve folder spelling/case so config remains portable across OSes.
    if os.path.isdir(teams_dir):
        matches = [name for name in os.listdir(teams_dir) if name.casefold() == active_team.casefold()]
        if matches:
            active_team = matches[0]
    team_dir = os.path.join(teams_dir, active_team)
    app.config["TEAM_DIR"] = team_dir
    app.config["TEAM_JSON"] = os.path.join(team_dir, "team.json")
    app.config["DB_PATH"] = os.path.join(team_dir, "scout.db")
    os.makedirs(team_dir, exist_ok=True)

    with sqlite3.connect(app.config["DB_PATH"]) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT, match_date TEXT NOT NULL,
            team_name TEXT NOT NULL, opponent_name TEXT, match_data TEXT NOT NULL,
            synced INTEGER DEFAULT 0)""")
        connection.execute("""CREATE TABLE IF NOT EXISTS player_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, player_number INTEGER NOT NULL,
            player_name TEXT NOT NULL, set_number INTEGER NOT NULL,
            note_text TEXT NOT NULL, timestamp TEXT NOT NULL)""")

    for plugin in config.get("plugins", []):
        if plugin == "scouting":
            from plugins.scouting.routes import scouting_bp
            app.register_blueprint(scouting_bp)
        elif plugin == "coach":
            from plugins.coach.routes import coach_bp
            app.register_blueprint(coach_bp)
        elif plugin == "calendar_mod":
            from plugins.calendar_mod.routes import calendar_bp
            app.register_blueprint(calendar_bp)

    return app
