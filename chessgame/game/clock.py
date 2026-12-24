"""Monotonic chess clock with increments, pause and exact undo snapshots."""
from dataclasses import dataclass
from time import monotonic


@dataclass(frozen=True)
class ClockSnapshot:
    white: float
    black: float
    active: str | None


class ChessClock:
    def __init__(self, seconds=None, increment=0, now=monotonic):
        if seconds is not None and seconds <= 0:
            raise ValueError("Clock duration must be positive.")
        if increment < 0:
            raise ValueError("Increment cannot be negative.")
        self.enabled = seconds is not None
        self.increment = increment
        self.now = now
        self.remaining = {"white": float(seconds or 0), "black": float(seconds or 0)}
        self.active = None
        self._started = now()

    def tick(self):
        current = self.now()
        if self.enabled and self.active is not None:
            self.remaining[self.active] = max(0.0, self.remaining[self.active] - max(0, current - self._started))
        self._started = current
        return self.active if self.active and self.remaining[self.active] <= 0 else None

    def start(self, color):
        self.active = color if self.enabled else None
        self._started = self.now()

    def pause(self):
        self.tick()
        self.active = None

    def snapshot(self):
        self.tick()
        return ClockSnapshot(self.remaining["white"], self.remaining["black"], self.active)

    def restore(self, snapshot):
        self.remaining = {"white": snapshot.white, "black": snapshot.black}
        self.active = snapshot.active if self.enabled else None
        self._started = self.now()

    def complete_move(self, mover, next_color, ended=False):
        # Session ticks before validating a move; don't charge the validation time.
        if self.enabled:
            self.remaining[mover] += self.increment
        self.start(None if ended else next_color)
