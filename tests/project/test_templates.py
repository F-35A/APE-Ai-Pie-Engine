"""Tests for project templates and their starter scenes."""

import pytest

import engine.components  # noqa: F401
from engine.ai_integration.command_executor import SceneCommandExecutor
from engine.components.camera import Camera
from engine.components.grid import Grid
from engine.components.rigidbody2d import Rigidbody2D
from engine.components.tilemap import Tilemap
from engine.components.tilemap_collider2d import TilemapCollider2D
from engine.components.tilemap_renderer import TilemapRenderer
from engine.physics.physics_world import PhysicsWorld
from engine.project.templates import TEMPLATES, ProjectTemplate, build_starter_scene, get_template
from engine.scene.scene import Scene


def build(template, tilemap_enabled=None):
    info = get_template(template)
    if tilemap_enabled is None:
        tilemap_enabled = info.defaults.tilemap
    scene = Scene(template if isinstance(template, str) else template.value)
    executor = SceneCommandExecutor(scene)
    build_starter_scene(template, executor, tilemap_enabled)
    return scene


# --- General shape ------------------------------------------------------------


@pytest.mark.parametrize("template", list(ProjectTemplate))
def test_every_template_has_exactly_one_camera(template) -> None:
    scene = build(template)
    assert len(scene.find_components(Camera)) == 1


@pytest.mark.parametrize("template", list(ProjectTemplate))
def test_every_template_runs_a_physics_step_without_error(template) -> None:
    scene = build(template)
    PhysicsWorld().step(scene, 1 / 60)  # must not raise


@pytest.mark.parametrize("template", list(ProjectTemplate))
def test_template_respects_explicit_tilemap_override(template) -> None:
    """The wizard lets a user override the recommended tilemap default."""
    default = get_template(template).defaults.tilemap
    overridden = build(template, tilemap_enabled=not default)
    assert (overridden.find_component(Grid) is not None) == (not default)


def test_unknown_template_falls_back_to_empty() -> None:
    from engine.project.templates import ProjectTemplate as PT

    assert PT.from_any("NonsenseTemplate") is PT.EMPTY_2D


# --- Empty2D -------------------------------------------------------------------


def test_empty_has_only_a_camera_by_default() -> None:
    scene = build(ProjectTemplate.EMPTY_2D)
    assert [obj.name for obj in scene.root_objects] == ["Main Camera"]


def test_empty_with_tilemap_has_no_painted_tiles() -> None:
    """Empty2D is the genuinely blank starting point, even with the toggle on."""
    scene = build(ProjectTemplate.EMPTY_2D, tilemap_enabled=True)
    tilemap = scene.find_component(Tilemap)
    assert tilemap is not None
    assert len(tilemap) == 0


# --- Platformer ------------------------------------------------------------------


def test_platformer_player_has_gravity_and_falls() -> None:
    scene = build(ProjectTemplate.PLATFORMER)
    player = scene.find("Player")
    body = player.get_component(Rigidbody2D)
    assert body.gravity_scale == 1.0

    world = PhysicsWorld()
    for _ in range(60):
        world.step(scene, 1 / 60)
    assert player.transform.position.y < 2.0  # actually fell


def test_platformer_tile_floor_is_solid() -> None:
    scene = build(ProjectTemplate.PLATFORMER, tilemap_enabled=True)
    ground = scene.find("Ground")
    assert ground.get_component(TilemapCollider2D) is not None

    world = PhysicsWorld()
    for _ in range(300):
        world.step(scene, 1 / 60)
    player = scene.find("Player")
    assert player.transform.position.y > -5  # landed, didn't fall through


def test_platformer_without_tilemap_has_placeholder_ground() -> None:
    from engine.components.sprite_renderer import SpriteRenderer

    scene = build(ProjectTemplate.PLATFORMER, tilemap_enabled=False)
    ground = scene.find("Ground")
    assert ground.get_component(SpriteRenderer) is not None
    assert ground.get_component(TilemapCollider2D) is None


def test_platformer_tile_floor_and_placeholder_floor_settle_similarly() -> None:
    """Both starting points should feel like the same game, just with/without tiles."""
    tiled = build(ProjectTemplate.PLATFORMER, tilemap_enabled=True)
    plain = build(ProjectTemplate.PLATFORMER, tilemap_enabled=False)

    for scene in (tiled, plain):
        world = PhysicsWorld()
        for _ in range(300):
            world.step(scene, 1 / 60)

    tiled_y = tiled.find("Player").transform.position.y
    plain_y = plain.find("Player").transform.position.y
    assert abs(tiled_y - plain_y) < 2.0  # roughly comparable resting heights


# --- TopDown / TopDownAngled -----------------------------------------------------


@pytest.mark.parametrize("template", [ProjectTemplate.TOPDOWN, ProjectTemplate.TOPDOWN_ANGLED])
def test_topdown_player_has_no_gravity(template) -> None:
    scene = build(template)
    body = scene.find("Player").get_component(Rigidbody2D)
    assert body.gravity_scale == 0.0


@pytest.mark.parametrize("template", [ProjectTemplate.TOPDOWN, ProjectTemplate.TOPDOWN_ANGLED])
def test_topdown_floor_is_walkable_not_solid(template) -> None:
    """Regression: top-down floor tiles must not block the player standing on them.

    An earlier version gave every painted tile a collider by default,
    which is correct for a platformer's platforms but means a top-down
    player could never walk on their own default-painted floor.
    """
    scene = build(template, tilemap_enabled=True)
    ground_objects = [
        obj for obj in scene.iter_objects() if obj.get_component(Tilemap) is not None
    ]
    assert ground_objects, "expected a tile layer"
    for obj in ground_objects:
        assert obj.get_component(TilemapCollider2D) is None


@pytest.mark.parametrize("template", [ProjectTemplate.TOPDOWN, ProjectTemplate.TOPDOWN_ANGLED])
def test_topdown_player_can_move_freely_across_its_floor(template) -> None:
    scene = build(template, tilemap_enabled=True)
    player = scene.find("Player")
    body = player.get_component(Rigidbody2D)

    world = PhysicsWorld()
    for _ in range(120):
        body.velocity = __import__("engine.math.vector2", fromlist=["Vector2"]).Vector2(3, 2)
        world.step(scene, 1 / 60)

    assert player.transform.position.x > 2.0
    assert player.transform.position.y > 1.0


def test_topdown_angled_uses_rectangular_cells() -> None:
    scene = build(ProjectTemplate.TOPDOWN_ANGLED, tilemap_enabled=True)
    grid = scene.find_component(Grid)
    assert grid.cell_size.x != grid.cell_size.y


def test_topdown_straight_uses_square_cells() -> None:
    scene = build(ProjectTemplate.TOPDOWN, tilemap_enabled=True)
    grid = scene.find_component(Grid)
    assert grid.cell_size.x == grid.cell_size.y


def test_topdown_floor_has_tiles_painted() -> None:
    scene = build(ProjectTemplate.TOPDOWN, tilemap_enabled=True)
    tilemap = scene.find_component(Tilemap)
    assert len(tilemap) > 0


# --- VisualNovel -------------------------------------------------------------------


def test_visual_novel_has_no_physics_objects() -> None:
    scene = build(ProjectTemplate.VISUAL_NOVEL)
    assert scene.find_components(Rigidbody2D) == []


def test_visual_novel_defaults_physics_and_tilemap_off() -> None:
    info = get_template(ProjectTemplate.VISUAL_NOVEL)
    assert info.defaults.physics is False
    assert info.defaults.tilemap is False


def test_visual_novel_has_a_background() -> None:
    from engine.components.sprite_renderer import SpriteRenderer

    scene = build(ProjectTemplate.VISUAL_NOVEL)
    background = scene.find("Background")
    assert background is not None
    assert background.get_component(SpriteRenderer) is not None


# --- Custom ------------------------------------------------------------------------


def test_custom_is_minimal_like_empty() -> None:
    scene = build(ProjectTemplate.CUSTOM)
    assert [obj.name for obj in scene.root_objects] == ["Main Camera"]
