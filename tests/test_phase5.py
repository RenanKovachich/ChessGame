"""Search, evaluation, UCI isolation and modern integration regressions."""
from collections import Counter
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from chessgame.engine import Board
from chessgame.engine.ai import (MATE, Search, analyze, choose_move, time_budget,
                                  _to_table, _from_table)
from chessgame.engine.evaluation import evaluate
from chessgame.engine.uci import fen, uci_move, analyze_with_engine, _external, UCIError
from chessgame.ui.desktop_controller import AIWorker, DesktopController
from chessgame.ui.i18n import tr
from tests.test_rules import from_fen, parse_move, snapshot, chess


class InternalSearchTests(unittest.TestCase):
    def test_initial_evaluation_and_color_mirror(self):
        self.assertEqual(evaluate(Board()), 8)
        white = from_fen("4k3/8/8/8/4Q3/8/P7/7K w - - 0 1")
        black = from_fen("7k/p7/8/4q3/8/8/8/4K3 b - - 0 1")
        self.assertEqual(evaluate(white), evaluate(black))
        self.assertGreater(evaluate(white), 900)

    def test_capture_hanging_queen(self):
        board = from_fen("4k3/8/8/3q4/4Q3/8/8/4K3 w - - 0 1")
        result = analyze(board, "medium", budget=.8, max_nodes=1500)
        self.assertEqual(result.move, parse_move("e4d5"))
        self.assertGreater(result.score, 800)

    def test_quiescence_avoids_poisoned_rook(self):
        board = from_fen("4k3/4r3/8/8/4Q3/8/8/7K w - - 0 1")
        result = analyze(board, "medium", budget=1, max_nodes=1400)
        self.assertIn(result.move, board.legal_moves())
        self.assertNotEqual(result.move, parse_move("e4e7"))
        self.assertGreater(result.qnodes, 0)
        self.assertGreaterEqual(result.depth, 1)

    def test_mate_priority_and_distance(self):
        board = from_fen("6k1/5ppp/8/8/8/8/8/R5K1 w - - 149 1")
        result = analyze(board, "hard", budget=.8)
        self.assertEqual(result.move, parse_move("a1a8"))
        self.assertEqual(result.score, MATE-1)
        self.assertEqual(result.reason, "mate")
        self.assertTrue(board.move_piece(result.move.origin, result.move.target))
        self.assertEqual(board.outcome.reason, "checkmate")

    @unittest.skipIf(chess is None, "Reference engine not installed")
    def test_unique_forced_mate_in_two(self):
        position = "8/2Q5/8/7k/8/5K2/8/8 w - - 0 1"
        reference = chess.Board(position)
        def has_mate_one(board):
            for move in list(board.legal_moves):
                board.push(move)
                mate = board.is_checkmate()
                board.pop()
                if mate:
                    return True
            return False
        self.assertFalse(has_mate_one(reference))
        forced = []
        for move in list(reference.legal_moves):
            reference.push(move)
            replies = list(reference.legal_moves)
            replies_win = []
            for reply in replies:
                reference.push(reply)
                replies_win.append(has_mate_one(reference))
                reference.pop()
            reference.pop()
            if replies_win and all(replies_win):
                forced.append(move.uci())
        self.assertEqual(forced, ["c7g7"])
        result = analyze(from_fen(position), "hard", budget=2.5)
        self.assertEqual(result.move, parse_move(forced[0]))
        self.assertEqual(result.score, MATE-3)

    def test_promote_queen(self):
        board = from_fen("7k/P7/8/8/8/8/8/7K w - - 0 1")
        result = analyze(board, "medium", budget=.8, max_nodes=2000)
        self.assertEqual(result.move, parse_move("a7a8q"))

    def test_zero_budget_and_node_cap_preserve_board(self):
        board = Board()
        start = snapshot(board)
        for budget, limit in ((0, None), (1, 20), (1, 0)):
            result = analyze(board, "hard", budget=budget, max_nodes=limit)
            self.assertIn(result.move, board.legal_moves())
            self.assertEqual(snapshot(board), start)
            if limit is not None:
                self.assertLessEqual(result.nodes+result.qnodes, limit)
        self.assertEqual(result.depth, 0)

    def test_node_limited_search_is_repeatable(self):
        board = Board()
        a = analyze(board, "hard", budget=3, max_nodes=350)
        b = analyze(board, "hard", budget=3, max_nodes=350)
        self.assertEqual((a.move,a.score,a.depth,a.nodes,a.qnodes,a.reason),
                         (b.move,b.score,b.depth,b.nodes,b.qnodes,b.reason))
        self.assertEqual(a.reason, "nodes")

    def test_cancellation_unwinds_speculative_state(self):
        class StopAfter:
            def __init__(self): self.calls = 0
            def is_set(self):
                self.calls += 1
                return self.calls >= 30
        board = Board()
        before = snapshot(board)
        result = analyze(board, "hard", stop=StopAfter(), budget=2)
        self.assertIsNone(result.move)
        self.assertEqual(result.reason, "cancelled")
        self.assertEqual(snapshot(board), before)

    def test_terminal_position_no_move(self):
        board = from_fen("4Q2k/8/6K1/8/8/8/8/8 b - - 0 1")
        self.assertIsNotNone(board.outcome)
        self.assertIsNone(choose_move(board, "hard"))

    def test_transposition_reuse_exact_history_only(self):
        board = from_fen("4k3/8/8/3q4/4Q3/8/8/4K3 w - - 0 1")
        key = board.position_key()
        counts = Counter({key: 1})
        search = Search(board, threading.Event(), time.monotonic()+3, None, 1)
        a = search.negamax(1, -MATE-1000, MATE+1000, 0, key, counts)
        hits = search.tt_hits
        b = search.negamax(1, -MATE-1000, MATE+1000, 0, key, counts)
        self.assertEqual(a, b)
        self.assertGreater(search.tt_hits, hits)
        hits = search.tt_hits
        # Different repetition history must not reuse exact bound.
        search.negamax(1, -MATE-1000, MATE+1000, 0, key, Counter({key: 2}))
        self.assertEqual(search.tt_hits, hits)
        self.assertEqual(search.negamax(1, -MATE-1000, MATE+1000, 0, key, Counter({key: 5})), 0)

    def test_repetition_path_not_committed(self):
        board = Board()
        for value in ("g1f3", "g8f6", "f3g1", "f6g8"):
            move = parse_move(value)
            self.assertTrue(board.move_piece(move.origin, move.target))
        before = snapshot(board)
        search = Search(board, threading.Event(), time.monotonic()+3, None, 1)
        self.assertEqual(search.root_counts[board.position_key()], 2)
        with board.simulate(parse_move("e2e4")):
            key, counts = search.child_counts(search.root_counts)
            self.assertEqual(counts, Counter({key:1}))
        self.assertEqual(snapshot(board), before)
        analyze(board, "medium", budget=.3)
        self.assertEqual(snapshot(board), before)

    def test_mate_scores_normalized_for_table(self):
        for value in (MATE-7, -MATE+7, 512, 0):
            self.assertEqual(_from_table(_to_table(value, 4), 4), value)
        self.assertEqual(_from_table(_to_table(MATE-7, 4), 6), MATE-9)

    def test_clock_budget_limits(self):
        self.assertEqual(time_budget("hard"), 3)
        self.assertEqual(time_budget("hard", .05), 0)
        self.assertLess(time_budget("hard", 1), 1)
        self.assertLessEqual(time_budget("hard", 10, 5), 3)

    def test_invalid_inputs_rejected(self):
        for kwargs in ({"budget": float("nan")}, {"budget": -1}, {"max_nodes": -1}):
            with self.assertRaises(ValueError):
                analyze(Board(), "hard", **kwargs)
        with self.assertRaises(ValueError):
            analyze(Board(), "impossible")


class UCIAdapterTests(unittest.TestCase):
    @unittest.skipIf(chess is None, "Reference engine not installed")
    def test_fen_and_move_encoding_match_reference(self):
        board, reference = Board(), chess.Board()
        for value in ("e2e4", "a7a6", "e4e5", "d7d5", "e5d6", "c7d6"):
            move = parse_move(value)
            self.assertEqual(uci_move(move), value)
            self.assertTrue(board.move_piece(move.origin, move.target))
            reference.push_uci(value)
            self.assertEqual(fen(board), reference.fen(en_passant="fen"))

    def _mock_process(self, directory, reply):
        fake = Path(directory) / "fake_uci.py"
        fake.write_text(
            "import sys,time\n"
            "for line in sys.stdin:\n"
            "    if line.strip() == 'uci': print('uciok',flush=True)\n"
            "    elif line.strip() == 'isready': print('readyok',flush=True)\n"
            "    elif line.startswith('go '):\n        "+reply+"\n", encoding="utf-8")
        original = subprocess.Popen
        processes = []
        def start(args, **kwargs):
            self.assertEqual(args, [str(fake.resolve())])
            self.assertNotIn("shell", kwargs)
            process = original([sys.executable, "-u", str(fake)], **kwargs)
            processes.append(process)
            return process
        return fake, processes, patch("chessgame.engine.uci.subprocess.Popen", side_effect=start)

    def test_external_legal_reply_and_cleanup(self):
        board = Board()
        before = snapshot(board)
        with tempfile.TemporaryDirectory() as folder:
            fake, processes, hook = self._mock_process(folder, "print('bestmove e2e4',flush=True)")
            with hook:
                result = analyze_with_engine(board,"hard",executable=fake,budget=1.5)
            self.assertEqual(result.engine,"stockfish")
            self.assertEqual(result.move,parse_move("e2e4"))
            self.assertIsNotNone(processes[0].poll())
        self.assertEqual(snapshot(board),before)

    def test_external_illegal_move_falls_back(self):
        with tempfile.TemporaryDirectory() as folder:
            fake, processes, hook = self._mock_process(folder, "print('bestmove e2e5',flush=True)")
            board = Board()
            with hook:
                result = analyze_with_engine(board,"hard",executable=fake,budget=.7)
            self.assertEqual(result.engine,"internal_fallback")
            self.assertIn(result.move,board.legal_moves())
            self.assertIsNotNone(processes[0].poll())

    def test_external_timeout_kills_process(self):
        with tempfile.TemporaryDirectory() as folder:
            fake, processes, hook = self._mock_process(folder, "time.sleep(30)")
            with hook, self.assertRaises(UCIError):
                _external(Board(),fake,.6,threading.Event())
            self.assertIsNotNone(processes[0].poll())

    def test_external_cancellation_kills_process(self):
        with tempfile.TemporaryDirectory() as folder:
            fake, processes, hook = self._mock_process(folder, "time.sleep(30)")
            stop = threading.Event()
            timer = threading.Timer(.25, stop.set)
            timer.start()
            try:
                with hook, self.assertRaises(UCIError):
                    _external(Board(),fake,2,stop)
                self.assertIsNotNone(processes[0].poll())
            finally:
                timer.cancel()

    def test_missing_engine_and_other_levels(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"missing.exe"
            board = Board()
            result = analyze_with_engine(board,"hard",executable=path,budget=.4)
            self.assertEqual(result.engine,"internal_fallback")
            self.assertIn(result.move,board.legal_moves())
            result = analyze_with_engine(board,"easy",executable=path,budget=.4)
            self.assertEqual(result.engine,"internal")
            self.assertEqual(result.reason,"random")


class IntegrationTests(unittest.TestCase):
    def test_desktop_background_report_and_reset(self):
        state = DesktopController()
        state.configure("mode","computer")
        state.configure("human_color","black")
        state.configure("difficulty","medium")
        state.start()
        try:
            deadline = time.monotonic()+4
            while state.session.computer_turn and time.monotonic()<deadline:
                state.update()
                time.sleep(.01)
            self.assertEqual(len(state.session.history),1)
            self.assertGreaterEqual(state.worker.last_result.depth,1)
            self.assertGreater(state.worker.last_result.qnodes,0)
            self.assertIn(state.worker.last_result,state.view_state)
            state.menu()
            self.assertIsNone(state.worker.last_result)
        finally:
            state.close()

    def test_worker_budget_and_stale_result(self):
        worker = AIWorker()
        board = Board()
        before = snapshot(board)
        try:
            worker.start(board,"hard",budget=2)
            worker.start(board,"medium",budget=0)
            deadline = time.monotonic()+3
            result = None
            while result is None and time.monotonic()<deadline:
                result = worker.poll()
                time.sleep(.01)
            self.assertIsNotNone(result)
            self.assertEqual(worker.last_result.depth,0)
            self.assertEqual(snapshot(board),before)
        finally:
            worker.shutdown()

    def test_bilingual_diagnostics(self):
        template = "IA · profundidade {depth} · {nodes} nós · {seconds}s"
        self.assertEqual(tr("en",template,depth=3,nodes=600,seconds=".21"),"AI · depth 3 · 600 nodes · .21s")
        self.assertIn("profundidade 3",tr("pt",template,depth=3,nodes=600,seconds=".21"))


if __name__ == "__main__":
    unittest.main()
