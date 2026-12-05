from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class MatchStore(Protocol):
    def save(self, team_slug: str, payload: dict, ext: str = "json", prefix: str = "partita") -> Path: ...

    def load(self, team_slug: str, filename: str) -> dict: ...


class TeamStore(Protocol):
    def get_team(self, team_slug: str | None = None) -> dict: ...

    def save_team(self, team: dict, team_slug: str | None = None) -> None: ...


@dataclass(frozen=True)
class PluginContext:
    """Dipendenze esposte dal core ai plugin."""

    base_dir: Path
    team_store: TeamStore
    match_store: MatchStore
