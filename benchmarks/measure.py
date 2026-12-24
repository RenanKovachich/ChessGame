"""Reproducible headless benchmark for Phases 1–3 (classic renderer for comparable measurements).

Usage: python benchmarks/measure.py [--project PATH] [--repeats 5]
Run each project in its own process with the same Python and dependencies.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import sys
from time import perf_counter
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


def perft(board, depth):
    if depth == 0:
        return 1
    count = 0
    for move in board.legal_moves():
        with board.simulate(move):
            count += perft(board, depth - 1)
    return count


def frame_hash(display, pygame):
    return hashlib.sha256(pygame.image.tobytes(display, "RGBA")).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    root = args.project.resolve()
    sys.path.insert(0, str(root))
    phase2 = (root / "chessgame" / "engine").is_dir()
    if phase2:
        from chessgame.engine import Board
        from chessgame.ui.controller import GameController
        from chessgame.ui.renderer import Renderer
        create_board = Board
    else:
        from data.classes.board import Board
        from main import draw
        create_board = lambda: Board(600, 600, load_images=False)

    import pygame

    samples = []
    for _ in range(args.repeats):
        board = create_board()
        start = perf_counter()
        assert perft(board, 3) == 8902
        samples.append(perf_counter() - start)

    pygame.init()
    try:
        screen = pygame.display.set_mode((600, 600))
        with patch("pygame.image.load", wraps=pygame.image.load) as image_load:
            if phase2:
                controller = GameController()
                renderer = Renderer(screen)
                frame = lambda: renderer.draw_if_needed(controller)
                select = lambda: controller.select_square((4, 6))
                play = lambda: controller.select_square((4, 4))
                restart = controller.restart
                get_board = lambda: controller.board
            else:
                board = Board(600, 600)
                font, small_font = pygame.font.Font(None, 36), pygame.font.Font(None, 23)
                frame = lambda: draw(screen, board, font, small_font)
                select = lambda: board.handle_click(337, 487)
                play = lambda: board.handle_click(337, 337)
                def restart():
                    nonlocal board
                    board = Board(600, 600)
                get_board = lambda: board
            frame()
            initial_hash = frame_hash(screen, pygame)
            startup_loads = image_load.call_count
            select()
            frame()
            selected_hash = frame_hash(screen, pygame)
            # Instrument a batch of unchanged render requests, not FPS.
            with patch("pygame.display.flip", wraps=pygame.display.flip) as flips, patch.object(
                get_board(), "legal_moves_for", wraps=get_board().legal_moves_for
            ) as calls:
                for _ in range(120):
                    frame()
                unchanged_flips, unchanged_legal = flips.call_count, calls.call_count
            play()
            frame()
            moved_hash = frame_hash(screen, pygame)
            restart()
            frame()
            restart_loads = image_load.call_count - startup_loads
    finally:
        pygame.quit()

    print(json.dumps({
        "phase": 3 if (root / "chessgame" / "game").is_dir() else (2 if phase2 else 1),
        "python": sys.version.split()[0],
        "pygame": pygame.version.ver,
        "perft_depth3_nodes": 8902,
        "perft_seconds": samples,
        "perft_median_seconds": statistics.median(samples),
        "startup_image_loads": startup_loads,
        "additional_loads_after_move_and_restart": restart_loads,
        "unchanged_render_requests": 120,
        "unchanged_display_flips": unchanged_flips,
        "unchanged_legal_move_calls": unchanged_legal,
        "frame_hashes": {"initial": initial_hash, "selected_e2": selected_hash, "after_e4": moved_hash},
    }, indent=2))


if __name__ == "__main__":
    main()
