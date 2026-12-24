"""Versioned, bounded JSON profile with atomic writes and safe recovery."""
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from chessgame.game.session import GameConfig

SCHEMA_VERSION = 1
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_RECORDS = 5000
THEMES = ("sage", "wood", "blue")


@dataclass(frozen=True)
class Preferences:
    language: str = "pt"
    theme: str = "sage"
    hints: bool = True
    autosave: bool = True

    def __post_init__(self):
        if self.language not in ("pt", "en") or self.theme not in THEMES:
            raise ValueError("Invalid language or theme.")
        if type(self.hints) is not bool or type(self.autosave) is not bool:
            raise ValueError("Invalid preference.")


@dataclass
class Profile:
    preferences: Preferences = field(default_factory=Preferences)
    config: GameConfig = field(default_factory=lambda: GameConfig(mode="computer"))
    records: dict = field(default_factory=dict)
    checkpoint: dict | None = None


def default_directory():
    override = os.environ.get("CHESSGAME_DATA_DIR")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")) / "ChessGame"
    if __import__("sys").platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "ChessGame"
    return Path(os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")) / "chessgame"


def _record_valid(record):
    return (isinstance(record, dict) and set(record) == {"mode", "difficulty", "human_color", "winner", "reason", "plies", "finished_at"} and record.get("mode") in ("local", "computer")
            and record.get("difficulty") in ("easy", "medium", "hard")
            and record.get("human_color") in ("white", "black")
            and record.get("winner") in ("white", "black", None)
            and "winner" in record and type(record.get("plies")) is int
            and 0 <= record["plies"] <= 10000
            and isinstance(record.get("finished_at"), str) and len(record["finished_at"]) <= 40
            and isinstance(record.get("reason"), str) and len(record["reason"]) <= 64)


class ProfileStore:
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory is not None else default_directory()
        self.path = self.directory / "profile.json"
        self.warning = False
        self.read_only = False

    def load(self):
        self.warning = False
        self.read_only = False
        try:
            if not self.path.exists():
                return Profile()
            with self.path.open("rb") as file:
                raw = file.read(MAX_FILE_BYTES + 1)
            if len(raw) > MAX_FILE_BYTES:
                raise ValueError("Profile too large")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("Invalid profile")
            if data.get("version") != SCHEMA_VERSION:
                # Never overwrite data from a newer or unknown app version.
                self.warning = self.read_only = True
                return Profile()
            preferences = Preferences(**data["preferences"])
            config = GameConfig(**data["config"])
            records = data["records"]
            checkpoint = data.get("checkpoint")
            if not isinstance(records, dict) or len(records) > MAX_RECORDS:
                raise ValueError("Invalid records")
            if not all(isinstance(k, str) and len(k) <= 80 and _record_valid(v) for k, v in records.items()):
                raise ValueError("Invalid record data")
            if checkpoint is not None and not isinstance(checkpoint, dict):
                raise ValueError("Invalid checkpoint")
            return Profile(preferences, config, records, checkpoint)
        except OSError:
            self.warning = self.read_only = True
            return Profile()
        except (ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
            self.warning = True
            # Preserve the damaged original, so the user can inspect/recover it.
            try:
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
                os.replace(self.path, self.directory / f"profile.corrupt-{stamp}.json")
            except OSError:
                self.read_only = True
            return Profile()

    def save(self, profile):
        if self.read_only:
            raise OSError("Profile is read-only.")
        data = {"version": SCHEMA_VERSION, "preferences": asdict(profile.preferences),
                "config": asdict(profile.config), "records": profile.records,
                "checkpoint": profile.checkpoint}
        encoded = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        if len(encoded) > MAX_FILE_BYTES:
            raise ValueError("Profile too large.")
        self.directory.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.directory, prefix=".profile-", suffix=".tmp", delete=False) as handle:
                temp = Path(handle.name)
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)


def record_finished(profile, session, game_id):
    """Upsert one result per game. Calling again is idempotent."""
    outcome = session.board.outcome
    if outcome is None:
        return profile.records.pop(game_id, None) is not None
    old = profile.records.get(game_id)
    data = {"mode": session.config.mode, "difficulty": session.config.difficulty,
            "human_color": session.config.human_color, "winner": outcome.winner,
            "reason": outcome.reason, "plies": len(session.history)}
    if old and all(old.get(k) == v for k, v in data.items()):
        return False
    data["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    profile.records[game_id] = data
    if len(profile.records) > MAX_RECORDS:
        oldest = min(profile.records, key=lambda key: profile.records[key]["finished_at"])
        del profile.records[oldest]
    return True


def summarize(profile):
    records = list(profile.records.values())
    cpu = [r for r in records if r["mode"] == "computer"]
    local = [r for r in records if r["mode"] == "local"]
    def cpu_counts(rows):
        wins = sum(r["winner"] == r["human_color"] for r in rows)
        draws = sum(r["winner"] is None for r in rows)
        return {"games": len(rows), "wins": wins, "draws": draws, "losses": len(rows)-wins-draws}
    return {
        "total": len(records), "plies": sum(r["plies"] for r in records),
        "computer": cpu_counts(cpu), "local": {"games": len(local),
            "white": sum(r["winner"] == "white" for r in local),
            "black": sum(r["winner"] == "black" for r in local),
            "draws": sum(r["winner"] is None for r in local)},
        "levels": {level: cpu_counts([r for r in cpu if r["difficulty"] == level])
                   for level in ("easy", "medium", "hard")},
        "recent": sorted(records, key=lambda r: r["finished_at"], reverse=True)[:5],
    }
