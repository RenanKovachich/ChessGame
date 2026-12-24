"""Actual Pygame display smoke checks for the modern interface."""
import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

from chessgame.game.session import GameSession
from chessgame.ui.desktop_controller import DesktopController
from chessgame.ui.desktop_renderer import DesktopRenderer, SIZE
from chessgame.ui.desktop_app import dispatch, handle_event, main
from tests.test_rules import from_fen, xy


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.profile_dir = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"CHESSGAME_DATA_DIR": self.profile_dir.name})
        self.env.start()
        pygame.init()
        self.screen = pygame.display.set_mode(SIZE)
        self.state = DesktopController()
        self.renderer = DesktopRenderer(self.screen)

    def tearDown(self):
        self.state.worker.cancel()
        pygame.quit()
        self.env.stop()
        self.profile_dir.cleanup()

    def click(self, action):
        match = next(rect for label, rect in self.renderer.buttons if label == action)
        handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=match.center, button=1),
                     self.state, self.renderer)
        self.renderer.draw_if_needed(self.state)

    def test_menu_select_start_move_undo_and_confirm(self):
        self.renderer.draw_if_needed(self.state)
        self.click("mode:local")
        self.click("time:1")
        self.click("start")
        self.assertTrue(self.state.in_game)
        self.assertEqual(self.state.session.config.seconds, 300)
        for square in ("e2", "e4"):
            rect = self.renderer.piece_rect(xy(square), False)
            handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=rect.center, button=1),
                         self.state, self.renderer)
            self.renderer.draw_if_needed(self.state)
        self.assertEqual(self.state.session.history[-1].san, "e4")
        self.click("undo")
        self.assertEqual(len(self.state.session.history), 0)
        self.click("menu")
        self.assertFalse(self.state.in_game)

    def test_flipped_mapping_and_promotion_buttons(self):
        for pos in [(0,0),(7,7),(3,4)]:
            self.assertEqual(self.renderer.board_at(self.renderer.piece_rect(pos, True).center, True), pos)
        self.assertIsNone(self.renderer.board_at((31,119)))
        self.state.start(GameSession(board=from_fen("7k/P7/8/8/8/8/8/7K w - - 0 1")))
        self.state.select(xy("a7"))
        self.state.select(xy("a8"))
        self.renderer.draw_if_needed(self.state)
        self.assertIn("promote:N", [label for label, _ in self.renderer.buttons])
        self.click("promote:N")
        self.assertEqual(self.state.session.history[-1].san, "a8=N")

    def test_confirm_cancel_and_pgn_dialog(self):
        self.state.configure("mode", "local")
        self.state.start()
        self.state.select(xy("e2"))
        self.state.select(xy("e4"))
        self.renderer.draw_if_needed(self.state)
        self.click("restart")
        self.assertEqual(self.state.confirm, "restart")
        self.click("cancel")
        self.assertIsNone(self.state.confirm)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"saved.pgn"
            with patch("chessgame.ui.desktop_app._file_dialog", return_value=str(path)):
                dispatch("export", self.state)
                self.assertTrue(path.exists())
                self.state.menu()
                dispatch("import", self.state)
                self.assertEqual(self.state.session.history[0].san, "e4")
                self.assertIsNone(self.state.session.config.seconds)

    def test_idle_cache_and_original_assets(self):
        with patch("pygame.image.load", wraps=pygame.image.load) as load:
            renderer = DesktopRenderer(self.screen)
            self.assertEqual(load.call_count, 12)
            self.assertTrue(renderer.draw_if_needed(self.state))
            self.assertFalse(renderer.draw_if_needed(self.state))
            self.state.start()
            renderer.draw_if_needed(self.state)
            self.state.restart()
            renderer.draw_if_needed(self.state)
            self.assertEqual(load.call_count, 12)

    def test_start_and_quit_actual_loop(self):
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        main()
        self.assertFalse(pygame.get_init())

    def test_queued_input_across_menu_transition(self):
        self.state.configure("mode", "local")
        events = [
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN),
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=self.renderer.piece_rect(xy("e2"), False).center, button=1),
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=self.renderer.piece_rect(xy("e4"), False).center, button=1),
            pygame.event.Event(pygame.QUIT),
        ]
        with patch("chessgame.ui.desktop_app.DesktopController", return_value=self.state), patch(
            "pygame.event.wait", return_value=pygame.event.Event(pygame.NOEVENT)
        ), patch("pygame.event.get", return_value=events):
            main()
        self.assertEqual(self.state.session.history[-1].san, "e4")
