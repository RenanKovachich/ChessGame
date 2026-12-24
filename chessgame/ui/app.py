"""Event-driven desktop application: wait for events instead of polling at 60 Hz."""
import pygame
from .controller import GameController
from .renderer import Renderer

WINDOW_SIZE = (600, 600)
PROMOTION_KEYS = {
    pygame.K_q: "Q", pygame.K_r: "R", pygame.K_b: "B", pygame.K_n: "N"
}
REDRAW_EVENTS = frozenset(
    getattr(pygame, name) for name in (
        "VIDEOEXPOSE", "WINDOWEXPOSED", "WINDOWSHOWN", "WINDOWRESTORED"
    ) if hasattr(pygame, name)
)


def handle_event(event, controller, layout):
    """Translate a Pygame input event into controller actions."""
    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        pos = layout.square_at(event.pos)
        if pos is not None:
            controller.select_square(pos)
    elif event.type == pygame.KEYDOWN:
        if event.key == pygame.K_ESCAPE:
            controller.cancel_selection()
        elif controller.pending_promotion:
            if event.key in PROMOTION_KEYS:
                controller.choose_promotion(PROMOTION_KEYS[event.key])
        elif event.key == pygame.K_r:
            controller.restart()
        elif event.key == pygame.K_d:
            controller.request_draw_claim()


def main():
    pygame.init()
    try:
        screen = pygame.display.set_mode(WINDOW_SIZE)
        controller = GameController()
        renderer = Renderer(screen)
        renderer.draw_if_needed(controller)
        while True:
            # No clock/animation exists in this phase, so it is safe to wait.
            # Drain queued events together; exposure events force a repaint.
            events = [pygame.event.wait(), *pygame.event.get()]
            force = False
            for event in events:
                if event.type == pygame.QUIT:
                    return
                if event.type in REDRAW_EVENTS:
                    force = True
                else:
                    handle_event(event, controller, renderer.layout)
            renderer.draw_if_needed(controller, force=force)
    finally:
        pygame.quit()
