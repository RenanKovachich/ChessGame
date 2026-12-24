"""Immutable, precomputed board geometry shared by moves and attack detection."""
from typing import Final

BOARD_SIZE: Final = 8
ORTHOGONAL = ((0, -1), (1, 0), (0, 1), (-1, 0))
DIAGONAL = ((1, -1), (1, 1), (-1, 1), (-1, -1))
KING_OFFSETS = ORTHOGONAL + DIAGONAL
KNIGHT_OFFSETS = ((1, -2), (2, -1), (2, 1), (1, 2),
                  (-1, 2), (-2, 1), (-2, -1), (-1, -2))


def index_of(pos):
    """Return the linear square index, or None for invalid coordinates."""
    if not isinstance(pos, (list, tuple)) or len(pos) != 2:
        return None
    x, y = pos
    if type(x) is not int or type(y) is not int or not (0 <= x < 8 and 0 <= y < 8):
        return None
    return y * 8 + x


def _steps(index, offsets):
    x, y = index % 8, index // 8
    return tuple(i for dx, dy in offsets if (i := index_of((x + dx, y + dy))) is not None)


def _rays(index, directions):
    x, y = index % 8, index // 8
    output = []
    for dx, dy in directions:
        ray = []
        for n in range(1, 8):
            target = index_of((x + dx * n, y + dy * n))
            if target is None:
                break
            ray.append(target)
        output.append(tuple(ray))
    return tuple(output)


KING_TARGETS = tuple(_steps(i, KING_OFFSETS) for i in range(64))
KNIGHT_TARGETS = tuple(_steps(i, KNIGHT_OFFSETS) for i in range(64))
ORTHOGONAL_RAYS = tuple(_rays(i, ORTHOGONAL) for i in range(64))
DIAGONAL_RAYS = tuple(_rays(i, DIAGONAL) for i in range(64))
QUEEN_RAYS = tuple(a + b for a, b in zip(ORTHOGONAL_RAYS, DIAGONAL_RAYS))
PAWN_TARGETS = {
    "white": tuple(_steps(i, ((-1, -1), (1, -1))) for i in range(64)),
    "black": tuple(_steps(i, ((-1, 1), (1, 1))) for i in range(64)),
}
