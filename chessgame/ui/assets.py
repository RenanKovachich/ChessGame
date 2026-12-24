"""One cached, scaled, display-optimized surface per piece type and color."""
from pathlib import Path
import pygame

ASSET_DIR = Path(__file__).resolve().parents[2] / "data" / "imgs"
NAMES = {"P": "pawn", "R": "rook", "N": "knight", "B": "bishop", "Q": "queen", "K": "king"}


class AssetCache:
    def __init__(self, tile_width, tile_height, asset_dir=ASSET_DIR, *, modern=False):
        self._sprites = {}
        self._tile_size = tile_width, tile_height
        self._asset_dir = Path(asset_dir)
        self.modern = modern

    def get(self, color, notation):
        key = color, notation
        if key not in self._sprites:
            name = NAMES[notation]
            path = self._asset_dir / f"{color[0]}_{name}.png"
            image = pygame.image.load(str(path)).convert_alpha()
            if self.modern:
                # Preserve the sprite's aspect ratio and make the silhouette
                # legible on both square colors with a thin contrast outline.
                crop = image.get_bounding_rect(min_alpha=1)
                if crop.width and crop.height:
                    image = image.subsurface(crop)
                limit = min(self._tile_size) - (25 if notation == "P" else 17)
                ratio = limit / max(image.get_size())
                size = tuple(max(1, round(v * ratio)) for v in image.get_size())
                sprite = pygame.transform.smoothscale(image, size)
                outline = pygame.mask.from_surface(sprite, 20).to_surface(
                    setcolor=(25, 36, 43, 255) if color == "white" else (229, 238, 232, 255),
                    unsetcolor=(0, 0, 0, 0),
                )
                result = pygame.Surface((size[0] + 2, size[1] + 2), pygame.SRCALPHA)
                for offset in ((0, 1), (2, 1), (1, 0), (1, 2)):
                    result.blit(outline, offset)
                result.blit(sprite, (1, 1))
                self._sprites[key] = result
            else:
                padding = 35 if notation == "P" else 20
                size = tuple(max(1, dimension - padding) for dimension in self._tile_size)
                self._sprites[key] = pygame.transform.scale(image, size)
        return self._sprites[key]

    def preload(self):
        """Load all types so restart and even promotions require no disk I/O."""
        for color in ("white", "black"):
            for notation in NAMES:
                self.get(color, notation)
