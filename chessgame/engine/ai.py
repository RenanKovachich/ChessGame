"""Offline iterative-deepening negamax with bounded tactical extensions.

Search uses a disposable position and its own repetition path, with no changes
to committed game history. The public choose_move API stays backward compatible.
"""
from collections import Counter
from dataclasses import dataclass
import math
from random import Random
from threading import Event
from time import monotonic

from .board import Move
from .evaluation import VALUES, evaluate

SETTINGS = {"easy": (1, 0.30), "medium": (3, 1.20), "hard": (6, 3.00)}
QDEPTH = {"medium": 2, "hard": 4}
MATE = 100000
MATE_THRESHOLD = MATE - 1000
INF = MATE + 1000
TT_LIMIT = 12000


@dataclass(frozen=True)
class SearchResult:
    move: Move | None
    score: int | None
    depth: int
    nodes: int
    qnodes: int
    tt_hits: int
    cutoffs: int
    elapsed: float
    reason: str
    engine: str = "internal"


@dataclass(frozen=True)
class Entry:
    depth: int
    score: int
    flag: str
    move: Move | None


class SearchStopped(Exception):
    pass


def time_budget(difficulty, remaining=None, increment=0):
    """Limit normal thinking time and reserve clock time for UI/validation."""
    seconds = SETTINGS[difficulty][1]
    if remaining is None:
        return seconds
    remaining = max(0.0, float(remaining))
    return min(seconds, remaining * 0.08 + max(0, increment) * 0.25,
               max(0.0, remaining - 0.15))


def _capture(board, move):
    target = board.get_piece_from_pos(move.target)
    origin = board.get_piece_from_pos(move.origin)
    return (target.notation if target else
            "P" if origin.notation == "P" and move.origin[0] != move.target[0] else None)


def _tactical(board, move):
    return move.promotion is not None or _capture(board, move) is not None


def _ordered(board, moves, preferred=None):
    def priority(move):
        if move == preferred:
            return 1000000
        captured = _capture(board, move)
        piece = board.get_piece_from_pos(move.origin)
        if captured or move.promotion:
            return 10000 + VALUES.get(captured, 0)*10 - VALUES[piece.notation] + VALUES.get(move.promotion, 0)*10
        # Prefer developing towards the center when all else is equal.
        x, y = move.target
        return 14 - abs(2*x-7) - abs(2*y-7)
    return sorted(moves, key=priority, reverse=True)


def _to_table(score, ply):
    # Normalize mate scores so the same entry is reusable at another ply.
    return score + ply if score >= MATE_THRESHOLD else score - ply if score <= -MATE_THRESHOLD else score


def _from_table(score, ply):
    return score - ply if score >= MATE_THRESHOLD else score + ply if score <= -MATE_THRESHOLD else score


class Search:
    def __init__(self, board, stop, deadline, max_nodes, qdepth):
        self.board, self.stop, self.deadline = board, stop, deadline
        self.max_nodes, self.qdepth = max_nodes, qdepth
        self.nodes = self.qnodes = self.tt_hits = self.cutoffs = 0
        self.table = {}
        self.reason = "depth"
        # Previous occurrences matter for automatic fivefold repetition.
        root_key = board.position_key()
        # Discard history that cannot recur: material/pawn structure and
        # castling rights cannot return after an irreversible change.
        def signature(key):
            occupancy, _, rights, _ = key
            material = frozenset(Counter(p for p in occupancy if p is not None).items())
            pawns = tuple((i, p) for i, p in enumerate(occupancy) if p and p[1] == "P")
            return rights, material, pawns
        root_signature = signature(root_key)
        self.root_counts = Counter({key: count for key, count in board.position_counts.items()
                                    if signature(key) == root_signature})

    def check(self):
        if self.stop.is_set():
            self.reason = "cancelled"
            raise SearchStopped()
        if self.max_nodes is not None and self.nodes + self.qnodes >= self.max_nodes:
            self.reason = "nodes"
            raise SearchStopped()
        if monotonic() >= self.deadline:
            self.reason = "time"
            raise SearchStopped()

    def child_counts(self, counts):
        # An irreversible pawn move or capture cannot repeat an earlier board.
        # Keeping the complete path otherwise avoids history-unsafe TT bounds.
        key = self.board.position_key()
        next_counts = Counter() if self.board.halfmove_clock == 0 else counts.copy()
        next_counts[key] += 1
        return key, next_counts

    def terminal(self, moves, key, counts, ply, in_check):
        if not moves:
            return -MATE + ply if in_check else 0
        if self.board.halfmove_clock >= 150 or counts[key] >= 5 or self.board.insufficient_material():
            return 0
        return None

    def quiesce(self, alpha, beta, ply, key, counts, remaining):
        self.check()
        self.qnodes += 1
        moves = self.board.legal_moves()
        in_check = self.board.is_in_check(self.board.turn)
        terminal = self.terminal(moves, key, counts, ply, in_check)
        if terminal is not None:
            return terminal
        stand = evaluate(self.board)
        # Strict cap to avoid perpetual-check or capture explosions. At a
        # capped checked leaf this is an approximate positional evaluation.
        if remaining <= 0:
            return stand
        if not in_check:
            if stand >= beta:
                self.cutoffs += 1
                return stand
            alpha = max(alpha, stand)
            moves = [move for move in moves if _tactical(self.board, move)]
        value = -INF if in_check else stand
        for move in _ordered(self.board, moves):
            self.check()
            with self.board.simulate(move):
                next_key, next_counts = self.child_counts(counts)
                score = -self.quiesce(-beta, -alpha, ply+1, next_key, next_counts, remaining-1)
            value = max(value, score)
            alpha = max(alpha, score)
            if alpha >= beta:
                self.cutoffs += 1
                break
        return value

    def negamax(self, depth, alpha, beta, ply, key, counts):
        if depth == 0:
            return self.quiesce(alpha, beta, ply, key, counts, self.qdepth)
        self.check()
        self.nodes += 1
        # Exact position, halfmove clock and repetition context. No inaccurate
        # reuse across equivalent boards with different draw histories.
        table_key = (key, self.board.halfmove_clock, frozenset(counts.items()))
        entry = self.table.get(table_key)
        original_alpha, original_beta = alpha, beta
        if entry is not None and entry.depth >= depth:
            self.tt_hits += 1
            score = _from_table(entry.score, ply)
            if entry.flag == "exact" or (entry.flag == "lower" and score >= beta) or (entry.flag == "upper" and score <= alpha):
                return score

        moves = self.board.legal_moves()
        terminal = self.terminal(moves, key, counts, ply, self.board.is_in_check(self.board.turn))
        if terminal is not None:
            return terminal
        value, best = -INF, None
        for move in _ordered(self.board, moves, entry.move if entry else None):
            self.check()
            with self.board.simulate(move):
                next_key, next_counts = self.child_counts(counts)
                score = -self.negamax(depth-1, -beta, -alpha, ply+1, next_key, next_counts)
            if score > value:
                value, best = score, move
            alpha = max(alpha, score)
            if alpha >= beta:
                self.cutoffs += 1
                break
        flag = "upper" if value <= original_alpha else "lower" if value >= original_beta else "exact"
        if entry is None or depth >= entry.depth:
            if len(self.table) >= TT_LIMIT and table_key not in self.table:
                # O(1) bounded eviction; insertion order is deterministic.
                del self.table[next(iter(self.table))]
            self.table[table_key] = Entry(depth, _to_table(value, ply), flag, best)
        return value


def analyze(board, difficulty="medium", *, stop=None, seed=None, budget=None, max_nodes=None):
    """Return legal move and diagnostics; incomplete iterations never overwrite a completed PV.

    A zero/tiny budget still returns a legal fallback. Cancellation returns no
    move, and simulations unwind on any error. Node limits enable repeatable
    benchmarks independent of wall-clock speed.
    """
    if difficulty not in SETTINGS:
        raise ValueError("Invalid difficulty.")
    if max_nodes is not None and (type(max_nodes) is not int or max_nodes < 0):
        raise ValueError("Invalid node limit.")
    depth_limit, seconds = SETTINGS[difficulty]
    if budget is not None:
        budget = float(budget)
        if not math.isfinite(budget) or budget < 0:
            raise ValueError("Invalid time budget.")
        seconds = min(seconds, budget)
    started = monotonic()
    stop = stop if stop is not None else Event()
    search = Search(board, stop, started + seconds, max_nodes, QDEPTH.get(difficulty, 0))

    def finish(move, score=None, depth=0, reason=None):
        if stop.is_set():
            move, reason = None, "cancelled"
        return SearchResult(move, score, depth, search.nodes, search.qnodes, search.tt_hits,
                            search.cutoffs, monotonic()-started, reason or search.reason)

    if stop.is_set():
        return finish(None, reason="cancelled")
    legal = board.legal_moves() if board.outcome is None else []
    if not legal:
        return finish(None, reason="terminal")
    if difficulty == "easy":
        return finish(Random(seed).choice(legal), reason="random")

    ordered = _ordered(board, legal)
    best, completed_score, completed_depth = ordered[0], None, 0
    try:
        for depth in range(1, depth_limit+1):
            value, candidate = -INF, best
            for move in _ordered(board, legal, best):
                search.check()
                with board.simulate(move):
                    key, counts = search.child_counts(search.root_counts)
                    score = -search.negamax(depth-1, -INF, -value, 1, key, counts)
                if score > value:
                    value, candidate = score, move
                    # If even depth 1 is interrupted, keep the best examined
                    # move rather than blindly returning the static ordering.
                    if completed_depth == 0:
                        best = candidate
                if value >= MATE-1:
                    break
            best, completed_score, completed_depth = candidate, value, depth
            if abs(value) >= MATE_THRESHOLD:
                return finish(best, completed_score, completed_depth, "mate")
    except SearchStopped:
        pass
    return finish(best, completed_score, completed_depth)


def choose_move(board, difficulty="medium", *, stop=None, seed=None, budget=None):
    """Backward-compatible move-only API."""
    return analyze(board, difficulty, stop=stop, seed=seed, budget=budget).move
