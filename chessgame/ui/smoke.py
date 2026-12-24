"""Non-interactive smoke probe for both source and frozen executable."""
import tempfile
import sys
from time import monotonic, sleep
from pathlib import Path
import pygame
from chessgame import __version__
from chessgame.game.pgn import load_pgn, save_pgn
from chessgame.persistence.profile import ProfileStore
from .desktop_controller import DesktopController
from .desktop_renderer import DesktopRenderer, SIZE


def run():
    # Explicitly import Tk so freezing checks that the file-dialog module exists.
    try:
        import tkinter
        tk_version = str(tkinter.TkVersion)
    except ImportError:
        if sys.platform == "win32":
            raise
        tk_version = "unavailable"
    pygame.init()
    try:
        with tempfile.TemporaryDirectory(prefix="chessgame-smoke-") as folder:
            store = ProfileStore(folder)
            state = DesktopController(store)
            screen = pygame.display.set_mode(SIZE)
            renderer = DesktopRenderer(screen)
            renderer.draw_if_needed(state)
            state.set_page("settings")
            state.set_preference("language", "en")
            state.set_preference("theme", "blue")
            renderer.draw_if_needed(state)
            state.configure("mode", "local")
            state.start()
            state.select((4, 6))
            state.select((4, 4))
            if len(state.session.history) != 1 or state.session.history[0].san != "e4":
                raise RuntimeError("Move smoke test failed.")
            renderer.draw_if_needed(state)
            state.close()
            recovered = DesktopController(store)
            if not recovered.has_checkpoint or recovered.preferences.language != "en":
                raise RuntimeError("Profile smoke test failed.")
            recovered.resume()
            if recovered.session.history[0].san != "e4":
                raise RuntimeError("Recovery smoke test failed.")
            path = Path(folder) / "smoke.pgn"
            save_pgn(recovered.session, path)
            if load_pgn(path).history[0].san != "e4":
                raise RuntimeError("PGN smoke test failed.")
            recovered.execute("resign")
            recovered.menu()
            recovered.set_page("stats")
            renderer.draw_if_needed(recovered)
            if recovered.stats["total"] != 1:
                raise RuntimeError("Statistics smoke test failed.")
            recovered.set_page("menu")
            recovered.configure("mode", "computer")
            recovered.configure("difficulty", "medium")
            recovered.configure("human_color", "black")
            recovered.start()
            deadline = monotonic()+5
            while recovered.session.computer_turn and monotonic() < deadline:
                recovered.update()
                sleep(.01)
            if recovered.session.computer_turn or recovered.worker.last_result is None:
                raise RuntimeError("Background AI smoke test failed.")
            renderer.draw_if_needed(recovered)
            recovered.close()
            return {"status": "passed", "version": __version__,
                    "pygame": pygame.version.ver, "tk": tk_version,
                    "checks": ["sprites", "render", "move", "preferences", "recovery", "PGN", "statistics", "background AI"]}
    finally:
        pygame.quit()
