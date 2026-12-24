"""Standard algebraic notation (SAN), generated from the validated engine."""
from chessgame.engine import Move


def san_base(board, move, legal=None):
    piece = board.get_piece_from_pos(move.origin)
    if piece is None:
        raise ValueError("No piece at origin.")
    origin = board.get_square_from_pos(move.origin).coord
    target = board.get_square_from_pos(move.target).coord
    symbol = piece.notation
    if symbol == "K" and abs(move.origin[0] - move.target[0]) == 2:
        return "O-O" if move.target[0] == 6 else "O-O-O"
    captured = board.get_piece_from_pos(move.target) is not None or (
        symbol == "P" and move.origin[0] != move.target[0]
    )
    if symbol == "P":
        prefix = origin[0] if captured else ""
    else:
        prefix = symbol
        competitors = [
            m for m in (board.legal_moves() if legal is None else legal)
            if m.target == move.target and m.origin != move.origin
            and board.get_piece_from_pos(m.origin).notation == symbol
        ]
        if competitors:
            same_file = any(m.origin[0] == move.origin[0] for m in competitors)
            same_rank = any(m.origin[1] == move.origin[1] for m in competitors)
            prefix += (origin if same_file and same_rank else origin[1] if same_file else origin[0])
    return prefix + ("x" if captured else "") + target + ("=" + move.promotion if move.promotion else "")


def san_for_move(board, move):
    """Exact SAN without mutating the committed position."""
    legal = board.legal_moves()
    if move not in legal:
        raise ValueError("Illegal move.")
    label = san_base(board, move, legal)
    with board.simulate(move):
        if board.is_in_check(board.turn):
            label += "+" if board.legal_moves() else "#"
    return label


def parse_san(board, token):
    token = token.replace("0", "O").rstrip("!?")
    base = token.rstrip("+#")
    legal = board.legal_moves()
    candidates = [move for move in legal if san_base(board, move, legal) == base]
    if len(candidates) != 1:
        raise ValueError(f"Lance inválido ou ambíguo: {token}")
    move = candidates[0]
    given_suffix = token[len(base):]
    if given_suffix and not san_for_move(board, move).endswith(given_suffix):
        raise ValueError(f"Indicação de xeque inválida: {token}")
    return move
