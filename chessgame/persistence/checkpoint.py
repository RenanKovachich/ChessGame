"""Resume snapshots replay legal moves; no pickle or executable data."""
from dataclasses import asdict, replace
from math import isfinite
from chessgame.engine import Move
from chessgame.game.clock import ChessClock, ClockSnapshot
from chessgame.game.session import GameConfig, GameSession

MAX_PLIES = 1200


def _clock(value):
    if not isinstance(value, dict) or set(value) != {"white", "black", "active"}:
        raise ValueError("Invalid clock snapshot.")
    for key in ("white", "black"):
        v = value[key]
        if type(v) not in (int, float) or not isfinite(v) or not 0 <= v <= 10000000:
            raise ValueError("Invalid clock value.")
    if value["active"] not in ("white", "black", None):
        raise ValueError("Invalid clock turn.")
    return ClockSnapshot(**value)


def encode_session(session, game_id, tracked=True):
    if session.board.outcome is not None or len(session.history) > MAX_PLIES:
        return None
    return {"version": 1, "game_id": game_id, "tracked": tracked,
            "config": asdict(session.config),
            "moves": [{"origin": list(r.move.origin), "target": list(r.move.target),
                       "promotion": r.move.promotion, "clock": asdict(r.clock_before)}
                      for r in session.history],
            "clock": asdict(session.clock.snapshot())}


def _square(value):
    if not isinstance(value, list) or len(value) != 2 or any(type(v) is not int or not 0 <= v < 8 for v in value):
        raise ValueError("Invalid square.")
    return tuple(value)


def decode_session(data):
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Invalid checkpoint.")
    game_id, tracked = data.get("game_id"), data.get("tracked")
    if not isinstance(game_id, str) or not 1 <= len(game_id) <= 80 or type(tracked) is not bool:
        raise ValueError("Invalid game ID.")
    config = GameConfig(**data["config"])
    moves = data["moves"]
    if not isinstance(moves, list) or len(moves) > MAX_PLIES:
        raise ValueError("Invalid move list.")
    # Replay with no timer so validation cannot consume the saved time.
    session = GameSession(GameConfig(mode=config.mode, human_color=config.human_color,
                                     difficulty=config.difficulty))
    for item in moves:
        if not isinstance(item, dict):
            raise ValueError("Invalid saved move.")
        promo = item.get("promotion")
        if promo not in (None, "Q", "R", "B", "N"):
            raise ValueError("Invalid promotion.")
        move = Move(_square(item["origin"]), _square(item["target"]), promo)
        before = _clock(item["clock"])
        if before.active != (session.board.turn if config.seconds is not None else None):
            raise ValueError("Incorrect clock history.")
        if not session.play(move):
            raise ValueError("Illegal saved move.")
        session.history[-1] = replace(session.history[-1], clock_before=before)
    if session.board.outcome:
        raise ValueError("Checkpoint already finished.")
    snapshot = _clock(data["clock"])
    if snapshot.active not in (None, session.board.turn) or (config.seconds is None and snapshot.active is not None):
        raise ValueError("Invalid clock side.")
    session.config = config
    session.clock = ChessClock(config.seconds, config.increment)
    session.clock.restore(replace(snapshot, active=None))
    return session, game_id, tracked
