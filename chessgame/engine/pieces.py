"""Original chess pieces, now using shared, precomputed movement geometry."""
from .geometry import (
    KING_TARGETS, KNIGHT_TARGETS, ORTHOGONAL_RAYS, DIAGONAL_RAYS,
    QUEEN_RAYS, PAWN_TARGETS,
)


class Piece:
    notation = "?"

    def __init__(self, pos, color):
        if color not in ("white", "black"):
            raise ValueError("Invalid piece color")
        self.color = color
        self.set_position(pos)
        self.has_moved = False

    def set_position(self, pos):
        self.pos = tuple(pos)
        self.x, self.y = self.pos

    @property
    def index(self):
        return self.y * 8 + self.x

    def attacking_squares(self, board):
        raise NotImplementedError

    def get_moves(self, board):
        return [
            s for s in self.attacking_squares(board)
            if s.occupying_piece is None or (
                s.occupying_piece.color != self.color and s.occupying_piece.notation != "K"
            )
        ]


class SlidingPiece(Piece):
    rays = ()

    def attacking_squares(self, board):
        output = []
        for ray in self.rays[self.index]:
            for index in ray:
                square = board.squares[index]
                output.append(square)
                if square.occupying_piece is not None:
                    break
        return output


class StepPiece(Piece):
    targets = ()

    def attacking_squares(self, board):
        return [board.squares[index] for index in self.targets[self.index]]


class Rook(SlidingPiece):
    notation = "R"
    rays = ORTHOGONAL_RAYS


class Bishop(SlidingPiece):
    notation = "B"
    rays = DIAGONAL_RAYS


class Queen(SlidingPiece):
    notation = "Q"
    rays = QUEEN_RAYS


class Knight(StepPiece):
    notation = "N"
    targets = KNIGHT_TARGETS


class King(StepPiece):
    notation = "K"
    targets = KING_TARGETS


class Pawn(Piece):
    notation = "P"

    @property
    def direction(self):
        return -1 if self.color == "white" else 1

    def attacking_squares(self, board):
        return [board.squares[index] for index in PAWN_TARGETS[self.color][self.index]]

    def get_moves(self, board):
        output = []
        one = board.get_square_from_pos((self.x, self.y + self.direction))
        if one is not None and one.occupying_piece is None:
            output.append(one)
            home = 6 if self.color == "white" else 1
            if self.y == home and not self.has_moved:
                two = board.get_square_from_pos((self.x, self.y + 2 * self.direction))
                if two is not None and two.occupying_piece is None:
                    output.append(two)
        for square in self.attacking_squares(board):
            occupant = square.occupying_piece
            if occupant is not None:
                if occupant.color != self.color and occupant.notation != "K":
                    output.append(square)
            elif board.is_en_passant(self, square.pos):
                output.append(square)
        return output


PIECE_TYPES = {cls.notation: cls for cls in (Rook, Knight, Bishop, Queen, King, Pawn)}
