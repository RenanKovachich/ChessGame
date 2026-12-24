"""Headless board, transactional moves, legality and game outcomes.

Temporary moves are transactional: occupancy, coordinates, flags, turn, and
clocks are restored even if the legality check raises an exception.
"""
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass

from .square import Square
from .pieces import Rook, Bishop, Knight, King, Pawn, PIECE_TYPES
from .geometry import (
    index_of, KING_TARGETS, KNIGHT_TARGETS, ORTHOGONAL_RAYS,
    DIAGONAL_RAYS, PAWN_TARGETS,
)


@dataclass(frozen=True)
class Move:
    origin: tuple[int, int]
    target: tuple[int, int]
    promotion: str | None = None


@dataclass(frozen=True)
class Outcome:
    reason: str
    winner: str | None = None


PROMOTIONS = ("Q", "R", "B", "N")
COLORS = ("white", "black")
INITIAL_CONFIG = (
    ("bR", "bN", "bB", "bQ", "bK", "bB", "bN", "bR"),
    ("bP",) * 8,
    ("",) * 8, ("",) * 8, ("",) * 8, ("",) * 8,
    ("wP",) * 8,
    ("wR", "wN", "wB", "wQ", "wK", "wB", "wN", "wR"),
)


def opposite(color):
    if color not in COLORS:
        raise ValueError(f"Invalid color: {color}")
    return "black" if color == "white" else "white"


class Board:
    """Single-game rules state.

    Use move_piece() and claim_draw() for committed actions. Squares and
    pieces are exposed for inspection; direct mutation is reserved for test
    fixtures, which must call reset_history() to invalidate caches.
    """

    def __init__(self):
        self._simulation_depth = 0
        self._legal_cache = {}
        self._undo_stack = []
        self.revision = 0
        self.turn = "white"
        self.en_passant_target = None
        self.halfmove_clock = 0
        self.fullmove_number = 1
        self.outcome = None
        self.config = INITIAL_CONFIG
        self.squares = self.generate_squares()
        self._setup_board()
        self.position_counts = Counter({self.position_key(): 1})
        self.outcome = self.evaluate_outcome()

    def generate_squares(self):
        return [
            Square(x, y)
            for y in range(8) for x in range(8)
        ]

    def get_square_from_pos(self, pos):
        index = index_of(pos)
        return self.squares[index] if index is not None else None

    def get_piece_from_pos(self, pos):
        square = self.get_square_from_pos(pos)
        return square.occupying_piece if square is not None else None

    def _setup_board(self):
        for square in self.squares:
            square.occupying_piece = None
        for y, row in enumerate(self.config):
            for x, code in enumerate(row):
                if code:
                    color = "white" if code[0] == "w" else "black"
                    self.get_square_from_pos((x, y)).occupying_piece = PIECE_TYPES[code[1]](
                        (x, y), color
                    )

    def pieces(self, color=None):
        return [
            square.occupying_piece for square in self.squares
            if square.occupying_piece is not None
            and (color is None or square.occupying_piece.color == color)
        ]

    def _king(self, color):
        kings = [p for p in self.pieces(color) if isinstance(p, King)]
        if len(kings) != 1:
            raise ValueError(f"Position must contain exactly one {color} king.")
        return kings[0]

    def is_square_attacked(self, pos, by_color):
        index = index_of(pos)
        if index is None or by_color not in COLORS:
            return False
        squares = self.squares
        # Reverse the attack geometry to locate potential pawn sources.
        for origins, notation in (
            (PAWN_TARGETS[opposite(by_color)][index], "P"),
            (KNIGHT_TARGETS[index], "N"),
            (KING_TARGETS[index], "K"),
        ):
            for source in origins:
                piece = squares[source].occupying_piece
                if piece is not None and piece.color == by_color and piece.notation == notation:
                    return True
        for rays, notation in ((ORTHOGONAL_RAYS[index], "R"), (DIAGONAL_RAYS[index], "B")):
            for ray in rays:
                for source in ray:
                    piece = squares[source].occupying_piece
                    if piece is not None:
                        if piece.color == by_color and piece.notation in (notation, "Q"):
                            return True
                        break
        return False

    def is_in_check(self, color):
        return self.is_square_attacked(self._king(color).pos, opposite(color))

    def is_en_passant(self, pawn, target):
        if (not isinstance(pawn, Pawn) or pawn.color != self.turn
                or index_of(target) is None or tuple(target) != self.en_passant_target):
            return False
        x, y = target
        if (abs(x - pawn.x) != 1 or y != pawn.y + pawn.direction
                or pawn.y != (3 if pawn.color == "white" else 4)
                or self.get_piece_from_pos(target) is not None):
            return False
        victim = self.get_piece_from_pos((x, pawn.y))
        return isinstance(victim, Pawn) and victim.color == opposite(pawn.color)

    def _castle_right(self, king, target):
        if not isinstance(king, King):
            return False
        home = 7 if king.color == "white" else 0
        if king.has_moved or king.pos != (4, home):
            return False
        if target not in ((2, home), (6, home)):
            return False
        rook = self.get_piece_from_pos((0 if target[0] == 2 else 7, home))
        return isinstance(rook, Rook) and rook.color == king.color and not rook.has_moved

    def can_castle(self, king, target):
        if not self._castle_right(king, target):
            return False
        home = king.y
        between = (1, 2, 3) if target[0] == 2 else (5, 6)
        if any(self.get_piece_from_pos((x, home)) is not None for x in between):
            return False
        if self.is_in_check(king.color):
            return False
        transit = (3 if target[0] == 2 else 5, home)
        # Check with the king actually removed from its original square.
        with self.simulate(Move(king.pos, transit)):
            if self.is_in_check(king.color):
                return False
        with self.simulate(Move(king.pos, target)):
            return not self.is_in_check(king.color)

    def _candidate_moves(self, piece):
        for square in piece.get_moves(self):
            if isinstance(piece, Pawn) and square.y in (0, 7):
                for promotion in PROMOTIONS:
                    yield Move(piece.pos, square.pos, promotion)
            else:
                yield Move(piece.pos, square.pos)
        if isinstance(piece, King):
            for target_x in (2, 6):
                target = (target_x, piece.y)
                if self.can_castle(piece, target):
                    yield Move(piece.pos, target)

    def legal_moves_for(self, piece):
        if piece is None or self.get_piece_from_pos(piece.pos) is not piece:
            return []
        origin = piece.pos
        # Cached moves are valid only for the committed position, not while
        # exploring a speculative move tree. Return copies to protect cache.
        cacheable = self._simulation_depth == 0
        if cacheable and origin in self._legal_cache:
            return list(self._legal_cache[origin])
        king_pos = self._king(piece.color).pos
        enemy = opposite(piece.color)
        output = []
        for move in self._candidate_moves(piece):
            with self.simulate(move):
                check_pos = move.target if isinstance(piece, King) else king_pos
                if not self.is_square_attacked(check_pos, enemy):
                    output.append(move)
        if cacheable:
            self._legal_cache[origin] = tuple(output)
        return output

    def legal_moves(self, color=None):
        color = self.turn if color is None else color
        if color not in COLORS:
            raise ValueError(f"Invalid color: {color}")
        return [move for piece in self.pieces(color) for move in self.legal_moves_for(piece)]

    def _apply(self, move):
        """Apply an already-generated candidate. Return the precise undo record.

        This private primitive is only used by simulations and the validated
        commit path. It does not alter repetition history or UI state.
        """
        origin = self.get_square_from_pos(move.origin)
        target = self.get_square_from_pos(move.target)
        if origin is None or target is None or origin is target:
            raise ValueError("Invalid move coordinates.")
        piece = origin.occupying_piece
        if piece is None:
            raise ValueError("Origin is empty.")
        captured = target.occupying_piece
        if captured is not None and (captured.color == piece.color or isinstance(captured, King)):
            raise ValueError("Cannot capture a friendly piece or a king.")
        squares = {origin.pos: origin, target.pos: target}
        moving = [piece]
        ep_victim = None
        rook_from = rook_to = rook = None
        is_pawn = isinstance(piece, Pawn)
        if is_pawn and captured is None and origin.x != target.x:
            if not self.is_en_passant(piece, target.pos):
                raise ValueError("Invalid en passant move.")
            ep_victim = self.get_square_from_pos((target.x, origin.y))
            captured = ep_victim.occupying_piece
            squares[ep_victim.pos] = ep_victim
        if isinstance(piece, King) and abs(origin.x - target.x) == 2:
            if not self._castle_right(piece, target.pos):
                raise ValueError("Invalid castling move.")
            rook_from = self.get_square_from_pos((0 if target.x == 2 else 7, origin.y))
            rook_to = self.get_square_from_pos((3 if target.x == 2 else 5, origin.y))
            rook = rook_from.occupying_piece
            if rook_to.occupying_piece is not None:
                raise ValueError("Castling path blocked.")
            squares.update({rook_from.pos: rook_from, rook_to.pos: rook_to})
            moving.append(rook)
        if is_pawn and target.y in (0, 7):
            if move.promotion not in PROMOTIONS:
                raise ValueError("Promotion requires Q, R, B or N.")
        elif move.promotion is not None:
            raise ValueError("Promotion applies only to a pawn on the last rank.")

        undo = (
            [(square, square.occupying_piece) for square in squares.values()],
            [(p, p.pos, p.has_moved) for p in moving],
            self.turn, self.en_passant_target, self.halfmove_clock, self.fullmove_number,
        )
        try:
            origin.occupying_piece = None
            if ep_victim is not None:
                ep_victim.occupying_piece = None
            piece.set_position(target.pos)
            piece.has_moved = True
            target.occupying_piece = piece
            if rook is not None:
                rook_from.occupying_piece = None
                rook.set_position(rook_to.pos)
                rook.has_moved = True
                rook_to.occupying_piece = rook
            if move.promotion:
                promoted = PIECE_TYPES[move.promotion](target.pos, piece.color)
                promoted.has_moved = True
                target.occupying_piece = promoted
            self.en_passant_target = None
            if is_pawn and abs(origin.y - target.y) == 2:
                self.en_passant_target = (origin.x, (origin.y + target.y) // 2)
            self.halfmove_clock = 0 if is_pawn or captured is not None else self.halfmove_clock + 1
            if piece.color == "black":
                self.fullmove_number += 1
            self.turn = opposite(piece.color)
        except BaseException:
            self._undo(undo)
            raise
        return undo

    def _undo(self, undo):
        squares, pieces, self.turn, self.en_passant_target, self.halfmove_clock, self.fullmove_number = undo
        for square, occupant in squares:
            square.occupying_piece = occupant
        for piece, pos, has_moved in pieces:
            piece.set_position(pos)
            piece.has_moved = has_moved

    @contextmanager
    def simulate(self, move):
        """Temporarily apply a generated candidate, always restoring state.

        Used for rule checking and search; not a public move-validation path.
        For real moves, use move_piece(), which validates full legality.
        """
        self._simulation_depth += 1
        try:
            undo = self._apply(move)
            try:
                yield
            finally:
                self._undo(undo)
        finally:
            self._simulation_depth -= 1

    def move_piece(self, origin, target, promotion=None):
        if self.outcome is not None or self._simulation_depth:
            return False
        source_square = self.get_square_from_pos(origin)
        dest_square = self.get_square_from_pos(target)
        if source_square is None or dest_square is None:
            return False
        piece = source_square.occupying_piece
        if piece is None or piece.color != self.turn:
            return False
        if promotion is not None:
            if not isinstance(promotion, str):
                return False
            promotion = promotion.upper()
        # Programmatic callers can omit the promotion (queen by default).
        # The graphical controller asks explicitly before calling this method.
        if isinstance(piece, Pawn) and dest_square.y in (0, 7) and promotion is None:
            promotion = "Q"
        candidate = Move(source_square.pos, dest_square.pos, promotion)
        if candidate not in self.legal_moves_for(piece):
            return False

        undo = self._apply(candidate)
        old_cache = self._legal_cache
        self._legal_cache = {}
        key = None
        counted = False
        try:
            key = self.position_key()
            self.position_counts[key] += 1
            counted = True
            outcome = self.evaluate_outcome()
        except BaseException:
            if counted:
                self.position_counts[key] -= 1
                if self.position_counts[key] <= 0:
                    del self.position_counts[key]
            self._undo(undo)
            self._legal_cache = old_cache
            raise
        self._undo_stack.append((undo, key, self.outcome))
        self.outcome = outcome
        self.revision += 1
        return True

    def undo_last_move(self):
        """Restore the exact state preceding the last committed move."""
        if self._simulation_depth or not self._undo_stack:
            return False
        undo, key, previous_outcome = self._undo_stack.pop()
        self.position_counts[key] -= 1
        if self.position_counts[key] <= 0:
            del self.position_counts[key]
        self._undo(undo)
        self.outcome = previous_outcome
        self._legal_cache.clear()
        self.revision += 1
        return True

    def finish(self, reason, winner=None):
        """Record a result external to the position (clock, resignation, PGN)."""
        if (self._simulation_depth or self.outcome is not None
                or reason not in ("timeout", "timeout_draw", "resignation", "recorded_result")
                or winner not in (None, *COLORS)
                or (reason in ("timeout", "resignation") and winner is None)
                or (reason == "timeout_draw" and winner is not None)):
            return False
        self.outcome = Outcome(reason, winner)
        self.revision += 1
        return True

    def is_in_checkmate(self, color):
        return self.is_in_check(color) and not self.legal_moves(color)

    def is_stalemate(self, color=None):
        color = self.turn if color is None else color
        return not self.is_in_check(color) and not self.legal_moves(color)

    def insufficient_material(self):
        """Standard material-only dead positions (not all possible blocked positions)."""
        remaining = [p for p in self.pieces() if not isinstance(p, King)]
        if not remaining:
            return True
        if len(remaining) == 1 and isinstance(remaining[0], (Bishop, Knight)):
            return True
        return bool(remaining) and all(isinstance(p, Bishop) for p in remaining) and len({
            (p.x + p.y) % 2 for p in remaining
        }) == 1

    def _castling_rights(self):
        rights = []
        for color in COLORS:
            home = 7 if color == "white" else 0
            king = self.get_piece_from_pos((4, home))
            if isinstance(king, King) and king.color == color:
                for side, x in (("Q", 2), ("K", 6)):
                    if self._castle_right(king, (x, home)):
                        rights.append((color, side))
        return tuple(rights)

    def _effective_ep_target(self):
        # Repetition compares only an actually legal en passant opportunity.
        if self.en_passant_target is None:
            return None
        for pawn in self.pieces(self.turn):
            if isinstance(pawn, Pawn) and self.is_en_passant(pawn, self.en_passant_target):
                move = Move(pawn.pos, self.en_passant_target)
                with self.simulate(move):
                    if not self.is_in_check(pawn.color):
                        return move.target
        return None

    def position_key(self):
        occupancy = tuple(
            None if s.occupying_piece is None
            else (s.occupying_piece.color, s.occupying_piece.notation)
            for s in self.squares
        )
        return occupancy, self.turn, self._castling_rights(), self._effective_ep_target()

    def reset_history(self):
        """Reinitialize repetition history after constructing a test position."""
        if self._simulation_depth:
            raise RuntimeError("Cannot reset history during a simulation.")
        self._legal_cache.clear()
        self._undo_stack.clear()
        self.position_counts = Counter({self.position_key(): 1})
        self.outcome = self.evaluate_outcome()
        self.revision += 1

    def evaluate_outcome(self):
        # Checkmate takes precedence over automatic 75-move draw.
        if not self.legal_moves():
            if self.is_in_check(self.turn):
                return Outcome("checkmate", opposite(self.turn))
            return Outcome("stalemate")
        if self.insufficient_material():
            return Outcome("insufficient_material")
        if self.position_counts[self.position_key()] >= 5:
            return Outcome("fivefold_repetition")
        if self.halfmove_clock >= 150:
            return Outcome("seventyfive_moves")
        return None

    def draw_claim_reason(self, move=None):
        if self.outcome is not None:
            return None
        if move is None:
            if self.position_counts[self.position_key()] >= 3:
                return "threefold_repetition"
            if self.halfmove_clock >= 100:
                return "fifty_moves"
            return None
        if not isinstance(move, Move) or move not in self.legal_moves():
            return None
        # Intent is announced without playing the move or mutating history.
        with self.simulate(move):
            if self.position_counts[self.position_key()] + 1 >= 3:
                return "threefold_repetition"
            if self.halfmove_clock >= 100:
                return "fifty_moves"
        return None

    def claim_draw(self, move=None):
        if self._simulation_depth:
            return False
        reason = self.draw_claim_reason(move)
        if reason is None:
            return False
        self.outcome = Outcome(reason)
        self.revision += 1
        return True

