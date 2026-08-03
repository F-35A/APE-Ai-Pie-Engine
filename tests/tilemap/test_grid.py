import pytest

from engine.components.grid import Grid
from engine.math.vector2 import Vector2
from engine.scene.game_object import GameObject


def make_grid(cell_size=Vector2(1, 1), position=Vector2.zero(), scale=Vector2.one()):
    obj = GameObject("Grid")
    obj.transform.position = position
    obj.transform.scale = scale
    grid = Grid(cell_size)
    obj.add_component(grid)
    return grid


def test_cell_to_world_default() -> None:
    grid = make_grid()
    assert grid.cell_to_world((0, 0)) == Vector2(0.5, 0.5)
    assert grid.cell_to_world((1, 0)) == Vector2(1.5, 0.5)
    assert grid.cell_to_world((0, -1)) == Vector2(0.5, -0.5)


def test_world_to_cell_round_trip() -> None:
    grid = make_grid()
    for cell in [(0, 0), (5, -3), (-2, 7)]:
        assert grid.world_to_cell(grid.cell_to_world(cell)) == cell


def test_rectangular_cells() -> None:
    """Non-square cells, as used by the oblique top-down template."""
    grid = make_grid(cell_size=Vector2(1, 0.5))
    assert grid.cell_to_world((0, 0)) == Vector2(0.5, 0.25)
    assert grid.world_to_cell(Vector2(0.5, 0.25)) == (0, 0)


def test_offset_grid_position() -> None:
    grid = make_grid(position=Vector2(10, 10))
    assert grid.cell_to_world((0, 0)) == Vector2(10.5, 10.5)
    assert grid.world_to_cell(Vector2(10.5, 10.5)) == (0, 0)


def test_scaled_grid() -> None:
    grid = make_grid(scale=Vector2(2, 2))
    assert grid.cell_to_world((0, 0)) == Vector2(1.0, 1.0)


def test_cell_world_half_extents() -> None:
    grid = make_grid(cell_size=Vector2(2, 1))
    assert grid.cell_world_half_extents() == Vector2(1.0, 0.5)


def test_negative_cells() -> None:
    grid = make_grid()
    assert grid.world_to_cell(Vector2(-0.5, -0.5)) == (-1, -1)


def test_serialization_round_trip() -> None:
    grid = Grid(Vector2(2, 3))
    data = grid.to_dict()
    restored = Grid()
    restored.apply_dict(data)
    assert restored.cell_size == Vector2(2, 3)
