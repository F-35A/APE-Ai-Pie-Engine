"""Tests for TilemapCollider2D via the real PhysicsWorld."""

import pytest

from engine.components.collider2d import BoxCollider2D, CircleCollider2D
from engine.components.grid import Grid
from engine.components.rigidbody2d import BodyType, Rigidbody2D
from engine.components.tilemap import Tilemap
from engine.components.tilemap_collider2d import TilemapCollider2D
from engine.math.vector2 import Vector2
from engine.physics.physics_world import PhysicsWorld
from engine.scene.scene import Scene

STEP = 1.0 / 60.0


def build_floor(scene: Scene, cell_size=Vector2(1, 1)) -> Tilemap:
    grid_obj = scene.create_object("Grid")
    grid_obj.add_component(Grid(cell_size))
    ground = scene.create_object("Ground", parent=grid_obj)
    tilemap = Tilemap()
    ground.add_component(tilemap)
    ground.add_component(TilemapCollider2D())
    tilemap.fill_rect((-10, -2), (10, -2), 0)
    return tilemap


def drop_box(scene: Scene, x: float, y: float) -> tuple:
    obj = scene.create_object("Box")
    obj.transform.position = Vector2(x, y)
    obj.add_component(BoxCollider2D(size=Vector2(1, 1)))
    body = Rigidbody2D()
    obj.add_component(body)
    return obj, body


def simulate(world: PhysicsWorld, scene: Scene, steps: int) -> None:
    for _ in range(steps):
        world.step(scene, STEP)


# --- Basic collision ----------------------------------------------------------


def test_box_rests_on_tile_floor() -> None:
    world = PhysicsWorld()
    scene = Scene("T")
    build_floor(scene)
    obj, _ = drop_box(scene, 0.5, 5)

    simulate(world, scene, 300)

    # Tile cell (0,-2) spans y in [-2,-1]; box half-height 0.5 -> rests ~-0.5.
    assert obj.transform.position.y == pytest.approx(-0.5, abs=0.05)


def test_circle_rests_on_tile_floor() -> None:
    world = PhysicsWorld()
    scene = Scene("T")
    build_floor(scene)
    obj = scene.create_object("Ball")
    obj.transform.position = Vector2(0.5, 5)
    obj.add_component(CircleCollider2D(radius=0.5))
    obj.add_component(Rigidbody2D())

    simulate(world, scene, 300)

    assert obj.transform.position.y == pytest.approx(-0.5, abs=0.06)


def test_body_falls_through_erased_tile() -> None:
    world = PhysicsWorld()
    scene = Scene("T")
    tilemap = build_floor(scene)
    tilemap.erase_tile((0, -2))
    obj, _ = drop_box(scene, 0.5, 3)

    simulate(world, scene, 180)

    assert obj.transform.position.y < -5  # still falling, no floor caught it


def test_body_lands_on_neighboring_tile_after_erase() -> None:
    """Erasing one tile must not affect its neighbors' collision."""
    world = PhysicsWorld()
    scene = Scene("T")
    tilemap = build_floor(scene)
    tilemap.erase_tile((0, -2))
    obj, _ = drop_box(scene, 1.5, 5)  # lands on cell (1, -2), untouched

    simulate(world, scene, 300)

    assert obj.transform.position.y == pytest.approx(-0.5, abs=0.05)


def test_running_along_tile_floor_stays_grounded() -> None:
    world = PhysicsWorld()
    scene = Scene("T")
    build_floor(scene)
    obj, body = drop_box(scene, -8.5, 5)
    simulate(world, scene, 120)  # let it land
    resting_y = obj.transform.position.y

    for _ in range(240):
        body.velocity = Vector2(4.0, body.velocity.y)
        world.step(scene, STEP)

    assert obj.transform.position.y == pytest.approx(resting_y, abs=0.05)
    assert obj.transform.position.x > 0  # actually travelled


def test_tilemap_is_immovable() -> None:
    world = PhysicsWorld()
    scene = Scene("T")
    build_floor(scene)
    ground = scene.find("Ground")
    drop_box(scene, 0.5, 3)

    simulate(world, scene, 200)

    assert ground.transform.world_position == Vector2(0, 0)


def test_static_tilemap_pairs_are_skipped_in_broadphase() -> None:
    """Two tilemap colliders never move each other; skip early."""
    world = PhysicsWorld()
    scene = Scene("T")
    build_floor(scene)
    grid2 = scene.create_object("Grid2")
    grid2.add_component(Grid(Vector2(1, 1)))
    wall = scene.create_object("Wall", parent=grid2)
    tm2 = Tilemap()
    wall.add_component(tm2)
    wall.add_component(TilemapCollider2D())
    tm2.fill_rect((5, -2), (5, 5), 0)

    world.step(scene, STEP)

    assert world.last_pair_checks == 0


# --- Bounds and culling in physics ---------------------------------------------


def test_only_nearby_tiles_are_checked_for_a_falling_body() -> None:
    """A huge floor must not make every step cost proportional to its size."""
    world = PhysicsWorld()
    scene = Scene("T")
    grid_obj = scene.create_object("Grid")
    grid_obj.add_component(Grid(Vector2(1, 1)))
    ground = scene.create_object("Ground", parent=grid_obj)
    tilemap = Tilemap()
    ground.add_component(tilemap)
    tilemap_collider = TilemapCollider2D()
    ground.add_component(tilemap_collider)
    tilemap.fill_rect((-5000, -2), (5000, -2), 0)  # 10001 cells

    box = scene.create_object("Box")
    box.transform.position = Vector2(0.5, 0)
    box.add_component(BoxCollider2D(size=Vector2(1, 1)))

    cells = list(tilemap_collider.solid_cells_overlapping(
        box.get_component(BoxCollider2D).bounds
    ))
    assert len(cells) < 10  # only the cells actually near the box


def test_bounds_covers_the_painted_region() -> None:
    scene = Scene("T")
    tilemap = build_floor(scene)
    collider = scene.find("Ground").get_component(TilemapCollider2D)

    bounds = collider.bounds
    assert bounds.min.x == pytest.approx(-10.0)
    assert bounds.max.x == pytest.approx(11.0)


def test_empty_tilemap_has_zero_size_bounds() -> None:
    scene = Scene("T")
    grid_obj = scene.create_object("Grid")
    grid_obj.add_component(Grid(Vector2(1, 1)))
    ground = scene.create_object("Ground", parent=grid_obj)
    ground.add_component(Tilemap())
    collider = TilemapCollider2D()
    ground.add_component(collider)

    assert collider.bounds.half_extents == Vector2.zero()


# --- Rectangular (oblique top-down) cells --------------------------------------


def test_rectangular_cells_collide_correctly() -> None:
    """The oblique top-down template's non-square tiles must still collide right."""
    world = PhysicsWorld()
    scene = Scene("T")
    grid_obj = scene.create_object("Grid")
    grid_obj.add_component(Grid(Vector2(1, 0.5)))
    ground = scene.create_object("Ground", parent=grid_obj)
    tilemap = Tilemap()
    ground.add_component(tilemap)
    ground.add_component(TilemapCollider2D())
    tilemap.fill_rect((-10, -4), (10, -4), 0)  # cell y=-4 spans world y[-2,-1.5]

    obj, _ = drop_box(scene, 0.5, 5)
    simulate(world, scene, 300)

    # Tile top surface at y=-1.5; box half-height 0.5 -> rests at -1.0.
    assert obj.transform.position.y == pytest.approx(-1.0, abs=0.05)


# --- Triggers on tilemaps -------------------------------------------------------


def test_tilemap_can_be_a_trigger_zone() -> None:
    world = PhysicsWorld()
    scene = Scene("T")
    grid_obj = scene.create_object("Grid")
    grid_obj.add_component(Grid(Vector2(1, 1)))
    zone = scene.create_object("Water", parent=grid_obj)
    tilemap = Tilemap()
    zone.add_component(tilemap)
    zone.add_component(TilemapCollider2D(is_trigger=True))
    tilemap.fill_rect((-5, -2), (5, -2), 0)

    obj, body = drop_box(scene, 0.5, 5)
    simulate(world, scene, 180)

    # A trigger must not physically stop the body -- it should pass through.
    assert obj.transform.position.y < -3
