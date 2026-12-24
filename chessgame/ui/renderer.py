"""Pygame display only: reuse static board, sprites, and unchanged frames."""
from dataclasses import dataclass
import pygame
from .assets import AssetCache

COLORS = {"white": "Brancas", "black": "Pretas"}
RESULTS = {
    "checkmate": "Xeque-mate",
    "stalemate": "Afogamento",
    "insufficient_material": "Material insuficiente",
    "fivefold_repetition": "Repeticao quintupla",
    "seventyfive_moves": "Regra dos 75 lances",
    "threefold_repetition": "Repeticao tripla",
    "fifty_moves": "Regra dos 50 lances",
}


@dataclass(frozen=True)
class BoardLayout:
    width: int
    height: int

    def __post_init__(self):
        if self.width < 8 or self.height < 8:
            raise ValueError("The display must fit eight rows and columns.")

    @property
    def tile_width(self):
        return self.width // 8

    @property
    def tile_height(self):
        return self.height // 8

    def square_at(self, pos):
        x, y = pos
        if type(x) is not int or type(y) is not int:
            return None
        if 0 <= x < self.tile_width * 8 and 0 <= y < self.tile_height * 8:
            return x // self.tile_width, y // self.tile_height
        return None

    def rect(self, pos):
        x, y = pos
        return pygame.Rect(x * self.tile_width, y * self.tile_height,
                           self.tile_width, self.tile_height)


def caption(controller):
    board = controller.board
    if board.outcome:
        result = (f"{COLORS[board.outcome.winner]} venceram" if board.outcome.winner else "Empate")
        return f"ChessGame - {result} ({RESULTS[board.outcome.reason]}) | R: reiniciar"
    if controller.pending_promotion:
        return "ChessGame - Promocao: Q / R / B / N | Esc: cancelar"
    if controller.notice:
        return f"ChessGame - {controller.notice}"
    check = " | Xeque!" if board.is_in_check(board.turn) else ""
    return f"ChessGame - Vez: {COLORS[board.turn]}{check} | D: reivindicar empate | R: reiniciar"


class Renderer:
    def __init__(self, display):
        self.display = display
        self.layout = BoardLayout(*display.get_size())
        self.assets = AssetCache(self.layout.tile_width, self.layout.tile_height)
        self.assets.preload()
        self.font = pygame.font.Font(None, 36)
        self.small_font = pygame.font.Font(None, 23)
        self.background = pygame.Surface(display.get_size()).convert()
        self.background.fill("white")
        # Background and rects never change for a fixed-size window.
        self.rects = {}
        for y in range(8):
            for x in range(8):
                rect = self.layout.rect((x, y))
                self.rects[(x, y)] = rect
                color = (220, 208, 194) if (x + y) % 2 == 0 else (53, 53, 53)
                pygame.draw.rect(self.background, color, rect)
        self.overlay = pygame.Surface(display.get_size(), pygame.SRCALPHA)
        self.overlay.fill((0, 0, 0, 125))
        self._last_state = None

    def draw_if_needed(self, controller, *, force=False):
        """Return whether a frame was presented; idle calls do zero drawing."""
        state = controller.view_state
        if not force and state == self._last_state:
            return False
        board = controller.board
        self.display.blit(self.background, (0, 0))
        for x, y in controller.highlights:
            highlight = (100, 249, 83) if (x + y) % 2 == 0 else (0, 228, 10)
            pygame.draw.rect(self.display, highlight, self.rects[(x, y)])
        for piece in board.pieces():
            sprite = self.assets.get(piece.color, piece.notation)
            self.display.blit(sprite, sprite.get_rect(center=self.rects[piece.pos].center))
        if controller.pending_promotion:
            self._draw_modal("Escolha a promocao", "Q: Rainha | R: Torre | B: Bispo | N: Cavalo")
        elif board.outcome:
            message = (f"{COLORS[board.outcome.winner]} venceram!" if board.outcome.winner else "Empate!")
            self._draw_modal(message, RESULTS[board.outcome.reason] + "  |  R: nova partida")
        pygame.display.set_caption(caption(controller))
        pygame.display.flip()
        self._last_state = state
        return True

    def _draw_modal(self, message, hint):
        self.display.blit(self.overlay, (0, 0))
        title = self.font.render(message, True, (24, 42, 62))
        subtitle = self.small_font.render(hint, True, (55, 70, 85))
        width = min(self.display.get_width() - 30, max(title.get_width(), subtitle.get_width()) + 48)
        panel = pygame.Rect(0, 0, width, 122)
        panel.center = self.display.get_rect().center
        pygame.draw.rect(self.display, (251, 251, 249), panel, border_radius=12)
        self.display.blit(title, title.get_rect(center=(panel.centerx, panel.y + 41)))
        self.display.blit(subtitle, subtitle.get_rect(center=(panel.centerx, panel.y + 83)))
