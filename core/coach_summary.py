import json
import sqlite3
from pathlib import Path
from flask import current_app


def _base_dir() -> Path:
    cfg_base = current_app.config.get("BASE_DIR")
    if cfg_base:
        return Path(cfg_base).resolve()
    return Path(__file__).resolve().parent.parent


def _read_config(base_dir: Path) -> dict:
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


def _extract_team_entries(cfg: dict) -> list[dict]:
    coach_obj = cfg.get("coach") if isinstance(cfg.get("coach"), dict) else {}
    raw_teams = coach_obj.get("teams")
    if not isinstance(raw_teams, list):
        raw_teams = cfg.get("teams")
    if not isinstance(raw_teams, list):
        return []

    entries: list[dict] = []
    for item in raw_teams:
        if isinstance(item, dict):
            slug = str(item.get("slug") or "").strip()
            if not slug:
                continue
            entries.append({
                "slug": slug,
                "label": str(item.get("label") or slug).strip(),
                "team_file": str(item.get("team_file") or "team.json").strip(),
            })
        elif isinstance(item, str) and item.strip():
            slug = item.strip()
            entries.append({
                "slug": slug,
                "label": slug,
                "team_file": "team.json",
            })
    return entries


def _db_stats_by_team(db_path: Path) -> dict[str, dict[str, int]]:
    stats: dict[str, dict[str, int]] = {}
    if not db_path.exists():
        return stats

    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()

    def _ensure(slug: str) -> dict[str, int]:
        return stats.setdefault(slug, {"matches": 0, "notes": 0, "schedule_events": 0})

    for table, col in [("matches", "matches"), ("player_notes", "notes"), ("schedule", "schedule_events")]:
        try:
            for slug, cnt in cur.execute(f"SELECT team_slug, COUNT(*) FROM {table} GROUP BY team_slug"):
                _ensure(str(slug))[col] = int(cnt)
        except sqlite3.OperationalError:
            pass

    conn.close()
    return stats


def build_coach_summary() -> dict:
    base_dir = _base_dir()
    cfg = _read_config(base_dir)

    coach_raw = cfg.get("coach") if isinstance(cfg.get("coach"), dict) else {}
    coach_info = {
        "id": str(coach_raw.get("id") or "MARTINO_CAZZORLA").strip(),
        "name": str(coach_raw.get("name") or "Martino Cazzorla").strip(),
        "role": str(coach_raw.get("role") or "Coach").strip(),
        "usb_id": str(coach_raw.get("usb_id") or "").strip(),
    }

    team_entries = _extract_team_entries(cfg)

    db_name = str(cfg.get("coach_db") or "coach.db").strip() or "coach.db"
    db_path = base_dir / db_name
    db_by_team = _db_stats_by_team(db_path)

    teams_summary = []
    total_players = 0
    total_notes = 0
    total_exports = 0
    total_reports = 0

    for entry in team_entries:
        slug = Path(entry["slug"]).name
        team_filename = Path(entry.get("team_file") or "team.json").name
        team_dir = base_dir / "teams" / slug
        team_json = team_dir / team_filename
        exports_dir = team_dir / "exports"
        reports_dir = team_dir / "reports"

        team_name = entry.get("label") or slug
        players_count = 0
        roster_notes_count = 0

        if team_json.exists():
            with team_json.open("r", encoding="utf-8") as f:
                t_data = json.load(f)
            if isinstance(t_data, dict):
                team_name = str(t_data.get("team_name") or entry.get("label") or slug)
                players = t_data.get("players") if isinstance(t_data.get("players"), list) else []
                players_count = len(players)
                roster_notes_count = sum(
                    len(p.get("notes", [])) for p in players if isinstance(p, dict)
                )

        exports_count = len([p for p in exports_dir.iterdir() if p.is_file()]) if exports_dir.exists() else 0
        reports_count = len([p for p in reports_dir.iterdir() if p.is_file()]) if reports_dir.exists() else 0

        t_db = db_by_team.get(slug, {"matches": 0, "notes": 0, "schedule_events": 0})
        notes_count = max(roster_notes_count, t_db["notes"])

        total_players += players_count
        total_notes += notes_count
        total_exports += exports_count
        total_reports += reports_count

        teams_summary.append({
            "slug": slug,
            "label": entry.get("label") or slug,
            "team_name": team_name,
            "team_file": team_filename,
            "players_count": players_count,
            "notes_count": notes_count,
            "matches_count": t_db["matches"],
            "schedule_count": t_db["schedule_events"],
            "exports_count": exports_count,
            "reports_count": reports_count,
        })

    default_team = teams_summary[0]["slug"] if teams_summary else ""

    return {
        "coach": coach_info,
        "coach_name": coach_info["name"],
        "coach_role": coach_info["role"],
        "default_team": default_team,
        "db_file": db_name,
        "db_exists": db_path.exists(),
        "totals": {
            "teams": len(teams_summary),
            "players": total_players,
            "notes": total_notes,
            "matches": sum(item["matches_count"] for item in teams_summary),
            "schedule_events": sum(item["schedule_count"] for item in teams_summary),
            "exports": total_exports,
            "reports": total_reports,
        },
        "teams": teams_summary,
        "plugins": cfg.get("plugins", []),
    }