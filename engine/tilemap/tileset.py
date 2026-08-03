"""Tileset: a sliced source image, and the tiles cut from it.

A tileset is one image (e.g. "assets/ground_tiles.png") cut into a grid of
equal-sized tiles, addressed by index (0, 1, 2, ... left-to-right,
top-to-bottom). This is the same convention every 2D tile editor uses, so
art made for Tiled/LDtk-style workflows drops in without reformatting.

Slicing happens once and is cached: `TilesetLoader` cuts the source image
into per-tile `Texture` objects the first time a tileset is requested, and
every `TilemapRenderer` drawing from that tileset reuses the same cut
textures. Re-slicing per draw call would be needlessly expensive for a
system that is, by nature, drawn every frame.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from engine.rendering.renderer import Renderer, Texture


@dataclass
class Tile:
    """One entry in a Tileset.

    Attributes:
        index: Position in the tileset, left-to-right then top-to-bottom.
        texture: The sliced sub-image for this tile.
        solid: Whether `TilemapCollider2D` should treat cells painted with
            this tile as collidable. Defaults to True so a freshly painted
            tile collides out of the box -- the common case for ground and
            walls -- and can be flipped off per-tile for decoration layers.
    """

    index: int
    texture: Texture
    solid: bool = True


class Tileset:
    """A sliced source image, ready to paint onto a Tilemap.

    Attributes:
        source_path: Project-relative path to the source image.
        tile_width / tile_height: Size of one tile, in source pixels.
        tiles: Every sliced tile, indexed by position.
    """

    def __init__(
        self,
        source_path: str,
        tile_width: int,
        tile_height: int,
        tiles: list[Tile],
        columns: int,
    ) -> None:
        self.source_path = source_path
        self.tile_width = tile_width
        self.tile_height = tile_height
        self.tiles = tiles
        self.columns = columns

    def get_tile(self, index: int) -> Optional[Tile]:
        """The tile at `index`, or None if out of range."""
        if 0 <= index < len(self.tiles):
            return self.tiles[index]
        return None

    def __len__(self) -> int:
        return len(self.tiles)

    def __repr__(self) -> str:
        return f"<Tileset '{self.source_path}' {len(self.tiles)} tiles>"


class TilesetLoader:
    """Loads and slices tileset images, caching the result per source path.

    Args:
        renderer: Used to load the source image and cut sub-textures.
        resources: Used to resolve project-relative paths.
    """

    def __init__(self, renderer: Optional[Renderer], project_root: Path | str) -> None:
        self.renderer = renderer
        self.project_root = Path(project_root)
        self._cache: dict[tuple[str, int, int], Tileset] = {}

    def load(
        self, source_path: str, tile_width: int, tile_height: int
    ) -> Optional[Tileset]:
        """Load (or return a cached) Tileset sliced at the given tile size.

        Returns None if the image is missing, unreadable, or no renderer
        is available -- never raises, matching every other asset loader in
        the engine: a broken tileset path should not crash the game.
        """
        if not source_path or self.renderer is None:
            return None
        key = (source_path, tile_width, tile_height)
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        absolute = self.project_root / source_path
        try:
            full_texture = self.renderer.load_texture(absolute)
        except (FileNotFoundError, ValueError):
            return None

        tileset = self._slice(source_path, full_texture, tile_width, tile_height)
        self._cache[key] = tileset
        return tileset

    def _slice(
        self, source_path: str, full_texture: Texture, tile_width: int, tile_height: int
    ) -> Tileset:
        columns = max(1, full_texture.width // tile_width)
        rows = max(1, full_texture.height // tile_height)

        tiles: list[Tile] = []
        for row in range(rows):
            for column in range(columns):
                sub = self.renderer.cut_subimage(
                    full_texture,
                    column * tile_width,
                    row * tile_height,
                    tile_width,
                    tile_height,
                )
                tiles.append(Tile(index=len(tiles), texture=sub))

        return Tileset(source_path, tile_width, tile_height, tiles, columns)

    def clear_cache(self) -> None:
        """Drop every cached tileset."""
        self._cache.clear()
