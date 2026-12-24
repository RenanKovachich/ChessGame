"""Modern, static-layout Pygame interface. Draw only when view state changes."""
import pygame
from .assets import AssetCache
from .desktop_controller import TIME_PRESETS
from .i18n import tr

SIZE = (1120, 760)
BOARD_X, BOARD_Y, TILE = 32, 119, 70
BOARD_SIZE = TILE * 8
PANEL_X, PANEL_W = 620, 468
BG = (15, 23, 33)
PANEL = (24, 35, 48)
CARD = (32, 45, 59)
BORDER = (48, 64, 79)
TEXT = (239, 244, 244)
MUTED = (162, 181, 190)
ACCENT = (103, 218, 172)
ACCENT_DARK = (22, 57, 49)
LIGHT = (209, 220, 212)
DARK = (104, 137, 127)
BOARD_THEMES = {
    "sage": (LIGHT, DARK),
    "wood": ((236, 218, 188), (156, 111, 74)),
    "blue": ((213, 227, 240), (104, 133, 164)),
}
LAST_LIGHT = (232, 214, 138)
LAST_DARK = (191, 174, 103)
COLORS = {"white": "Brancas", "black": "Pretas"}
LEVELS = {"easy": "Fácil", "medium": "Médio", "hard": "Difícil"}
TIME_LABELS = ("Sem relógio", "5 min", "10 + 5", "15 + 10")
RESULTS = {
    "checkmate": "Xeque-mate", "stalemate": "Afogamento",
    "insufficient_material": "Material insuficiente",
    "fivefold_repetition": "Repetição quíntupla", "seventyfive_moves": "75 lances",
    "threefold_repetition": "Repetição tripla", "fifty_moves": "50 lances",
    "timeout": "Tempo esgotado", "timeout_draw": "Tempo esgotado · rei isolado",
    "resignation": "Desistência", "recorded_result": "Resultado do PGN",
}


class DesktopRenderer:
    def __init__(self, display):
        self.display = display
        self.assets = AssetCache(TILE, TILE, modern=True)
        self.assets.preload()
        self._fonts = {}
        self._last = None
        self.buttons = []
        self.hover = None
        self.language = "pt"
        self.theme = None
        self._board_background = pygame.Surface((BOARD_SIZE, BOARD_SIZE)).convert()
        self._set_theme("sage")
        self.shade = pygame.Surface(SIZE, pygame.SRCALPHA)
        self.shade.fill((4, 9, 16, 180))

    def t(self, value, **values):
        return tr(self.language, str(value), **values)

    def _set_theme(self, theme):
        if theme == self.theme:
            return
        light, dark = BOARD_THEMES[theme]
        for y in range(8):
            for x in range(8):
                pygame.draw.rect(self._board_background, light if (x+y)%2 == 0 else dark,
                                 (x*TILE, y*TILE, TILE, TILE))
        self.theme = theme

    def font(self, size, bold=False):
        key = size, bold
        if key not in self._fonts:
            font_path = pygame.font.match_font("segoeui,dejavusans,arial", bold=bold)
            self._fonts[key] = pygame.font.Font(font_path, size)
        return self._fonts[key]

    def text(self, value, x, y, size=18, color=TEXT, bold=False, align="left", max_width=None):
        value = self.t(value)
        font = self.font(size, bold)
        if max_width:
            while len(value) > 1 and font.size(value)[0] > max_width:
                value = value[:-2].rstrip() + "…"
        surface = font.render(value, True, color)
        rect = surface.get_rect()
        if align == "right":
            rect.topright = (x, y)
        elif align == "center":
            rect.midtop = (x, y)
        else:
            rect.topleft = (x, y)
        self.display.blit(surface, rect)

    def notice_text(self, value, x, y, width):
        words = self.t(value).split()
        font = self.font(13)
        rows, line = [], ""
        for word in words:
            candidate = (line + " " + word).strip()
            if line and font.size(candidate)[0] > width:
                rows.append(line)
                line = word
            else:
                line = candidate
        if line:
            rows.append(line)
        for i, text in enumerate(rows[:2]):
            if i == 1 and len(rows) > 2:
                text += "…"
            self.text(text, x, y + i * 16, 13, ACCENT, max_width=width)

    def box(self, rect, color=PANEL, border=None, radius=12):
        rect = pygame.Rect(rect)
        pygame.draw.rect(self.display, color, rect, border_radius=radius)
        if border:
            pygame.draw.rect(self.display, border, rect, width=1, border_radius=radius)
        return rect

    def button(self, action, label, rect, *, primary=False, selected=False, enabled=True, size=16):
        rect = pygame.Rect(rect)
        color = ACCENT if primary and enabled else (ACCENT_DARK if selected and enabled else CARD)
        border = ACCENT if selected else (MUTED if self.hover == action and enabled else BORDER)
        self.box(rect, color, None if primary else border, 9)
        label_color = BG if primary and enabled else (ACCENT if selected else TEXT) if enabled else (114, 131, 141)
        label = self.t(label)
        font = self.font(size, True)
        while size > 10 and font.size(label)[0] > rect.width - 12:
            size -= 1
            font = self.font(size, True)
        text = font.render(label, True, label_color)
        self.display.blit(text, text.get_rect(center=rect.center))
        if enabled:
            self.buttons.append((action, rect))

    def action_at(self, pos):
        return next((action for action, rect in reversed(self.buttons) if rect.collidepoint(pos)), None)

    @staticmethod
    def board_at(pos, flipped=False):
        x, y = pos
        if BOARD_X <= x < BOARD_X + BOARD_SIZE and BOARD_Y <= y < BOARD_Y + BOARD_SIZE:
            col, row = (x-BOARD_X)//TILE, (y-BOARD_Y)//TILE
            return (7-col, 7-row) if flipped else (col, row)
        return None

    @staticmethod
    def piece_rect(pos, flipped):
        x, y = pos
        if flipped:
            x, y = 7-x, 7-y
        return pygame.Rect(BOARD_X + x*TILE, BOARD_Y + y*TILE, TILE, TILE)

    def draw_board(self, board, *, flipped=False, selected=None, highlights=(), last=None):
        self.display.blit(self._board_background, (BOARD_X, BOARD_Y))
        if last:
            for pos in (last.origin, last.target):
                rect = self.piece_rect(pos, flipped)
                pygame.draw.rect(self.display, LAST_LIGHT if sum(pos)%2 == 0 else LAST_DARK, rect)
        if selected is not None:
            rect = self.piece_rect(selected, flipped)
            pygame.draw.rect(self.display, (155, 219, 165), rect)
            pygame.draw.rect(self.display, (29, 105, 76), rect, width=3)
        if board.is_in_check(board.turn):
            king = next(p for p in board.pieces(board.turn) if p.notation == "K")
            pygame.draw.rect(self.display, (190, 99, 96), self.piece_rect(king.pos, flipped))
        for piece in board.pieces():
            sprite = self.assets.get(piece.color, piece.notation)
            self.display.blit(sprite, sprite.get_rect(center=self.piece_rect(piece.pos, flipped).center))
        for pos in highlights:
            if pos == selected:
                continue
            rect = self.piece_rect(pos, flipped)
            if board.get_piece_from_pos(pos) is None:
                pygame.draw.circle(self.display, (43, 92, 70), rect.center, 8)
            else:
                pygame.draw.rect(self.display, (34, 115, 75), rect.inflate(-4, -4), width=4, border_radius=8)
        for i in range(8):
            col = 7-i if flipped else i
            rank = i+1 if flipped else 8-i
            self.text(str(rank), BOARD_X+4, BOARD_Y+i*TILE+3, 11,
                      (52, 77, 68) if i%2 == 0 else (232, 241, 234), True)
            self.text(chr(97+col), BOARD_X+(i+1)*TILE-4, BOARD_Y+BOARD_SIZE-16, 11,
                      (52, 77, 68) if (i+7)%2 == 0 else (232, 241, 234), True, "right")

    def player_bar(self, state, color, y):
        session = state.session
        active = session.board.turn == color and not session.board.outcome
        self.box((BOARD_X, y, BOARD_SIZE, 42), CARD, ACCENT if active else BORDER, 8)
        piece = self.assets.get(color, "K")
        icon = pygame.transform.smoothscale(piece, (22, 28))
        self.display.blit(icon, (BOARD_X+10, y+7))
        opponent = session.config.mode == "computer" and color != session.config.human_color
        label = "Computador" if opponent else ("Você" if session.config.mode == "computer" else COLORS[color])
        self.text(label, BOARD_X+41, y+5, 17, TEXT, True)
        self.text(COLORS[color] if opponent or session.config.mode == "computer" else ("Em jogo" if active else "Aguardando"),
                  BOARD_X+42, y+24, 11, MUTED)
        clock = state.clock_labels[0 if color == "white" else 1]
        self.box((BOARD_X+BOARD_SIZE-106, y+5, 97, 32), ACCENT if active else BG, None, 6)
        self.text(clock, BOARD_X+BOARD_SIZE-57, y+7, 20, BG if active else TEXT, True, "center")

    def _header(self, page):
        self.text("ChessGame", 32, 19, 30, TEXT, True)
        self.text("Xadrez clássico", 218, 30, 14, MUTED)
        if page == "game":
            self.button("menu", "Menu", (990, 19, 98, 34))
        elif page == "menu":
            self.button("settings", "Configurações", (784, 19, 148, 34))
            self.button("stats", "Estatísticas", (942, 19, 146, 34))
        else:
            self.button("back", "Voltar", (990, 19, 98, 34))

    def draw_menu(self, state):
        self._header("menu")
        self.text("Tabuleiro", BOARD_X, 83, 23, TEXT, True)
        self.draw_board(state.preview)
        self.text("Peças originais · jogo offline", BOARD_X, 694, 14, MUTED)
        self.box((PANEL_X, 70, PANEL_W, 658), PANEL, BORDER, 14)
        x = PANEL_X+22; w = PANEL_W-44
        self.text("Nova partida", x, 91, 26, TEXT, True)
        self.text("Modo de jogo", x, 140, 15, MUTED, True)
        self.button("mode:local", "2 jogadores", (x, 165, 207, 48),
                    selected=state.config.mode=="local")
        self.button("mode:computer", "Contra o computador", (x+217, 165, 207, 48),
                    selected=state.config.mode=="computer")
        cpu = state.config.mode == "computer"
        if cpu:
            self.text("Dificuldade", x, 234, 15, MUTED, True)
            for i, (key, label) in enumerate(LEVELS.items()):
                self.button("level:"+key, label, (x+i*144, 258, 136, 40),
                            selected=state.config.difficulty==key)
            description = {"easy": "Lances aleatórios · ideal para iniciantes",
                           "medium": "Busca tática e avaliação posicional",
                           "hard": "Busca avançada · até 3 s por lance"}[state.config.difficulty]
            if state.stockfish_path and state.config.difficulty == "hard":
                description = "Motor UCI externo (opcional)"
            self.text(description, x, 301, 12, MUTED, max_width=w)
            self.text("Jogar com", x, 320, 15, MUTED, True)
            for i, color in enumerate(("white","black")):
                self.button("color:"+color, COLORS[color], (x+i*217, 344, 207, 40),
                            selected=state.config.human_color==color)
            time_y = 408
        else:
            time_y = 241
        self.text("Tempo de partida (min + s/lance)", x, time_y, 15, MUTED, True)
        for i, label in enumerate(TIME_LABELS):
            self.button("time:"+str(i), label, (x+(i%2)*217,time_y+26+(i//2)*53,207,43),
                        selected=TIME_PRESETS[i]==(state.config.seconds,state.config.increment))
        if state.has_checkpoint:
            self.button("resume", "Continuar partida", (x, 558, 207, 50), primary=True, size=16)
            self.button("start", "Nova partida", (x+217, 558, 207, 50), size=16)
        else:
            self.button("start", "Começar partida", (x, 558, w, 50), primary=True, size=19)
        self.button("import", "Abrir partida PGN", (x, 620, w, 46))
        if state.notice:
            self.notice_text(state.notice, x, 676, w)

    def draw_settings(self, state):
        self._header("settings")
        self.text("Tabuleiro", BOARD_X, 83, 23, TEXT, True)
        self.draw_board(state.preview)
        self.box((PANEL_X, 70, PANEL_W, 658), PANEL, BORDER, 14)
        x = PANEL_X+22; w = PANEL_W-44
        prefs = state.preferences
        self.text("Configurações", x, 92, 26, TEXT, True)
        self.text("Idioma", x, 143, 15, MUTED, True)
        self.button("lang:pt", "Português", (x, 170, 207, 46), selected=prefs.language=="pt")
        self.button("lang:en", "English", (x+217, 170, 207, 46), selected=prefs.language=="en")
        self.text("Tema do tabuleiro", x, 240, 15, MUTED, True)
        for i, (theme, label) in enumerate((("sage","Verde"),("wood","Madeira"),("blue","Azul"))):
            self.button("theme:"+theme, label, (x+i*144, 267, 136, 45), selected=prefs.theme==theme)
        self.text("Mostrar destinos legais", x, 340, 15, MUTED, True)
        self.button("hints:on", "Ativado", (x, 368, 207, 44), selected=prefs.hints)
        self.button("hints:off", "Desativado", (x+217, 368, 207, 44), selected=not prefs.hints)
        self.text("Salvamento automático", x, 438, 15, MUTED, True)
        self.button("autosave:on", "Ativado", (x, 465, 207, 44), selected=prefs.autosave)
        self.button("autosave:off", "Desativado", (x+217, 465, 207, 44), selected=not prefs.autosave)
        self.text("Partidas em andamento podem ser retomadas." if prefs.autosave else "Novas partidas não serão salvas automaticamente.", x, 525, 13, MUTED, max_width=w)
        self.button("back", "Voltar", (x, 614, w, 46), primary=True)
        self.notice_text(state.notice or "Preferências salvas neste computador.", x, 678, w)

    def draw_stats(self, state):
        self._header("stats")
        self.button("clear_stats", "Limpar estatísticas", (795, 19, 185, 34), enabled=bool(state.profile.records), size=14)
        summary = state.stats
        cpu, local = summary["computer"], summary["local"]
        self.text("Estatísticas", 32, 76, 28, TEXT, True)
        rate = f'{cpu["wins"] / cpu["games"] * 100:.0f}%' if cpu["games"] else "—"
        metrics = [("Partidas concluídas", summary["total"]), ("Lances jogados", summary["plies"]),
                   ("Vitórias vs. IA", cpu["wins"]), ("Taxa de vitória vs. IA", rate)]
        for i, (label, value) in enumerate(metrics):
            x = 32+i*266
            self.box((x, 121, 258, 100), PANEL, BORDER, 12)
            self.text(label, x+15, 137, 14, MUTED, max_width=228)
            self.text(value, x+15, 161, 31, ACCENT, True)
        self.box((32, 237, 522, 214), PANEL, BORDER, 12)
        self.box((566, 237, 522, 214), PANEL, BORDER, 12)
        self.text("Contra a IA", 49, 250, 20, TEXT, True)
        self.text("Dois jogadores locais", 583, 250, 20, TEXT, True)
        for i, (label, val) in enumerate((("Partidas", cpu["games"]), ("Vitórias", cpu["wins"]),
                                         ("Empates", cpu["draws"]), ("Derrotas", cpu["losses"]))):
            self.text(label, 50, 288+i*36, 15, MUTED)
            self.text(val, 531, 285+i*36, 19, TEXT, True, "right")
        for i, (label, val) in enumerate((("Partidas", local["games"]), ("Vitórias brancas", local["white"]),
                                         ("Vitórias pretas", local["black"]), ("Empates", local["draws"]))):
            self.text(label, 584, 288+i*36, 15, MUTED)
            self.text(val, 1065, 285+i*36, 19, TEXT, True, "right")
        self.box((32, 463, 522, 268), PANEL, BORDER, 12)
        self.box((566, 463, 522, 268), PANEL, BORDER, 12)
        self.text("Desempenho por dificuldade", 49, 477, 19, TEXT, True)
        for label, pos in (("Dificuldade",49),("Partidas",222),("Vitórias",329),("Empates",399),("Derrotas",477)):
            self.text(label, pos, 512, 12, MUTED)
        for i, (level, row) in enumerate(summary["levels"].items()):
            y=538+i*42
            self.box((44,y,498,36), CARD, None, 6)
            self.text(LEVELS[level],49,y+8,15,TEXT,True)
            for col,key in ((244,"games"),(350,"wins"),(420,"draws"),(498,"losses")):
                self.text(row[key],col,y+6,17,TEXT,True,"center")
        self.text("Nenhum dado foi enviado para a internet.", 49, 682, 12, MUTED, max_width=490)
        self.text("Resultados recentes", 583, 477, 19, TEXT, True)
        for label,pos in (("Data (UTC)",583),("Modo",684),("Resultado",822),("Lances",1000)):
            self.text(label,pos,512,12,MUTED)
        if not summary["recent"]:
            self.text("Ainda não há partidas concluídas.",827,567,14,MUTED,align="center")
        for i,r in enumerate(summary["recent"]):
            y=535+i*33
            self.box((578,y,498,30), CARD, None, 5)
            self.text(r["finished_at"][:10],583,y+6,13,MUTED)
            mode = self.t("IA")+" · "+self.t(LEVELS[r["difficulty"]]) if r["mode"]=="computer" else self.t("Local")
            result = ("Empate" if r["winner"] is None else
                      ("Vitória" if r["winner"]==r["human_color"] else "Derrota")
                      if r["mode"]=="computer" else COLORS[r["winner"]])
            self.text(mode,684,y+6,13,TEXT,max_width=130)
            self.text(result,822,y+6,13,TEXT,max_width=161)
            self.text(r["plies"],1065,y+5,14,TEXT,True,"right")
        if state.notice:
            self.notice_text(state.notice, 590, 702, 470)
        
    def draw_game(self, state):
        session, controller = state.session, state.game
        board = session.board
        flipped = session.config.mode == "computer" and session.config.human_color == "black"
        self._header("game")
        top, bottom = ("white", "black") if flipped else ("black", "white")
        self.player_bar(state, top, 68)
        self.draw_board(board, flipped=flipped, selected=controller.selected, highlights=controller.highlights if state.preferences.hints else (),
                        last=session.history[-1].move if session.history else None)
        self.player_bar(state, bottom, 689)
        self.box((PANEL_X, 68, PANEL_W, 663), PANEL, BORDER, 14)
        x = PANEL_X+22; w = PANEL_W-44
        mode = self.t("Contra o computador · {level}", level=self.t(LEVELS[session.config.difficulty])) if session.config.mode=="computer" else "Dois jogadores"
        self.text(mode, x, 88, 15, MUTED, True)
        self.box((x, 117, w, 71), CARD, BORDER, 10)
        if board.outcome:
            title = "Empate" if not board.outcome.winner else self.t("{color} venceram", color=self.t(COLORS[board.outcome.winner]))
            hint = self.t(RESULTS.get(board.outcome.reason, "Fim de partida")) + " · " + session.result
        elif state.worker.active:
            title, hint = "Computador pensando…", "Aguarde o próximo lance"
        else:
            title = self.t("Vez das {color}", color=self.t(COLORS[board.turn]) if self.language=="en" else self.t(COLORS[board.turn]).lower())
            hint = "Xeque!" if board.is_in_check(board.turn) else "Selecione uma peça"
        self.text(title, x+14, 126, 21, ACCENT if not board.outcome else TEXT, True, max_width=w-28)
        self.text(hint, x+14, 155, 14, MUTED, max_width=w-28)
        self.text("Histórico", x, 206, 20, TEXT, True)
        self.text(self.t("{count} meio-lances", count=len(session.history)), x+w, 211, 13, MUTED, align="right")
        self.text("#", x+12, 239, 13, MUTED, True)
        self.text("Brancas", x+65, 239, 13, MUTED, True)
        self.text("Pretas", x+233, 239, 13, MUTED, True)
        rows = (len(session.history)+1)//2
        end = max(0, rows-state.scroll)
        start = max(0, end-7)
        if not rows:
            self.text("Os lances aparecerão aqui.", x+w//2, 321, 15, MUTED, align="center")
        for n, row in enumerate(range(start, end)):
            y = 260+n*29
            if n%2==0:
                self.box((x, y, w, 27), CARD, None, 5)
            self.text(str(row+1)+".", x+12, y+4, 14, MUTED)
            for i, col in ((0, x+65), (1,x+233)):
                index = row*2+i
                if index < len(session.history):
                    record = session.history[index]
                    self.text(record.san, col, y+3, 16, ACCENT if index==len(session.history)-1 else TEXT, True)
        self.button("previous", "↑", (x+w-86, 462, 38, 28), enabled=start>0)
        self.button("next", "↓", (x+w-40, 462, 38, 28), enabled=state.scroll>0)
        self.text("Desfazer retorna ao seu último turno" if session.config.mode=="computer" else "Desfazer restaura o último lance",
                  x, 470, 12, MUTED, max_width=w-92)
        for label, action, px, py, enabled in (
            ("Desfazer", "undo", x, 509, session.can_undo),
            ("Reiniciar", "restart", x+217, 509, True),
            ("Reivindicar empate", "draw", x, 561, not board.outcome and not session.computer_turn),
            ("Desistir", "resign", x+217, 561, not board.outcome),
        ):
            self.button(action, label, (px, py, 207, 42), enabled=enabled)
        self.button("export", "Salvar PGN", (x, 613, w, 43), primary=True)
        notice = state.notice or controller.notice
        if notice:
            self.notice_text(notice, x, 676, w)
        else:
            self.text("U desfazer  ·  D empate  ·  R reiniciar  ·  S salvar",
                      x, 678, 12, MUTED, max_width=w)
            result = state.worker.last_result
            if session.config.mode == "computer" and result is not None and result.move is not None:
                if result.engine == "stockfish":
                    info = self.t("Motor UCI · {seconds}s", seconds=f"{result.elapsed:.2f}")
                elif result.engine == "internal_fallback":
                    info = self.t("Motor externo indisponível · IA local")
                elif result.reason == "random":
                    info = self.t("IA · lance aleatório")
                else:
                    info = self.t("IA · profundidade {depth} · {nodes} nós · {seconds}s",
                                  depth=result.depth, nodes=result.nodes+result.qnodes, seconds=f"{result.elapsed:.2f}")
                self.text(info, x, 699, 12, ACCENT, max_width=w)
        if state.confirm:
            self._confirmation(state.confirm, state)
        elif controller.pending_promotion:
            self._promotion(board.turn)

    def _confirmation(self, action, state):
        self.display.blit(self.shade, (0, 0))
        self.buttons.clear()
        self.box((326, 264, 468, 210), PANEL, BORDER, 16)
        title = {"menu":"Voltar ao menu?", "restart":"Reiniciar a partida?",
                 "resign":"Desistir da partida?", "new":"Substituir a partida salva?",
                 "import_replace":"Substituir a partida salva?",
                 "clear_stats":"Apagar estatísticas locais?"}[action]
        self.text(title, 560, 292, 25, TEXT, True, "center")
        if action == "menu" and state.preferences.autosave and state.store:
            detail = "A partida poderá ser retomada no menu."
        elif action in ("new", "import_replace"):
            detail = "A partida anterior será substituída."
        elif action == "clear_stats":
            detail = "Esta ação não pode ser desfeita."
        else:
            detail = "A partida atual será encerrada." if action=="resign" else "O progresso atual será descartado."
        self.text(detail, 560, 337, 16, MUTED, align="center", max_width=430)
        self.button("cancel", "Cancelar", (350, 395, 199, 48))
        self.button("confirm", "Confirmar", (571, 395, 199, 48), primary=True)

    def _promotion(self, color):
        self.display.blit(self.shade, (0, 0))
        self.buttons.clear()
        self.box((302, 248, 516, 264), PANEL, BORDER, 16)
        self.text("Promover peão", 560, 270, 25, TEXT, True, "center")
        self.text("Escolha a nova peça", 560, 304, 15, MUTED, align="center")
        for i, (symbol, label) in enumerate(zip("QRBN", ("Rainha","Torre","Bispo","Cavalo"))):
            rect = pygame.Rect(325+i*118, 341, 108, 108)
            self.box(rect, CARD, BORDER, 9)
            sprite = self.assets.get(color, symbol)
            self.display.blit(sprite, sprite.get_rect(center=(rect.centerx, rect.y+40)))
            self.text(label, rect.centerx, rect.y+78, 14, TEXT, True, "center")
            self.buttons.append(("promote:"+symbol, rect))
        self.button("cancel", "Cancelar", (458, 461, 204, 34))

    def draw_if_needed(self, state, *, force=False):
        self.language = state.preferences.language
        self._set_theme(state.preferences.theme)
        key = (state.view_state, self.hover)
        if not force and key == self._last:
            return False
        self.display.fill(BG)
        self.buttons.clear()
        if state.in_game:
            self.draw_game(state)
        elif state.page == "settings":
            self.draw_settings(state)
        elif state.page == "stats":
            self.draw_stats(state)
        else:
            self.draw_menu(state)
        if not state.in_game and state.confirm:
            self._confirmation(state.confirm, state)
        pygame.display.flip()
        self._last = key
        return True
