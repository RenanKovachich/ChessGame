"""Deterministic tapered evaluation, in centipawns from the side to move.

Material and simple positional terms, not a learned model or an Elo estimate.
The evaluator has no dependency on Pygame or external chess engines.
"""
VALUES = {"P": 100, "N": 320, "B": 330, "R": 500, "Q": 900, "K": 0}
PHASE_WEIGHTS = {"P": 0, "N": 1, "B": 1, "R": 2, "Q": 4, "K": 0}


def evaluate(board):
    pieces = board.pieces()
    phase = min(24, sum(PHASE_WEIGHTS[p.notation] for p in pieces))
    scores = {"white": 0, "black": 0}
    pawns = {color: [[] for _ in range(8)] for color in scores}
    bishops = {color: 0 for color in scores}
    for p in pieces:
        if p.notation == "P":
            pawns[p.color][p.x].append(p.y)
        elif p.notation == "B":
            bishops[p.color] += 1

    for p in pieces:
        x, y = p.pos
        color, symbol = p.color, p.notation
        other = "black" if color == "white" else "white"
        # Mirror vertical coordinates, so equivalent positions score equally.
        rank = 7 - y if color == "white" else y
        centrality = 14 - abs(2*x - 7) - abs(2*y - 7)
        mid = end = 0
        if symbol == "P":
            mid, end = rank * 4 + centrality * 2, rank * 7
            # Passed pawn: no opposing pawn ahead on adjacent files.
            files = range(max(0, x-1), min(8, x+2))
            ahead = lambda yy: yy < y if color == "white" else yy > y
            if not any(ahead(yy) for f in files for yy in pawns[other][f]):
                mid += rank * rank * 2
                end += rank * rank * 5
            if not any(pawns[color][f] for f in files if f != x):
                mid -= 12
                end -= 10
        elif symbol == "N":
            mid, end = centrality * 5 - 23, centrality * 3 - 12
        elif symbol == "B":
            mid, end = centrality * 3 + (8 if rank > 0 else 0), centrality * 2
        elif symbol == "R":
            if not pawns[color][x]:
                mid += 13 if pawns[other][x] else 24
                end += 10 if pawns[other][x] else 20
            if rank == 6:
                mid += 16
                end += 20
        elif symbol == "Q":
            mid = centrality - max(0, rank-1)*3
            end = centrality * 2
        else:
            # King prefers shelter early, activity in simplified endgames.
            mid = -centrality * 4 - rank * 9
            if rank == 0 and x in (2, 6):
                mid += 22
            direction = -1 if color == "white" else 1
            for f in range(max(0, x-1), min(8, x+2)):
                if y + direction in pawns[color][f]:
                    mid += 9
            end = centrality * 5
        scores[color] += VALUES[symbol] + (mid*phase + end*(24-phase)) // 24

    for color in scores:
        scores[color] -= 13 * sum(max(0, len(file)-1) for file in pawns[color])
        if bishops[color] >= 2:
            scores[color] += 28
    side = 1 if board.turn == "white" else -1
    # A tiny tempo preference; no randomness in the evaluation.
    return side * (scores["white"] - scores["black"]) + 8
