"""Phase 3 feature tests: real rule engine, clocks, PGN and asynchronous AI."""
import tempfile
from pathlib import Path
import random
import threading
import time
import unittest

from chessgame.engine import Board, Move
from chessgame.engine.ai import choose_move
from chessgame.game.session import GameConfig, GameSession
from chessgame.game.notation import san_for_move
from chessgame.game.pgn import export_pgn, import_pgn, load_pgn, save_pgn, MAX_BYTES
from chessgame.ui.desktop_controller import AIWorker, DesktopController
from tests.test_rules import from_fen, parse_move, uci, xy

try:
    import chess
except ImportError:
    chess = None


class FakeTime:
    def __init__(self):
        self.value = 100.0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


class Phase3Tests(unittest.TestCase):
    def test_history_san_and_undo(self):
        session = import_pgn("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *")
        self.assertEqual([r.san for r in session.history], ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"])
        self.assertTrue(session.undo())
        self.assertEqual(session.board.turn, "black")
        self.assertEqual(session.board.get_piece_from_pos(xy("a7")).notation, "P")
        self.assertEqual(len(session.history), 5)
        self.assertTrue(session.play(parse_move("g8f6")))
        self.assertEqual(session.history[-1].san, "Nf6")

    def test_undo_castle_en_passant_promotion_and_capture(self):
        cases = [
            ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1", "O-O"),
            ("7k/8/8/3pP3/8/8/8/K7 w - d6 0 1", "e5d6", "exd6"),
            ("7k/P7/8/8/8/8/8/7K w - - 0 1", "a7a8n", "a8=N"),
            ("7k/8/8/8/8/8/1r6/1R5K w - - 0 1", "b1b2", "Rxb2"),
        ]
        for fen, raw, san in cases:
            with self.subTest(raw=raw):
                board = from_fen(fen)
                session = GameSession(board=board)
                before = (board.position_key(), board.halfmove_clock, board.fullmove_number,
                          board.position_counts.copy(), board.outcome)
                self.assertTrue(session.play(parse_move(raw)))
                self.assertEqual(session.history[-1].san, san)
                self.assertTrue(session.undo())
                self.assertEqual((board.position_key(), board.halfmove_clock, board.fullmove_number,
                                  board.position_counts, board.outcome), before)

    def test_repetition_undo_restores_counts(self):
        session = import_pgn("1. Nf3 Nf6 2. Ng1 Ng8 3. Nf3 Nf6 4. Ng1 Ng8 *")
        self.assertTrue(session.board.claim_draw())
        self.assertTrue(session.undo())
        self.assertIsNone(session.board.outcome)
        self.assertTrue(session.play(parse_move("f6g8")))
        self.assertEqual(session.board.position_counts[session.board.position_key()], 3)

    def test_computer_undo_restores_human_turn(self):
        session = GameSession(GameConfig(mode="computer", human_color="black"))
        self.assertTrue(session.play(parse_move("e2e4")))
        self.assertFalse(session.can_undo)
        self.assertTrue(session.play(parse_move("e7e5")))
        self.assertTrue(session.play(parse_move("g1f3")))
        self.assertTrue(session.undo())
        self.assertEqual(session.board.turn, "black")
        self.assertEqual(len(session.history), 1)

    def test_clock_increment_restore_and_timeout(self):
        now = FakeTime()
        session = GameSession(GameConfig(seconds=10, increment=2), now=now)
        now.advance(3)
        self.assertTrue(session.play(parse_move("e2e4")))
        self.assertEqual(session.clock.remaining["white"], 9)
        self.assertEqual(session.clock.active, "black")
        now.advance(4)
        self.assertTrue(session.play(parse_move("e7e5")))
        self.assertEqual(session.clock.remaining["black"], 8)
        self.assertTrue(session.undo())
        self.assertEqual(session.clock.remaining["black"], 6)
        self.assertEqual(session.clock.active, "black")
        now.advance(7)
        session.tick()
        self.assertEqual(session.board.outcome.reason, "timeout")
        self.assertEqual(session.board.outcome.winner, "white")
        self.assertFalse(session.play(parse_move("e7e5")))

    def test_timeout_bare_king_draw_and_pause(self):
        now = FakeTime()
        board = from_fen("7k/8/8/8/8/8/1R6/K7 w - - 0 1")
        session = GameSession(GameConfig(seconds=5), board=board, now=now)
        now.advance(2)
        session.clock.pause()
        now.advance(100)
        session.tick()
        self.assertIsNone(board.outcome)
        self.assertEqual(session.clock.remaining["white"], 3)
        session.clock.start(board.turn)
        now.advance(4)
        session.tick()
        self.assertEqual(session.result, "1/2-1/2")
        self.assertEqual(board.outcome.reason, "timeout_draw")

    def test_pgn_roundtrip_mate_and_special_moves(self):
        cases = ["1. f3 e5 2. g4 Qh4# 0-1",
                 "1. e4 a6 2. e5 d5 3. exd6 *",
                 "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 *"]
        for pgn in cases:
            session = import_pgn(pgn)
            restored = import_pgn(export_pgn(session))
            self.assertEqual(restored.board.position_key(), session.board.position_key())
            self.assertEqual(restored.result, session.result)
            self.assertEqual(restored.history[-1].san, session.history[-1].san)

    def test_pgn_variations_comments_annotations_and_recorded_result(self):
        session = import_pgn('[Result "1-0"]\n\n1.e4! {good} e5 $1 (1... c5 (1... d5)) 2.Nf3 ;comment\n 2...Nc6 1-0')
        self.assertEqual(len(session.history), 4)
        self.assertEqual(session.board.outcome.reason, "recorded_result")
        self.assertEqual(session.result, "1-0")

    def test_pgn_rejects_illegal_setup_contradictory_and_oversize(self):
        for pgn in ("1. e5 *", "1. e4 e5 2. Qh5# *", "1. f3 e5 2. g4 Qh4# 1-0",
                    '[SetUp "1"]\n[FEN "test"]\n*', "1. e4 * 1. e4 *",
                    "1. e4 (e5 *", '[Result "1-0"]\n\n1. e4 *', "x"*(MAX_BYTES+1)):
            with self.subTest(pgn=pgn[:60]):
                with self.assertRaises(ValueError):
                    import_pgn(pgn)

    def test_pgn_file_roundtrip(self):
        session = import_pgn("1. d4 d5 2. c4 *")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "partida com espaços.pgn"
            save_pgn(session, path)
            restored = load_pgn(path)
            self.assertEqual(restored.board.position_key(), session.board.position_key())

    def test_san_disambiguation(self):
        board = from_fen("7k/8/8/8/8/2N1N3/8/K7 w - - 0 1")
        self.assertEqual(san_for_move(board, parse_move("c3d5")), "Ncd5")
        self.assertEqual(san_for_move(board, parse_move("e3d5")), "Ned5")

    @unittest.skipIf(chess is None, "Reference engine not installed")
    def test_san_against_reference_random_games(self):
        rng = random.Random(34)
        for _ in range(4):
            board = Board()
            reference = chess.Board()
            for _ in range(75):
                if board.outcome:
                    break
                legal = board.legal_moves()
                move = rng.choice(legal)
                converted = chess.Move.from_uci(uci(move))
                self.assertEqual(san_for_move(board, move), reference.san(converted))
                self.assertTrue(board.move_piece(move.origin, move.target, move.promotion))
                reference.push(converted)

    def test_ai_legal_and_cancellable(self):
        board = Board()
        key = board.position_key()
        for difficulty in ("easy", "medium", "hard"):
            self.assertIn(choose_move(board, difficulty, budget=.15, seed=7), board.legal_moves())
            self.assertEqual(board.position_key(), key)
        stop = threading.Event()
        stop.set()
        self.assertIsNone(choose_move(board, "hard", stop=stop))

    def test_ai_finds_mate_in_one(self):
        board = from_fen("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1")
        chosen = choose_move(board, "medium", budget=1)
        self.assertTrue(board.move_piece(chosen.origin, chosen.target, chosen.promotion))
        self.assertEqual(board.outcome.reason, "checkmate")

    def test_ai_worker_cancels_stale_results(self):
        worker = AIWorker()
        board = Board()
        worker.start(board, "hard")
        worker.cancel()
        worker.start(board, "easy")
        deadline = time.monotonic()+3
        result = None
        while result is None and time.monotonic()<deadline:
            result = worker.poll()
            time.sleep(.01)
        self.assertIsNotNone(result)
        move, error = result
        self.assertIsNone(error)
        self.assertIn(move, board.legal_moves())
        self.assertEqual(board.turn, "white")

    def test_desktop_cpu_color_undo_and_menu(self):
        state = DesktopController()
        state.configure("human_color", "black")
        state.configure("difficulty", "easy")
        state.start()
        deadline = time.monotonic()+3
        while state.session.computer_turn and time.monotonic()<deadline:
            state.update()
            time.sleep(.01)
        self.assertEqual(state.session.board.turn, "black")
        self.assertEqual(len(state.session.history), 1)
        self.assertFalse(state.session.can_undo)
        state.menu()
        self.assertFalse(state.worker.active)
        self.assertFalse(state.in_game)
