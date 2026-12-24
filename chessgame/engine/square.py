"""Logical board square; no coordinates in pixels or graphical state."""


class Square:
    __slots__ = ("x", "y", "pos", "coord", "occupying_piece")

    def __init__(self, x, y):
        self.x, self.y = x, y
        self.pos = (x, y)
        self.coord = chr(ord("a") + x) + str(8 - y)
        self.occupying_piece = None
