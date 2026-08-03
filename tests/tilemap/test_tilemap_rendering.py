"""Tests for TilemapRenderer + RenderSystem integration."""

import pytest

from engine.components.camera import Camera
from engine.components.grid import Grid
from engine.components.sprite_renderer import SpriteRenderer
from engine.components.tilemap import Tilemap
from engine.components.tilemap_renderer import TilemapRenderer
from engine.math.vector2 import Vector2
from engine.rendering.color import Color
from engine.rendering.render_system import RenderSystem
from engine.resources.resource_manager import ResourceManager
from engine.scene.scene import Scene
from engine.tilemap.tileset import TilesetLoader
from tests.rendering.test_render_system import FakeRenderer


@pytest.fixture
def system(tmp_path):
    renderer = FakeRenderer()
    resources = ResourceManager(tmp_path, renderer)
    loader = TilesetLoader(renderer, tmp_path)
    return RenderSystem(renderer, resources, loader), renderer


def make_scene_with_grid():
    scene = Scene("Test")
    camera_obj = scene.create_object("Camera")
    camera_obj.add_component(Camera(orthographic_size=5.0))
    grid_obj = scene.create_object("Grid")
    grid_obj.add_component(Grid(Vector2(1, 1)))
    tilemap_obj = scene.create_object("Ground", parent=grid_obj)
    tilemap = Tilemap()
    tilemap_obj.add_component(tilemap)
    renderer_component = TilemapRenderer()
    tilemap_obj.add_component(renderer_component)
    return scene, tilemap, renderer_component


def test_empty_tilemap_draws_nothing(system) -> None:
    render_system, renderer = system
    scene, _, _ = make_scene_with_grid()

    render_system.render(scene)

    assert renderer.draw_count == 0


def test_painted_cells_draw_as_placeholder_rects(system) -> None:
    render_system, renderer = system
    scene, tilemap, tr = make_scene_with_grid()
    tilemap.fill_rect((0, 0), (2, 0), 1)  # 3 cells, no tileset assigned

    render_system.render(scene)

    assert len(renderer.rect_calls) == 3


def test_tilemap_color_tints_the_placeholder(system) -> None:
    render_system, renderer = system
    scene, tilemap, tr = make_scene_with_grid()
    tr.color = Color(10, 20, 30)
    tilemap.set_tile((0, 0), 1)

    render_system.render(scene)

    assert renderer.rect_calls[0]["color"] == Color(10, 20, 30)


def test_invisible_tilemap_renderer_is_skipped(system) -> None:
    render_system, renderer = system
    scene, tilemap, tr = make_scene_with_grid()
    tilemap.set_tile((0, 0), 1)
    tr.visible = False

    render_system.render(scene)

    assert renderer.draw_count == 0


def test_disabled_component_is_skipped(system) -> None:
    render_system, renderer = system
    scene, tilemap, tr = make_scene_with_grid()
    tilemap.set_tile((0, 0), 1)
    tr.enabled = False

    render_system.render(scene)

    assert renderer.draw_count == 0


def test_inactive_object_is_skipped(system) -> None:
    render_system, renderer = system
    scene, tilemap, tr = make_scene_with_grid()
    tilemap.set_tile((0, 0), 1)
    tr.game_object.active = False

    render_system.render(scene)

    assert renderer.draw_count == 0


def test_missing_grid_is_skipped_not_fatal(system) -> None:
    """A Tilemap outside any Grid must not crash rendering."""
    render_system, renderer = system
    scene = Scene("Test")
    scene.create_object("Camera").add_component(Camera())

    orphan = scene.create_object("Orphan")
    orphan.add_component(Tilemap()).set_tile((0, 0), 1)
    orphan.add_component(TilemapRenderer())

    render_system.render(scene)  # must not raise

    assert renderer.draw_count == 0


def test_only_cells_in_camera_view_are_drawn(system) -> None:
    """A huge map must not cost proportional to its total size."""
    render_system, renderer = system
    scene, tilemap, tr = make_scene_with_grid()
    tilemap.fill_rect((-200, 0), (200, 0), 1)  # 401 cells, far wider than view

    render_system.render(scene)

    assert 0 < len(renderer.rect_calls) < 401


def test_far_away_tiles_are_culled(system) -> None:
    render_system, renderer = system
    scene, tilemap, tr = make_scene_with_grid()
    tilemap.set_tile((0, 0), 1)
    tilemap.set_tile((500, 500), 1)

    render_system.render(scene)

    assert render_system.last_culled_count == 0  # far tile isn't even generated
    assert len(renderer.rect_calls) == 1


def test_sorting_layer_orders_tiles_against_sprites(system) -> None:
    """A foreground tile layer must be able to draw over a sprite."""
    render_system, renderer = system
    scene, tilemap, tr = make_scene_with_grid()
    tr.sorting_layer = 10
    tr.color = Color(9, 9, 9)
    tilemap.set_tile((0, 0), 1)

    sprite_obj = scene.create_object("Sprite")
    sprite_obj.add_component(SpriteRenderer(color=Color(1, 1, 1), sorting_layer=0))

    render_system.render(scene)

    # background sprite drawn first (layer 0), tile drawn after (layer 10)
    assert renderer.rect_calls[0]["color"] == Color(1, 1, 1)
    assert renderer.rect_calls[1]["color"] == Color(9, 9, 9)


def test_rectangular_grid_cells_render_at_correct_size(system) -> None:
    """The oblique top-down template's non-square cells must draw correctly."""
    render_system, renderer = system
    scene = Scene("T")
    scene.create_object("Camera").add_component(Camera(orthographic_size=5.0))
    grid_obj = scene.create_object("Grid")
    grid_obj.add_component(Grid(Vector2(1, 0.5)))
    tm_obj = scene.create_object("Ground", parent=grid_obj)
    tilemap = Tilemap()
    tm_obj.add_component(tilemap)
    tm_obj.add_component(TilemapRenderer())
    tilemap.set_tile((0, 0), 1)

    render_system.render(scene)

    size = renderer.rect_calls[0]["size"]
    assert size.x > size.y  # wider than tall, matching the 1:0.5 cell ratio
