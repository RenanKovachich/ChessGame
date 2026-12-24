"""Phase 2 safeguards: headless engine, cache isolation, and controller state."""
import subprocess
import sys
import unittest
from unittest.mock import patch

from chessgame.engine import Board, Move
from chessgame.ui.controller import GameController
from tests.test_rules import from_fen, moves, parse_move, snapshot, xy


class ArchitectureTest(unittest.TestCase):
    def test_engine_and_controller_work_without_third_party_packages(self):
        script = (
            "from chessgame.engine import Board; "
            "from chessgame.ui.controller import GameController; "
            "import sys; b=Board(); assert len(b.legal_moves()) == 20; "
            "c=GameController(b); c.select_square((4,6)); assert c.select_square((4,4)); "
            "assert 'pygame' not in sys.modules and 'chess' not in sys.modules"
        )
        # -S omits site-packages entirely, not merely SDL's GUI.
        result = subprocess.run([sys.executable, "-S", "-c", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_cache_returns_copies_and_reuses_committed_moves(self):
        board = Board()
        pawn = board.get_piece_from_pos(xy("e2"))
        with patch.object(board, "_candidate_moves", wraps=board._candidate_moves) as candidates:
            board.legal_moves_for(pawn).clear()
            self.assertEqual(len(board.legal_moves_for(pawn)), 2)
            self.assertEqual(candidates.call_count, 0)  # setup evaluated outcome and warmed cache

    def test_cache_never_leaks_into_nested_simulation(self):
        board = Board()
        before = snapshot(board)
        original = moves(board)
        cache = dict(board._legal_cache)
        with board.simulate(parse_move("e2e4")):
            self.assertNotEqual(moves(board), original)
            self.assertNotIn("e2e4", moves(board))
            with board.simulate(parse_move("e7e5")):
                self.assertIn("g1f3", moves(board))
                self.assertNotIn("e2e4", moves(board))
            self.assertEqual(board.turn, "black")
            self.assertFalse(board.move_piece(xy("e7"), xy("e5")))
            self.assertFalse(board.claim_draw())
        self.assertEqual(snapshot(board), before)
        self.assertEqual(board._legal_cache, cache)
        self.assertEqual(moves(board), original)

    def test_cache_invalidation_after_commit_and_failed_commit(self):
        board = Board()
        prior = board.revision
        before = snapshot(board)
        cached = dict(board._legal_cache)
        with patch.object(board, "evaluate_outcome", side_effect=RuntimeError("test")):
            with self.assertRaises(RuntimeError):
                board.move_piece(xy("e2"), xy("e4"))
        self.assertEqual(snapshot(board), before)
        self.assertEqual(board._legal_cache, cached)
        self.assertTrue(board.move_piece(xy("e2"), xy("e4")))
        self.assertEqual(board.revision, prior + 1)
        self.assertNotIn("e2e4", moves(board))
        self.assertIn("e7e5", moves(board))

    def test_failed_simulation_restores_depth_and_cached_moves(self):
        board = Board()
        expected = moves(board)
        with self.assertRaises(ValueError):
            with board.simulate(Move((8, 8), (0, 0))):
                pass
        self.assertEqual(board._simulation_depth, 0)
        self.assertEqual(moves(board), expected)

    def test_controller_selection_only_generates_once(self):
        controller = GameController()
        board = controller.board
        with patch.object(board, "legal_moves_for", wraps=board.legal_moves_for) as legal:
            controller.select_square(xy("e2"))
            self.assertEqual(controller.highlights, {xy("e2"), xy("e3"), xy("e4")})
            for _ in range(50):
                _ = controller.view_state, controller.highlights
            self.assertEqual(legal.call_count, 1)
            controller.select_square(xy("e2"))
            self.assertFalse(controller.highlights)
            self.assertEqual(legal.call_count, 1)

    def test_controller_restarts_and_cancels_draw_claim(self):
        controller = GameController()
        old_board = controller.board
        controller.request_draw_claim()
        self.assertTrue(controller.claim_mode)
        controller.select_square(xy("e2"))
        self.assertFalse(controller.select_square(xy("e4")))
        self.assertEqual(controller.board.turn, "white")
        self.assertIn("nao permite", controller.notice)
        controller.request_draw_claim()
        controller.cancel_selection()
        self.assertFalse(controller.claim_mode)
        controller.restart()
        self.assertIsNot(controller.board, old_board)
        self.assertEqual(len(controller.board.legal_moves()), 20)

    def test_controller_claim_intended_move(self):
        board = from_fen("k7/8/8/8/8/8/7R/4K3 w - - 99 1")
        controller = GameController(board)
        controller.request_draw_claim()
        controller.select_square(xy("h2"))
        self.assertTrue(controller.select_square(xy("h3")))
        self.assertEqual(board.outcome.reason, "fifty_moves")
        self.assertIsNotNone(board.get_piece_from_pos(xy("h2")))
        self.assertFalse(controller.highlights)

    def test_external_commit_invalidates_stale_selection(self):
        controller = GameController()
        controller.select_square(xy("e2"))
        self.assertTrue(controller.highlights)
        self.assertTrue(controller.board.move_piece(xy("d2"), xy("d4")))
        self.assertFalse(controller.highlights)
        self.assertIsNone(controller.selected)
        self.assertEqual(controller.board.turn, "black")
