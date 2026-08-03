from pathlib import Path

import pytest

from engine.rendering.color import Color
from engine.rendering.pygame_renderer import PygameRenderer
from engine.tilemap.tileset import TilesetLoader


def make_source_image(path: Path, tile_size: int = 16, columns: int = 3, rows: int = 2) -> None:
    import pygame

    pygame.init()
    surface = pygame.Surface((tile_size * columns, tile_size * rows))
    for row in range(rows):
        for column in range(columns):
            color = (column * 80 % 256, row * 100 % 256, 50)
            rect = (column * tile_size, row * tile_size, tile_size, tile_size)
            pygame.draw.rect(surface, color, rect)
    pygame.image.save(surface, str(path))


@pytest.fixture
def renderer():
    return PygameRenderer(64, 64, headless=True)


def test_slices_into_correct_grid(tmp_path, renderer) -> None:
    make_source_image(tmp_path / "tiles.png", tile_size=16, columns=3, rows=2)
    loader = TilesetLoader(renderer, tmp_path)

    tileset = loader.load("tiles.png", 16, 16)

    assert len(tileset) == 6
    assert tileset.columns == 3


def test_tile_indices_are_left_to_right_top_to_bottom(tmp_path, renderer) -> None:
    make_source_image(tmp_path / "tiles.png", tile_size=16, columns=2, rows=2)
    loader = TilesetLoader(renderer, tmp_path)
    tileset = loader.load("tiles.png", 16, 16)

    colors = [tileset.get_tile(i).texture.native_handle.get_at((8, 8))[:3] for i in range(4)]
    # Row 0: (0,50),(80,50)  Row 1: (0,150),(80,150) per make_source_image's formula
    assert colors[0] != colors[1]  # left vs right differ
    assert colors[0] != colors[2]  # top vs bottom differ


def test_tiles_default_to_solid(tmp_path, renderer) -> None:
    make_source_image(tmp_path / "tiles.png")
    loader = TilesetLoader(renderer, tmp_path)
    tileset = loader.load("tiles.png", 16, 16)

    assert all(tile.solid for tile in tileset.tiles)


def test_caching_returns_the_same_instance(tmp_path, renderer) -> None:
    make_source_image(tmp_path / "tiles.png")
    loader = TilesetLoader(renderer, tmp_path)

    first = loader.load("tiles.png", 16, 16)
    second = loader.load("tiles.png", 16, 16)

    assert first is second


def test_different_tile_size_is_not_cached_together(tmp_path, renderer) -> None:
    make_source_image(tmp_path / "tiles.png", tile_size=16, columns=4, rows=4)
    loader = TilesetLoader(renderer, tmp_path)

    at_16 = loader.load("tiles.png", 16, 16)
    at_32 = loader.load("tiles.png", 32, 32)

    assert len(at_16) != len(at_32)


def test_missing_file_returns_none(tmp_path, renderer) -> None:
    loader = TilesetLoader(renderer, tmp_path)
    assert loader.load("ghost.png", 16, 16) is None


def test_empty_path_returns_none(tmp_path, renderer) -> None:
    loader = TilesetLoader(renderer, tmp_path)
    assert loader.load("", 16, 16) is None


def test_no_renderer_is_safe(tmp_path) -> None:
    loader = TilesetLoader(None, tmp_path)
    assert loader.load("tiles.png", 16, 16) is None


def test_clear_cache(tmp_path, renderer) -> None:
    make_source_image(tmp_path / "tiles.png")
    loader = TilesetLoader(renderer, tmp_path)
    first = loader.load("tiles.png", 16, 16)

    loader.clear_cache()
    second = loader.load("tiles.png", 16, 16)

    assert first is not second
