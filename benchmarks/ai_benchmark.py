"""Small deterministic tactical acceptance benchmark for ChessGame v4/v5.

Use separate processes to compare releases; this is not a rating or engine
strength certification. Fixed wall time is a practical but noisy comparison.
"""
import argparse
import json
from pathlib import Path
import statistics
import sys
from time import perf_counter

CASES = [
    ("queen mate in one", "7k/5Q2/6K1/8/8/8/8/8 w - - 0 1", "mate", None),
    ("back rank mate", "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", "mate", None),
    ("win hanging queen", "4k3/8/8/3q4/4Q3/8/8/4K3 w - - 0 1", "exact", "e4d5"),
    ("black wins hanging queen", "4k3/8/8/4q3/3Q4/8/8/4K3 b - - 0 1", "exact", "e5d4"),
    ("avoid poisoned rook", "4k3/4r3/8/8/4Q3/8/8/7K w - - 0 1", "avoid", "e4e7"),
    ("queen promotion", "7k/P7/8/8/8/8/8/7K w - - 0 1", "exact", "a7a8q"),
    # First four unique mate-in-two positions from seeded KQK generation.
    # Verified exhaustively using the independent development reference.
    ("mate in two A", "8/2Q5/8/7k/8/5K2/8/8 w - - 0 1", "exact", "c7g7"),
    ("mate in two B", "k7/8/8/K7/8/8/Q7/8 w - - 0 1", "exact", "a5b6"),
    ("mate in two C", "8/8/8/5Q2/8/4K3/7k/8 w - - 0 1", "exact", "e3f2"),
    ("mate in two D", "8/8/8/Q7/8/7k/8/5K2 w - - 0 1", "exact", "a5g5"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--budget", type=float, default=.15)
    parser.add_argument("--difficulty", choices=("medium","hard"), default="hard")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1 or args.budget < 0:
        parser.error("Use a positive repeat count and nonnegative time budget.")
    sys.path.insert(0,str(args.project.resolve()))
    from tests.test_rules import from_fen, uci
    from chessgame import __version__
    from chessgame.engine import ai

    rows = []
    for label, position, kind, expected in CASES:
        for repeat in range(args.repeats):
            board = from_fen(position)
            legal = board.legal_moves()
            start = perf_counter()
            result = ai.analyze(board,args.difficulty,budget=args.budget,seed=42) if hasattr(ai,"analyze") else None
            move = result.move if result else ai.choose_move(board,args.difficulty,budget=args.budget,seed=42)
            elapsed = perf_counter()-start
            valid = move in legal
            selected = uci(move) if valid else None
            if kind == "mate" and valid:
                board.move_piece(move.origin,move.target,move.promotion)
                passed = bool(board.outcome and board.outcome.reason=="checkmate")
            else:
                passed = valid and (selected != expected if kind=="avoid" else selected==expected)
            row = {"case":label,"repeat":repeat+1,"move":selected,"passed":passed,
                   "elapsed_ms":round(elapsed*1000,2),"legal":valid}
            if result:
                row.update(depth=result.depth,nodes=result.nodes+result.qnodes,
                           qnodes=result.qnodes,tt_hits=result.tt_hits,cutoffs=result.cutoffs)
            rows.append(row)
    print(json.dumps({"version":__version__,"budget_seconds":args.budget,
                      "difficulty":args.difficulty,"trials":len(rows),
                      "passed":sum(r["passed"] for r in rows),
                      "legal":sum(r["legal"] for r in rows),
                      "median_ms":round(statistics.median(r["elapsed_ms"] for r in rows),2),
                      "results":rows},indent=2))


if __name__ == "__main__":
    main()
