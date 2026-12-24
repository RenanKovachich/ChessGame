"""Regression suite for the original engine and Phase 1 rules."""
import os
import random
import unittest
from collections import Counter
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from chessgame.engine import Board, Move, Outcome
from chessgame.engine.pieces import King, Pawn, Rook, PIECE_TYPES
from chessgame.ui.controller import GameController

try:
    import chess
except ImportError:
    chess = None


def xy(coord):
    return ord(coord[0]) - ord("a"), 8 - int(coord[1])


def uci(move):
    def coord(pos):
        return chr(ord("a") + pos[0]) + str(8 - pos[1])
    return coord(move.origin) + coord(move.target) + (move.promotion or "").lower()


def parse_move(value):
    return Move(xy(value[:2]), xy(value[2:4]), value[4:].upper() or None)


def from_fen(fen):
    """Fixture loader, not a public game loading feature."""
    ranks, turn, rights, ep, halfmove, fullmove = fen.split()
    board = Board()
    for square in board.squares:
        square.occupying_piece = None
    for y, rank in enumerate(ranks.split("/")):
        x = 0
        for symbol in rank:
            if symbol.isdigit():
                x += int(symbol)
                continue
            color = "white" if symbol.isupper() else "black"
            piece = PIECE_TYPES[symbol.upper()]((x, y), color)
            own = "KQ" if color == "white" else "kq"
            home = 7 if color == "white" else 0
            if isinstance(piece, King):
                piece.has_moved = not any(r in rights for r in own)
            elif isinstance(piece, Rook):
                piece.has_moved = not ((x, y) == (7, home) and own[0] in rights
                                       or (x, y) == (0, home) and own[1] in rights)
            elif isinstance(piece, Pawn):
                piece.has_moved = y != (6 if color == "white" else 1)
            board.get_square_from_pos((x, y)).occupying_piece = piece
            x += 1
    board.turn = "white" if turn == "w" else "black"
    board.en_passant_target = None if ep == "-" else xy(ep)
    board.halfmove_clock = int(halfmove)
    board.fullmove_number = int(fullmove)
    board.reset_history()
    return board


def moves(board):
    return {uci(move) for move in board.legal_moves()}


def snapshot(board):
    return (tuple((s.occupying_piece, s.occupying_piece.pos, s.occupying_piece.has_moved)
                  if s.occupying_piece else None for s in board.squares),
            board.turn, board.en_passant_target, board.halfmove_clock,
            board.fullmove_number, Counter(board.position_counts), board.outcome,
            board.revision, board._simulation_depth)


def perft(board, depth):
    if depth == 0:
        return 1
    total = 0
    for move in board.legal_moves():
        with board.simulate(move):
            total += perft(board, depth - 1)
    return total


class RulesTest(unittest.TestCase):
    def setUp(self):
        self.board = Board()

    def play(self, board, *sequence):
        for value in sequence:
            move = parse_move(value)
            self.assertTrue(board.move_piece(move.origin, move.target, move.promotion), value)

    def test_initial_position_and_perft(self):
        before = snapshot(self.board)
        self.assertEqual([perft(self.board, d) for d in (1, 2, 3, 4)], [20, 400, 8902, 197281])
        self.assertEqual(snapshot(self.board), before)

    def test_kiwipete_perft(self):
        board = from_fen("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
        self.assertEqual([perft(board, d) for d in (1, 2, 3)], [48, 2039, 97862])

    def test_coordinate_orientation_and_bounds(self):
        for pos, coord in [((0, 0), "a8"), ((7, 0), "h8"), ((0, 7), "a1"), ((7, 7), "h1")]:
            self.assertEqual(self.board.get_square_from_pos(pos).coord, coord)
        for pos in [(-1, 0), (8, 0), (0, 8), (1.5, 3), None, (1,), "a1"]:
            self.assertIsNone(self.board.get_square_from_pos(pos))


    def test_illegal_moves_do_not_change_state(self):
        before = snapshot(self.board)
        for origin, target in [("e7", "e5"), ("e2", "e5"), ("e2", "e1"),
                               ("a1", "a4"), ("e4", "e5"), ("e2", "e2")]:
            self.assertFalse(self.board.move_piece(xy(origin), xy(target)))
        self.assertFalse(self.board.move_piece(xy("e2"), xy("e4"), "K"))
        self.assertEqual(snapshot(self.board), before)

    def test_check_can_be_blocked_by_nonking_piece(self):
        board = from_fen("r7/8/8/8/2B5/8/2k5/K7 w - - 0 1")
        self.assertTrue(board.is_in_check("white"))
        self.assertFalse(board.is_in_checkmate("white"))
        self.assertTrue({"c4a2", "c4a6"}.issubset(moves(board)))

    def test_checkmate_and_terminal_lock(self):
        self.play(self.board, "f2f3", "e7e5", "g2g4", "d8h4")
        self.assertEqual(self.board.outcome, Outcome("checkmate", "black"))
        before = snapshot(self.board)
        self.assertFalse(self.board.move_piece(xy("a2"), xy("a3")))
        self.assertEqual(snapshot(self.board), before)

    def test_pinned_piece_and_king_cannot_move_into_check(self):
        board = from_fen("k3r3/8/8/8/8/8/4R3/4K3 w - - 0 1")
        self.assertNotIn("e2d2", moves(board))
        self.assertIn("e2e8", moves(board))
        board = from_fen("8/8/8/8/8/4k3/8/4K3 w - - 0 1")
        self.assertNotIn("e1e2", moves(board))

    def test_pawn_attacks_empty_and_friendly_diagonals_not_forward(self):
        board = from_fen("k7/8/8/8/8/3N4/4P3/7K w - - 0 1")
        for coord in ("d3", "f3"):
            self.assertTrue(board.is_square_attacked(xy(coord), "white"))
        pawn = board.get_piece_from_pos(xy("e2"))
        self.assertEqual({s.coord for s in pawn.attacking_squares(board)}, {"d3", "f3"})
        self.assertNotIn("e2f3", moves(board))

    def test_both_castles_and_rook_relocation(self):
        for color, rank, rights in [("w", "1", "KQ"), ("b", "8", "kq")]:
            for destination, rook_target in [("c", "d"), ("g", "f")]:
                with self.subTest(color=color, destination=destination):
                    board = from_fen(f"r3k2r/8/8/8/8/8/8/R3K2R {color} {rights} - 0 1")
                    self.assertTrue({f"e{rank}c{rank}", f"e{rank}g{rank}"}.issubset(moves(board)))
                    self.play(board, f"e{rank}{destination}{rank}")
                    self.assertIsInstance(board.get_piece_from_pos(xy(destination + rank)), King)
                    rook = board.get_piece_from_pos(xy(rook_target + rank))
                    self.assertIsInstance(rook, Rook)
                    self.assertTrue(rook.has_moved)
                    self.assertIsNone(board.get_piece_from_pos(xy(("a" if destination == "c" else "h") + rank)))

    def test_castle_out_through_into_check(self):
        for rank in ["k3r3", "k4r2", "k5r1"]:
            with self.subTest(rank=rank):
                board = from_fen(f"{rank}/8/8/8/8/8/8/4K2R w K - 0 1")
                self.assertNotIn("e1g1", moves(board))
        for rank in ["3r3k", "2r4k"]:
            board = from_fen(f"{rank}/8/8/8/8/8/8/R3K3 w Q - 0 1")
            self.assertNotIn("e1c1", moves(board))

    def test_castle_wrong_piece_color_blocking_or_moved(self):
        for last_rank, rights in [("4K2N", "K"), ("4K2r", "K"),
                                  ("4K1NR", "K"), ("4K2R", "-")]:
            with self.subTest(rank=last_rank):
                board = from_fen(f"k7/8/8/8/8/8/8/{last_rank} w {rights} - 0 1")
                self.assertNotIn("e1g1", moves(board))
        board = from_fen("k7/8/8/8/8/8/8/4K2R w K - 0 1")
        self.play(board, "h1h2", "a8a7", "h2h1", "a7a8")
        self.assertNotIn("e1g1", moves(board))

    def test_en_passant_and_expiration(self):
        for take in (True, False):
            board = Board()
            self.play(board, "e2e4", "a7a6", "e4e5", "d7d5")
            self.assertEqual(board.en_passant_target, xy("d6"))
            self.assertIn("e5d6", moves(board))
            if take:
                self.play(board, "e5d6")
                self.assertIsNone(board.get_piece_from_pos(xy("d5")))
                self.assertIsInstance(board.get_piece_from_pos(xy("d6")), Pawn)
                self.assertEqual(board.halfmove_clock, 0)
            else:
                self.play(board, "g1f3", "a6a5")
                self.assertNotIn("e5d6", moves(board))

    def test_en_passant_discovered_check_and_repetition_key(self):
        pinned = "k3r3/8/8/3pP3/8/8/8/4K3 w - {} 0 1"
        board = from_fen(pinned.format("d6"))
        self.assertNotIn("e5d6", moves(board))
        self.assertEqual(board.position_key(), from_fen(pinned.format("-")).position_key())
        permitted = "k7/8/8/3pP3/8/8/8/4K3 w - {} 0 1"
        self.assertNotEqual(from_fen(permitted.format("d6")).position_key(),
                            from_fen(permitted.format("-")).position_key())

    def test_black_en_passant(self):
        board = from_fen("k7/8/8/8/3Pp3/8/8/4K3 b - d3 0 1")
        self.play(board, "e4d3")
        self.assertIsNone(board.get_piece_from_pos(xy("d4")))
        self.assertEqual(board.get_piece_from_pos(xy("d3")).color, "black")

    def test_promotion_all_choices_and_capture(self):
        for symbol in "qrbn":
            for fen, move in [
                ("1r5k/P7/8/8/8/8/8/7K w - - 0 1", "a7b8"),
                ("7k/8/8/8/8/8/p7/7K b - - 0 1", "a2a1"),
            ]:
                with self.subTest(symbol=symbol, move=move):
                    board = from_fen(fen)
                    self.assertTrue({move + s for s in "qrbn"}.issubset(moves(board)))
                    self.play(board, move + symbol)
                    piece = board.get_piece_from_pos(xy(move[2:4]))
                    self.assertIsInstance(piece, PIECE_TYPES[symbol.upper()])
                    self.assertTrue(piece.has_moved)

    def test_promotion_selection_does_not_commit_until_choice(self):
        board = from_fen("7k/P7/8/8/8/8/8/7K w - - 0 1")
        controller = GameController(board)
        controller.select_square(xy("a7"))
        controller.select_square(xy("a8"))
        self.assertEqual(controller.pending_promotion, (xy("a7"), xy("a8")))
        self.assertEqual(board.turn, "white")
        self.assertFalse(controller.choose_promotion("K"))
        self.assertTrue(controller.choose_promotion("N"))
        self.assertIsInstance(board.get_piece_from_pos(xy("a8")), PIECE_TYPES["N"])
        self.assertEqual(board.turn, "black")

    def test_simulation_restores_state_even_on_exceptions(self):
        for fen, value in [
            ("k7/8/8/8/8/8/8/4K2R w K - 0 1", "e1g1"),
            ("k7/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6"),
            ("1r5k/P7/8/8/8/8/8/7K w - - 0 1", "a7b8n"),
        ]:
            board = from_fen(fen)
            before = snapshot(board)
            with self.assertRaises(RuntimeError):
                with board.simulate(parse_move(value)):
                    raise RuntimeError("intentional simulation failure")
            self.assertEqual(snapshot(board), before)

    def test_real_move_rolls_back_if_outcome_evaluation_fails(self):
        before = snapshot(self.board)
        with patch.object(self.board, "evaluate_outcome", side_effect=RuntimeError("test")):
            with self.assertRaises(RuntimeError):
                self.board.move_piece(xy("e2"), xy("e4"))
        self.assertEqual(snapshot(self.board), before)

    def test_invalid_promotion_and_capture_king_rejected(self):
        board = from_fen("7k/P7/8/8/8/8/8/7K w - - 0 1")
        before = snapshot(board)
        for choice in ("K", "P", 3, ""):
            self.assertFalse(board.move_piece(xy("a7"), xy("a8"), choice))
        self.assertEqual(snapshot(board), before)
        board = from_fen("k7/8/8/8/8/8/8/R6K w - - 0 1")
        self.assertNotIn("a1a8", moves(board))
        self.assertFalse(board.move_piece(xy("a1"), xy("a8")))

    def test_stalemate(self):
        board = from_fen("k7/2Q5/2K5/8/8/8/8/8 b - - 0 1")
        self.assertEqual(board.outcome, Outcome("stalemate"))

    def test_material_draws(self):
        for fen in ["k7/8/8/8/8/8/8/7K w - - 0 1",
                    "k7/8/8/8/8/8/5N2/7K w - - 0 1",
                    "k7/8/8/8/8/8/5B2/7K w - - 0 1",
                    "k7/8/8/4b3/8/8/5B2/7K w - - 0 1"]:
            self.assertEqual(from_fen(fen).outcome, Outcome("insufficient_material"), fen)
        self.assertIsNone(from_fen("k7/8/8/8/8/8/4NN2/7K w - - 0 1").outcome)

    def test_threefold_claim_and_fivefold_automatic(self):
        cycle = ("g1f3", "g8f6", "f3g1", "f6g8")
        self.play(self.board, *(cycle * 2))
        self.assertIsNone(self.board.outcome)
        self.assertEqual(self.board.draw_claim_reason(), "threefold_repetition")
        self.assertTrue(self.board.claim_draw())
        self.assertEqual(self.board.outcome, Outcome("threefold_repetition"))
        board = Board()
        self.play(board, *(cycle * 4))
        self.assertEqual(board.outcome, Outcome("fivefold_repetition"))

    def test_claim_intended_move_without_playing(self):
        cycle = ("g1f3", "g8f6", "f3g1", "f6g8")
        self.play(self.board, *(cycle + cycle[:-1]))
        before = snapshot(self.board)
        intended = parse_move("f6g8")
        self.assertEqual(self.board.draw_claim_reason(intended), "threefold_repetition")
        self.assertEqual(snapshot(self.board), before)
        self.assertTrue(self.board.claim_draw(intended))
        self.assertIsInstance(self.board.get_piece_from_pos(xy("f6")), PIECE_TYPES["N"])
        self.assertEqual(self.board.outcome, Outcome("threefold_repetition"))

    def test_fifty_and_seventyfive_move_draws(self):
        fen = "k7/8/8/8/8/8/7R/4K3 w - - {} 1"
        board = from_fen(fen.format(99))
        self.assertEqual(board.draw_claim_reason(parse_move("h2h3")), "fifty_moves")
        self.play(board, "h2h3")
        self.assertEqual(board.halfmove_clock, 100)
        self.assertIsNone(board.outcome)
        self.assertTrue(board.claim_draw())
        board = from_fen(fen.format(149))
        self.play(board, "h2h3")
        self.assertEqual(board.outcome, Outcome("seventyfive_moves"))

    def test_checkmate_has_priority_and_pawn_resets_clock(self):
        board = from_fen("7k/8/5KQ1/8/8/8/8/8 w - - 149 1")
        self.play(board, "g6g7")
        self.assertEqual(board.outcome, Outcome("checkmate", "white"))
        board = from_fen("k7/8/8/8/8/8/4P3/4K3 w - - 99 1")
        self.play(board, "e2e4")
        self.assertEqual(board.halfmove_clock, 0)

    def test_castling_rights_part_of_repetition_key(self):
        live = "k7/8/8/8/8/8/8/4K2R w {} - 0 1"
        self.assertNotEqual(from_fen(live.format("K")).position_key(),
                            from_fen(live.format("-")).position_key())

    @unittest.skipUnless(chess is not None, "Install requirements-dev.txt for reference engine")
    def test_reference_engine_differential(self):
        rng = random.Random(20261224)
        comparisons = 0
        for game_number in range(8):
            reference = chess.Board()
            board = Board()
            for ply in range(80):
                expected = {m.uci() for m in reference.legal_moves}
                self.assertEqual(moves(board), expected, (game_number, ply, reference.fen()))
                self.assertEqual(board.is_in_check(board.turn), reference.is_check())
                for square in board.squares:
                    index = chess.parse_square(square.coord)
                    for color, side in (("white", chess.WHITE), ("black", chess.BLACK)):
                        self.assertEqual(board.is_square_attacked(square.pos, color),
                                         reference.is_attacked_by(side, index),
                                         (game_number, ply, square.coord, color))
                comparisons += 1
                if board.outcome is not None or not expected:
                    break
                value = rng.choice(sorted(expected))
                self.play(board, value)
                reference.push_uci(value)
                self.assertEqual(board.turn, "white" if reference.turn else "black")
                self.assertEqual(board.halfmove_clock, reference.halfmove_clock)
                self.assertEqual(board.fullmove_number, reference.fullmove_number)
        self.assertGreaterEqual(comparisons, 500)
        print(f"\nReference comparison: {comparisons} positions.")


if __name__ == "__main__":
    unittest.main()
