"""Real Pygame smoke tests with SDL's headless driver."""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame
from chessgame.engine import Outcome
from chessgame.ui.controller import GameController
from chessgame.ui.renderer import Renderer, BoardLayout, caption
from chessgame.ui.app import handle_event, main
from tests.test_rules import from_fen, xy


class PygameSmokeTest(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.screen = pygame.display.set_mode((600, 600))

    def tearDown(self):
        pygame.quit()

    def test_render_with_original_assets_and_clicks(self):
        controller = GameController()
        renderer = Renderer(self.screen)
        self.assertEqual(len(controller.board.pieces()), 32)
        self.assertTrue(renderer.draw_if_needed(controller))
        handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(337, 487)),
                     controller, renderer.layout)
        self.assertTrue(renderer.draw_if_needed(controller))
        self.assertIn((4, 4), controller.highlights)
        self.assertEqual(self.screen.get_at((302, 302))[:3], (100, 249, 83))
        handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(337, 337)),
                     controller, renderer.layout)
        self.assertIn("Pretas", caption(controller))
        self.assertTrue(renderer.draw_if_needed(controller))

    def test_render_modals(self):
        controller = GameController(from_fen("7k/P7/8/8/8/8/8/7K w - - 0 1"))
        renderer = Renderer(self.screen)
        controller.select_square(xy("a7"))
        controller.select_square(xy("a8"))
        self.assertTrue(renderer.draw_if_needed(controller))
        self.assertIn("Promocao", caption(controller))
        handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_n), controller, renderer.layout)
        self.assertEqual(controller.board.get_piece_from_pos(xy("a8")).notation, "N")
        self.assertTrue(renderer.draw_if_needed(controller))
        self.assertEqual(controller.board.outcome, Outcome("insufficient_material"))

    def test_main_can_start_and_quit(self):
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        main()
        self.assertFalse(pygame.get_init())

    def test_asset_cache_loads_exactly_12_then_reuses_on_restart_promotion(self):
        with patch("pygame.image.load", wraps=pygame.image.load) as load:
            renderer = Renderer(self.screen)
            self.assertEqual(load.call_count, 12)
            controller = GameController()
            renderer.draw_if_needed(controller)
            self.assertIs(renderer.assets.get("white", "P"), renderer.assets.get("white", "P"))
            controller.restart()
            renderer.draw_if_needed(controller)
            controller = GameController(from_fen("7k/P7/8/8/8/8/8/7K w - - 0 1"))
            controller.select_square(xy("a7"))
            controller.select_square(xy("a8"))
            controller.choose_promotion("Q")
            renderer.draw_if_needed(controller)
            self.assertEqual(load.call_count, 12)

    def test_unchanged_view_no_redraw_no_legal_move_generation(self):
        renderer = Renderer(self.screen)
        controller = GameController()
        renderer.draw_if_needed(controller)
        controller.select_square(xy("e2"))
        renderer.draw_if_needed(controller)
        with patch("pygame.display.flip") as flip, patch.object(
            controller.board, "legal_moves_for", wraps=controller.board.legal_moves_for
        ) as legal:
            for _ in range(120):
                self.assertFalse(renderer.draw_if_needed(controller))
            self.assertEqual(flip.call_count, 0)
            self.assertEqual(legal.call_count, 0)
            self.assertTrue(renderer.draw_if_needed(controller, force=True))
            self.assertEqual(flip.call_count, 1)
            self.assertEqual(legal.call_count, 0)
            controller.cancel_selection()
            self.assertTrue(renderer.draw_if_needed(controller))
            self.assertEqual(flip.call_count, 2)

    def test_out_of_bounds_pixel_mapping(self):
        layout = BoardLayout(600, 600)
        for pos in [(-1, 0), (600, 0), (0, 600), (601, 601), (3.5, 1)]:
            self.assertIsNone(layout.square_at(pos))
        self.assertEqual(layout.square_at((0, 0)), (0, 0))
        self.assertEqual(layout.square_at((599, 599)), (7, 7))

    def test_window_exposure_and_input_in_main_event_loop(self):
        from chessgame.ui.app import REDRAW_EVENTS
        events = [
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(337, 487)),
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(337, 337)),
            pygame.event.Event(next(iter(REDRAW_EVENTS))),
            pygame.event.Event(pygame.QUIT),
        ]
        with patch("pygame.event.wait", side_effect=events) as wait, patch("pygame.event.get", return_value=[]), patch(
            "pygame.display.set_caption", wraps=pygame.display.set_caption
        ) as captions:
            main()
            self.assertEqual(wait.call_count, len(events))
            self.assertTrue(any("Pretas" in call.args[0] for call in captions.call_args_list))
            self.assertFalse(pygame.get_init())
