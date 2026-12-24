"""Modern desktop event loop, file dialogs and action dispatch."""
import pygame
from .desktop_controller import DesktopController
from .desktop_renderer import DesktopRenderer, SIZE
from .app import REDRAW_EVENTS, PROMOTION_KEYS
from chessgame.game.pgn import load_pgn, save_pgn
from chessgame.persistence.profile import ProfileStore
from .i18n import tr


def _file_dialog(save=False, language="pt"):
    """Use the system file chooser (Tk is bundled with standard Windows Python)."""
    t = lambda text: tr(language, text)
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
        if save:
            return filedialog.asksaveasfilename(parent=root, title=t("Salvar partida"),
                defaultextension=".pgn", initialfile="ChessGame.pgn", filetypes=[(t("Partida PGN"), "*.pgn")])
        return filedialog.askopenfilename(parent=root, title=t("Abrir partida"),
            filetypes=[(t("Partida PGN"), "*.pgn"), (t("Todos os arquivos"), "*.*")])
    finally:
        root.destroy()


def _exchange(state, save):
    session = state.session
    if session:
        session.tick()
        session.clock.pause()
        state.worker.cancel()
    try:
        path = _file_dialog(save, state.preferences.language)
        if path:
            if save:
                if session:
                    save_pgn(session, path)
                    state.notice = "Partida salva em PGN."
            else:
                imported = load_pgn(path)
                state.start(imported, tracked=False)
                state.notice = "PGN importado como partida local, sem relógio."
    except Exception as exc:
        key = "Não foi possível salvar: {detail}" if save else "Não foi possível abrir: {detail}"
        state.notice = tr(state.preferences.language, key, detail=tr(state.preferences.language, str(exc)))
    finally:
        if session is not None and state.session is session and not session.board.outcome:
            session.clock.start(session.board.turn)
            state.persist(force=True)


def dispatch(action, state):
    if action is None:
        return
    if action == "cancel":
        if not state.confirm and not state.in_game and state.page != "menu":
            state.set_page("menu")
        state.confirm = None
        if state.game:
            state.game.cancel_selection()
        return
    if state.confirm:
        if action == "confirm":
            if state.confirm == "import_replace":
                state.confirm = None
                _exchange(state, False)
            else:
                state.execute(state.confirm)
        return
    if state.game and state.game.pending_promotion:
        if action.startswith("promote:"):
            state.promote(action.split(":")[1])
        return
    if not state.in_game and action in ("settings", "stats", "back"):
        state.set_page("menu" if action == "back" else action)
    elif not state.in_game and action == "clear_stats":
        state.request_confirmation(action)
    elif not state.in_game and action.startswith("lang:"):
        state.set_preference("language", action.split(":")[1])
    elif not state.in_game and action.startswith("theme:"):
        state.set_preference("theme", action.split(":")[1])
    elif not state.in_game and action.startswith("hints:"):
        state.set_preference("hints", action.endswith(":on"))
    elif not state.in_game and action.startswith("autosave:"):
        state.set_preference("autosave", action.endswith(":on"))
    elif not state.in_game and action == "resume":
        state.resume()
    elif action.startswith("mode:") and not state.in_game:
        state.configure("mode", action.split(":")[1])
    elif action.startswith("level:") and not state.in_game:
        state.configure("difficulty", action.split(":")[1])
    elif action.startswith("color:") and not state.in_game:
        state.configure("human_color", action.split(":")[1])
    elif action.startswith("time:") and not state.in_game:
        state.set_time(int(action.split(":")[1]))
    elif action == "start" and not state.in_game and state.page == "menu":
        state.request_confirmation("new")
    elif action == "import" and not state.in_game and state.page == "menu":
        if state.has_checkpoint:
            state.request_confirmation("import_replace")
        else:
            _exchange(state, False)
    elif state.in_game:
        if action in ("menu", "restart", "resign"):
            state.request_confirmation(action)
        elif action == "undo":
            state.undo()
        elif action == "draw":
            state.game.request_draw_claim()
            state.persist()
        elif action == "export":
            _exchange(state, True)
        elif action == "previous":
            state.scroll_history(1)
        elif action == "next":
            state.scroll_history(-1)


def handle_event(event, state, renderer):
    if event.type == pygame.MOUSEMOTION:
        renderer.hover = renderer.action_at(event.pos)
    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        action = renderer.action_at(event.pos)
        if action:
            dispatch(action, state)
        elif state.in_game and not state.confirm and not state.game.pending_promotion:
            flipped = state.session.config.mode == "computer" and state.session.config.human_color == "black"
            pos = renderer.board_at(event.pos, flipped)
            if pos is not None:
                state.select(pos)
    elif event.type == pygame.MOUSEWHEEL and state.in_game:
        state.scroll_history(event.y)
    elif event.type == pygame.KEYDOWN:
        if event.key == pygame.K_ESCAPE:
            dispatch("cancel", state)
        elif state.confirm:
            if event.key == pygame.K_RETURN:
                dispatch("confirm", state)
        elif state.game and state.game.pending_promotion:
            if event.key in PROMOTION_KEYS:
                state.promote(PROMOTION_KEYS[event.key])
        elif state.in_game:
            action = {pygame.K_u: "undo", pygame.K_r: "restart", pygame.K_d: "draw",
                      pygame.K_s: "export"}.get(event.key)
            if action:
                dispatch(action, state)
        elif event.key == pygame.K_RETURN:
            dispatch("start", state)


def main(*, stockfish_path=None):
    pygame.init()
    state = DesktopController(store=ProfileStore(), stockfish_path=stockfish_path)
    try:
        screen = pygame.display.set_mode(SIZE)
        pygame.display.set_caption("ChessGame | Renan Kovachich")
        renderer = DesktopRenderer(screen)
        pygame.display.set_icon(renderer.assets.get("white", "K"))
        renderer.draw_if_needed(state)
        while True:
            # With clocks and AI, wake only at the cadence needed; untimed
            # local games and menu wait indefinitely for external events.
            timed = state.in_game and state.session.clock.enabled and not state.session.board.outcome
            thinking = state.in_game and (state.worker.active or state.session.computer_turn and not state.ai_failed)
            timeout = 55 if thinking else 100 if timed else 0
            first = pygame.event.wait(timeout)
            events = [first, *pygame.event.get()]
            force = False
            state.update()
            renderer.draw_if_needed(state)
            for event in events:
                if event.type == pygame.QUIT:
                    return
                if event.type in REDRAW_EVENTS:
                    force = True
                else:
                    handle_event(event, state, renderer)
                    # Keep hit targets in sync when multiple clicks are queued
                    # during a screen transition or promotion.
                    if event.type in (pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN):
                        renderer.draw_if_needed(state)
            state.update()
            renderer.draw_if_needed(state, force=force)
    finally:
        state.close()
        pygame.quit()
