"""Headless desktop state and a cancellable background AI worker."""
from copy import deepcopy
from dataclasses import replace
from queue import SimpleQueue, Empty
from threading import Event, Thread
from time import monotonic
from uuid import uuid4
from chessgame.persistence.profile import Profile, record_finished, summarize
from chessgame.persistence.checkpoint import encode_session, decode_session, MAX_PLIES
from chessgame.engine import Board, Move
from chessgame.engine.ai import time_budget
from chessgame.engine.uci import analyze_with_engine
from chessgame.game.session import GameConfig, GameSession
from .controller import GameController

TIME_PRESETS = ((None, 0), (300, 0), (600, 5), (900, 10))


class SessionController(GameController):
    def __init__(self, session):
        super().__init__(session.board)
        self.session = session

    def select_square(self, pos):
        if self.session.computer_turn:
            return False
        return super().select_square(pos)

    def choose_promotion(self, symbol):
        if self.session.computer_turn:
            return False
        return super().choose_promotion(symbol)

    def request_draw_claim(self):
        self._synchronize()
        if self.session.computer_turn or self.board.outcome or self.pending_promotion:
            return
        if self.session.claim_draw():
            self.cancel_selection()
        elif not self.board.outcome:
            self.claim_mode = True
            self.notice = "Selecione o lance que permite reivindicar empate."

    def _submit(self, target, promotion=None):
        if self.selected is None:
            return False
        move = Move(self.selected, target, promotion)
        if self.claim_mode:
            success = self.session.claim_draw(move)
            self.cancel_selection()
            if not success:
                self.notice = "O lance não permite reivindicar empate."
            return success
        success = self.session.play(move)
        self.cancel_selection()
        return success


class AIWorker:
    """Never mutates the live board; results are identified by a generation."""
    def __init__(self):
        self.generation = 0
        self.active = False
        self._stop = None
        self._results = SimpleQueue()
        self.last_result = None
        self._threads = []

    def cancel(self):
        if self._stop:
            self._stop.set()
        self.generation += 1
        self.active = False
        self.last_result = None

    def start(self, board, difficulty, *, budget=None, executable=None):
        self.cancel()
        token = self.generation
        snapshot = deepcopy(board, {id(board._undo_stack): []})
        stop = Event()
        self._stop = stop
        self.active = True

        def run():
            try:
                result = analyze_with_engine(snapshot, difficulty, stop=stop, budget=budget, executable=executable)
                self._results.put((token, result, None))
            except Exception:
                # A failure is surfaced to the UI rather than silently stuck.
                self._results.put((token, None, "Falha no computador. Tente reiniciar a partida."))

        self._threads = [thread for thread in self._threads if thread.is_alive()]
        thread = Thread(target=run, daemon=True, name="ChessGame-AI")
        self._threads.append(thread)
        thread.start()

    def shutdown(self):
        # Only at application exit; allow a cancelled UCI subprocess to be
        # killed/reaped before the daemon thread disappears.
        self.cancel()
        deadline = monotonic() + 1.5
        for thread in self._threads:
            thread.join(max(0.0, deadline-monotonic()))

    def poll(self):
        while True:
            try:
                token, result, error = self._results.get_nowait()
            except Empty:
                return None
            if token == self.generation and self.active:
                self.active = False
                self.last_result = result
                return result.move if result else None, error


class DesktopController:
    def __init__(self, store=None, *, stockfish_path=None):
        self.store = store
        self.stockfish_path = stockfish_path
        self.profile = store.load() if store else Profile()
        self.config = self.profile.config
        self.page = "menu"
        self.game_id = None
        self.tracked = True
        self._persist_marker = None
        self._last_save = 0.0
        self._stats_revision = 0
        self._storage_failed = False
        self.preview = Board()
        self.session = None
        self.game = None
        self.worker = AIWorker()
        self.confirm = None
        self.notice = "Perfil inválido ou indisponível. Confira os dados locais." if store and store.warning else ""
        self.scroll = 0
        self.ai_failed = False

    @property
    def preferences(self):
        return self.profile.preferences

    @property
    def has_checkpoint(self):
        return self.profile.checkpoint is not None

    @property
    def stats(self):
        return summarize(self.profile)

    def _save_profile(self):
        if self.store is None:
            return
        try:
            self.store.save(self.profile)
            self._storage_failed = False
        except (OSError, ValueError, TypeError):
            self._storage_failed = True
            self.notice = "Não foi possível salvar os dados locais."

    def set_preference(self, field, value):
        self.profile.preferences = replace(self.preferences, **{field: value})
        self.notice = ""
        self._save_profile()

    def set_page(self, page):
        if not self.in_game and page in ("menu", "settings", "stats"):
            self.page = page
            self.confirm = None
            self.notice = ""

    def persist(self, *, force=False):
        """Checkpoint on revisions; timed sessions flush at most every 5 s."""
        if not self.session:
            return
        now = monotonic()
        marker = (self.game_id, self.session.board.revision, len(self.session.history), self.session.board.outcome)
        changed = marker != self._persist_marker
        clock_due = (self.session.clock.enabled and not self.session.board.outcome and now-self._last_save >= 5)
        if not force and not changed and not clock_due:
            return
        if self.tracked and self.game_id and record_finished(self.profile, self.session, self.game_id):
            self._stats_revision += 1
        if self.store:
            self.profile.checkpoint = (encode_session(self.session, self.game_id, self.tracked)
                                       if self.preferences.autosave else None)
            self._save_profile()
            if self.preferences.autosave and not self.session.board.outcome and len(self.session.history) > MAX_PLIES:
                self.notice = "Limite de 1.200 meio-lances do salvamento automático atingido."
        self._persist_marker, self._last_save = marker, now

    def resume(self):
        if not self.has_checkpoint:
            return
        try:
            session, game_id, tracked = decode_session(self.profile.checkpoint)
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
            self.notice = "A partida salva está inválida. Inicie uma nova."
            self.profile.checkpoint = None
            self._save_profile()
            return
        self.start(session, game_id=game_id, tracked=tracked)
        session.clock.start(session.board.turn)
        self.persist(force=True)

    def close(self):
        if self.session:
            self.session.tick()
            self.persist(force=True)
        self.worker.shutdown()

    @property
    def in_game(self):
        return self.session is not None

    def configure(self, field, value):
        self.config = replace(self.config, **{field: value})
        self.profile.config = self.config
        self.notice = ""
        self._save_profile()

    def set_time(self, index):
        seconds, increment = TIME_PRESETS[index]
        self.config = replace(self.config, seconds=seconds, increment=increment)
        self.profile.config = self.config
        self.notice = ""
        self._save_profile()

    def start(self, session=None, *, game_id=None, tracked=True):
        if self.session:
            self.persist(force=True)
        self.worker.cancel()
        self.session = session or GameSession(self.config)
        self.game_id = game_id or uuid4().hex
        self.tracked = tracked
        self._persist_marker = None
        self.page = "menu"
        self.game = SessionController(self.session)
        self.confirm = None
        self.notice = ""
        self.scroll = 0
        self.ai_failed = False
        self.persist(force=True)

    def menu(self):
        self.worker.cancel()
        if self.session:
            self.session.tick()
            self.persist(force=True)
            self.session.clock.pause()
        self.session = self.game = None
        self.page = "menu"
        self.confirm = None
        self.notice = "Não foi possível salvar os dados locais." if self._storage_failed else ""
        self.scroll = 0

    def restart(self):
        if self.session:
            self.start(GameSession(self.session.config))

    def undo(self):
        if self.session and self.session.can_undo:
            self.worker.cancel()
            self.session.undo()
            self.game.cancel_selection()
            self.scroll = 0
            self.notice = ""
            self.confirm = None
            self.ai_failed = False
            self.persist(force=True)

    def select(self, pos):
        if self.game and not self.confirm:
            if self.game.select_square(pos):
                self.scroll = 0
                self.notice = ""
                self.persist(force=True)

    def promote(self, piece):
        if self.game and not self.confirm:
            if self.game.choose_promotion(piece):
                self.scroll = 0
                self.notice = ""
                self.persist(force=True)

    def update(self):
        if not self.session:
            return
        self.session.tick()
        if self.session.board.outcome:
            if self.worker.active:
                self.worker.cancel()
            self.persist()
            return
        response = self.worker.poll()
        if response is not None and self.session.computer_turn:
            move, error = response
            if error or move is None:
                self.notice = error or "O computador não encontrou um lance."
                self.ai_failed = True
            elif self.session.play(move):
                self.scroll = 0
                self.game.cancel_selection()
            elif not self.session.board.outcome:
                self.notice = "Lance do computador descartado. Reinicie ou desfaça."
                self.ai_failed = True
        if self.session.computer_turn and not self.worker.active and not self.ai_failed:
            difficulty = self.session.config.difficulty
            clock = self.session.clock
            remaining = clock.remaining[self.session.board.turn] if clock.enabled else None
            budget = time_budget(difficulty, remaining, clock.increment)
            self.worker.start(self.session.board, difficulty, budget=budget, executable=self.stockfish_path)
        self.persist()

    def request_confirmation(self, action):
        if action == "clear_stats" and not self.in_game and self.profile.records:
            self.confirm = action
        elif action in ("new", "import_replace") and self.has_checkpoint and not self.in_game:
            self.confirm = action
        elif self.session and (self.session.history or action == "resign") and not self.session.board.outcome:
            self.confirm = action
        else:
            self.execute(action)

    def execute(self, action):
        self.confirm = None
        if action == "menu":
            self.menu()
        elif action == "restart":
            self.restart()
        elif action == "new":
            self.start()
        elif action == "clear_stats" and not self.in_game:
            self.profile.records.clear()
            self._stats_revision += 1
            self._save_profile()
        elif action == "resign" and self.session:
            self.worker.cancel()
            self.session.resign()
            self.game.cancel_selection()
            self.persist(force=True)

    def scroll_history(self, direction):
        if self.session:
            rows = (len(self.session.history) + 1) // 2
            self.scroll = max(0, min(max(0, rows - 7), self.scroll + direction))

    @property
    def clock_labels(self):
        if not self.session or not self.session.clock.enabled:
            return ("--:--", "--:--")
        import math
        values = []
        for color in ("white", "black"):
            seconds = max(0, math.ceil(self.session.clock.remaining[color]))
            values.append(f"{seconds // 60:02}:{seconds % 60:02}")
        return tuple(values)

    @property
    def view_state(self):
        if not self.in_game:
            return (self.page, self.config, self.preferences, self.has_checkpoint, self._stats_revision, self.confirm, self.notice)
        return ("game", self.game.view_state, len(self.session.history), self.scroll,
                self.clock_labels, self.worker.active, self.worker.last_result, self.confirm, self.notice, self.preferences)
