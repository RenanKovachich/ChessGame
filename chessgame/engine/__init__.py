"""Public game-engine API. Importing it does not import Pygame."""
from .board import Board, Move, Outcome

__all__ = ["Board", "Move", "Outcome"]
