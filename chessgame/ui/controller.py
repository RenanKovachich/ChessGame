"""Translate user intentions into validated engine operations (no Pygame)."""
from chessgame.engine import Board, Move
from chessgame.engine.board import PROMOTIONS


class GameController:
    def __init__(self, board=None):
        self.board = board if board is not None else Board()
        self.selected = None
        self.selected_moves = ()
        self.pending_promotion = None
        self.claim_mode = False
        self.notice = ""
        self._observed_board = (self.board, self.board.revision)

    def _synchronize(self):
        # If a future second player/controller commits directly through
        # the engine, discard any UI selection from the old revision.
        if self._observed_board != (self.board, self.board.revision):
            self.cancel_selection()

    @property
    def highlights(self):
        self._synchronize()
        if self.selected is None or self.board.outcome is not None:
            return frozenset()
        return frozenset((self.selected, *(move.target for move in self.selected_moves)))

    @property
    def view_state(self):
        """Immutable display key: no engine simulation or graphical work."""
        self._synchronize()
        return (self.board, self.board.revision, self.board.outcome, self.selected,
                self.selected_moves, self.pending_promotion, self.claim_mode, self.notice)

    def _clear_selection(self):
        self.selected = None
        self.selected_moves = ()
        self.pending_promotion = None

    def cancel_selection(self):
        self._clear_selection()
        self.claim_mode = False
        self.notice = ""
        self._observed_board = (self.board, self.board.revision)

    def restart(self):
        self.board = Board()
        self.cancel_selection()

    def request_draw_claim(self):
        self._synchronize()
        if self.board.outcome is not None or self.pending_promotion is not None:
            return
        if self.board.claim_draw():
            self.cancel_selection()
        else:
            self.claim_mode = True
            self.notice = "Selecione o lance pretendido para reivindicar empate (Esc cancela)."

    def _submit(self, target, promotion=None):
        if self.selected is None:
            return False
        origin = self.selected
        if self.claim_mode:
            success = self.board.claim_draw(Move(origin, target, promotion))
            self.cancel_selection()
            if not success:
                self.notice = "O lance pretendido nao permite reivindicar empate."
            return success
        success = self.board.move_piece(origin, target, promotion)
        self.cancel_selection()
        return success

    def choose_promotion(self, symbol):
        self._synchronize()
        if (self.pending_promotion is None or not isinstance(symbol, str)
                or symbol.upper() not in PROMOTIONS):
            return False
        origin, target = self.pending_promotion
        if origin != self.selected:
            self.cancel_selection()
            return False
        self.pending_promotion = None
        return self._submit(target, symbol.upper())

    def select_square(self, pos):
        """Handle a board-coordinate click, not a pixel coordinate."""
        self._synchronize()
        if self.board.outcome is not None or self.pending_promotion is not None:
            return False
        square = self.board.get_square_from_pos(pos)
        if square is None:
            return False
        occupant = square.occupying_piece
        if occupant is not None and occupant.color == self.board.turn:
            if self.selected == square.pos:
                self._clear_selection()
            else:
                self.selected = square.pos
                self.selected_moves = tuple(self.board.legal_moves_for(occupant))
            return False
        if self.selected is None:
            return False
        candidates = [move for move in self.selected_moves if move.target == square.pos]
        if not candidates:
            self._clear_selection()
            return False
        if any(move.promotion for move in candidates):
            self.pending_promotion = (self.selected, square.pos)
            return False
        return self._submit(square.pos)
