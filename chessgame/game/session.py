"""Manage player mode, move history, clocks and undo around the own engine."""
from dataclasses import dataclass
from time import monotonic
from chessgame.engine import Board, Move
from chessgame.engine.board import opposite
from .clock import ChessClock, ClockSnapshot
from .notation import san_base


@dataclass(frozen=True)
class GameConfig:
    mode: str = "local"
    human_color: str = "white"
    difficulty: str = "medium"
    seconds: int | None = None
    increment: int = 0

    def __post_init__(self):
        if self.mode not in ("local", "computer") or self.human_color not in ("white", "black"):
            raise ValueError("Invalid game mode or player color.")
        if self.difficulty not in ("easy", "medium", "hard"):
            raise ValueError("Invalid difficulty.")
        if self.seconds is not None and (type(self.seconds) is not int or self.seconds <= 0):
            raise ValueError("Invalid time control.")
        if type(self.increment) is not int or self.increment < 0:
            raise ValueError("Invalid time increment.")


@dataclass(frozen=True)
class MoveRecord:
    move: Move
    san: str
    color: str
    clock_before: ClockSnapshot
    captured: str | None


class GameSession:
    def __init__(self, config=None, *, board=None, now=monotonic):
        self.config = config or GameConfig()
        self.board = board if board is not None else Board()
        self.history = []
        self.clock = ChessClock(self.config.seconds, self.config.increment, now=now)
        if not self.board.outcome:
            self.clock.start(self.board.turn)

    @property
    def computer_turn(self):
        return (self.config.mode == "computer" and self.board.outcome is None
                and self.board.turn != self.config.human_color)

    def tick(self):
        if self.board.outcome:
            self.clock.pause()
            return
        expired = self.clock.tick()
        if expired is not None:
            winner = opposite(expired)
            # Bare king cannot ever deliver mate. Other intricate dead-position
            # cases are not adjudicated beyond Board.insufficient_material().
            if all(p.notation == "K" for p in self.board.pieces(winner)):
                self.board.finish("timeout_draw")
            else:
                self.board.finish("timeout", winner)
            self.clock.pause()

    def play(self, move):
        self.tick()
        if self.board.outcome or not isinstance(move, Move) or move not in self.board.legal_moves():
            return False
        before = self.clock.snapshot()
        # Avoid a time race between tick and snapshot.
        if before.active and self.clock.remaining[before.active] <= 0:
            self.tick()
            return False
        turn = self.board.turn
        piece = self.board.get_piece_from_pos(move.origin)
        target = self.board.get_piece_from_pos(move.target)
        captured = target.notation if target else ("P" if piece.notation == "P"
                   and move.origin[0] != move.target[0] else None)
        san = san_base(self.board, move)
        if not self.board.move_piece(move.origin, move.target, move.promotion):
            return False
        if self.board.is_in_check(self.board.turn):
            san += "#" if self.board.outcome and self.board.outcome.reason == "checkmate" else "+"
        self.history.append(MoveRecord(move, san, turn, before, captured))
        self.clock.complete_move(turn, self.board.turn, self.board.outcome is not None)
        return True

    @property
    def can_undo(self):
        if not self.history:
            return False
        return (self.config.mode == "local" or
                any(record.color == self.config.human_color for record in self.history))

    def undo(self):
        """Local: one ply. Computer: back to before the last human move."""
        if not self.can_undo:
            return False
        while self.history:
            record = self.history[-1]
            if not self.board.undo_last_move():
                raise RuntimeError("History and board disagree.")
            self.history.pop()
            self.clock.restore(record.clock_before)
            if self.config.mode == "local" or record.color == self.config.human_color:
                break
        return True

    def claim_draw(self, move=None):
        self.tick()
        result = self.board.claim_draw(move)
        if result:
            self.clock.pause()
        return result

    def resign(self):
        self.tick()
        losing = self.config.human_color if self.config.mode == "computer" else self.board.turn
        if self.board.finish("resignation", opposite(losing)):
            self.clock.pause()
            return True
        return False

    @property
    def result(self):
        outcome = self.board.outcome
        if outcome is None:
            return "*"
        return {"white": "1-0", "black": "0-1", None: "1/2-1/2"}[outcome.winner]
