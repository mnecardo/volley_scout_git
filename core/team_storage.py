import json
import sqlite3
from datetime import datetime
from pathlib import Path
from flask import current_app


def get_base_dir() -> Path:
    cfg_base = current_app.config.get("BASE_DIR")
    if cfg_base:
        return Path(cfg_base).resolve()
    return Path(__file__).resolve().parent.parent


def get_coach_db_path(base_dir: Path | None = None) -> Path:
    root = base_dir or get_base_dir()
    return root / "coach.db"


def get_team_paths(team_slug: str, base_dir: Path | None = None) -> dict[str, Path]:
    root = base_dir or get_base_dir()
    safe_slug = Path(team_slug).name
    team_dir = root / "teams" / safe_slug
    exports_dir = team_dir / "exports"
    reports_dir = team_dir / "reports"

    team_dir.mkdir(parents=True, exist_ok=True)
    exports_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    return {
        "team_dir": team_dir,
        "team_json": team_dir / "team.json",
        "exports_dir": exports_dir,
        "reports_dir": reports_dir,
    }


def list_team_saved_files(team_slug: str) -> dict[str, list[str]]:
    paths = get_team_paths(team_slug)
    exports = sorted(
        [p.name for p in paths["exports_dir"].iterdir() if p.is_file()],
        reverse=True,
    )
    reports = sorted(
        [p.name for p in paths["reports_dir"].iterdir() if p.is_file()],
        reverse=True,
    )
    return {"exports": exports, "reports": reports}


def save_team_match_file(team_slug: str, payload: dict, ext: str = "ovs.json", prefix: str = "partita") -> Path:
    paths = get_team_paths(team_slug)
    clean_ext = ext.lstrip(".")
    filename = datetime.now().strftime(f"{prefix}_%Y%m%d_%H%M%S.{clean_ext}")
    out_path = paths["exports_dir"] / filename
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return out_path


def load_team_match_file(team_slug: str, filename: str) -> dict:
    paths = get_team_paths(team_slug)
    safe_name = Path(filename).name
    target = paths["exports_dir"] / safe_name
    if not target.exists():
        raise FileNotFoundError(f"File non trovato in {paths['exports_dir']}: {safe_name}")
    with target.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_team_report_file(team_slug: str, content: str, ext: str = "html", prefix: str = "report") -> Path:
    paths = get_team_paths(team_slug)
    clean_ext = ext.lstrip(".")
    filename = datetime.now().strftime(f"{prefix}_%Y%m%d_%H%M%S.{clean_ext}")
    out_path = paths["reports_dir"] / filename
    with out_path.open("w", encoding="utf-8") as f:
        f.write(content)
    return out_path


def record_match_in_coach_db(team_slug: str, team_name: str, opponent_name: str, match_payload: dict) -> None:
    db_path = get_coach_db_path()
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute("""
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
    cur.execute(
        """
        INSERT INTO matches (team_slug, match_date, team_name, opponent_name, match_data, synced)
        VALUES (?, ?, ?, ?, ?, 0)
        """,
        (
            team_slug,
            datetime.now().isoformat(timespec="seconds"),
            team_name,
            opponent_name,
            json.dumps(match_payload, ensure_ascii=False),
        ),
    )
    conn.commit()
    conn.close()