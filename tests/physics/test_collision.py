import pytest

from engine.components.collider2d import BoxCollider2D, CircleCollider2D
from engine.math.vector2 import Vector2
from engine.physics.collision import detect
from engine.scene.game_object import GameObject


def make_box(position: Vector2, size: Vector2 = Vector2(1, 1)) -> BoxCollider2D:
    obj = GameObject("Box")
    obj.transform.position = position
    collider = BoxCollider2D(size=size)
    obj.add_component(collider)
    return collider


def make_circle(position: Vector2, radius: float = 0.5) -> CircleCollider2D:
    obj = GameObject("Circle")
    obj.transform.position = position
    collider = CircleCollider2D(radius=radius)
    obj.add_component(collider)
    return collider


# --- Box vs Box --------------------------------------------------------------


def test_separated_boxes_do_not_collide() -> None:
    a = make_box(Vector2(0, 0))
    b = make_box(Vector2(5, 0))
    assert detect(a, b) is None


def test_touching_boxes_exactly_do_not_collide() -> None:
    """Edge-to-edge contact is not penetration."""
    a = make_box(Vector2(0, 0))
    b = make_box(Vector2(1, 0))
    assert detect(a, b) is None


def test_overlapping_boxes_collide() -> None:
    a = make_box(Vector2(0, 0))
    b = make_box(Vector2(0.5, 0))
    contact = detect(a, b)

    assert contact is not None
    assert contact.penetration == pytest.approx(0.5)
    assert contact.normal.approximately(Vector2(1, 0))


def test_normal_points_from_a_to_b() -> None:
    a = make_box(Vector2(0, 0))
    b = make_box(Vector2(-0.5, 0))
    contact = detect(a, b)

    assert contact.normal.approximately(Vector2(-1, 0))


def test_separation_uses_shallower_axis() -> None:
    """A body walking on a floor must be pushed up, not sideways."""
    floor = make_box(Vector2(0, 0), size=Vector2(10, 1))
    player = make_box(Vector2(0, 0.4), size=Vector2(1, 1))
    contact = detect(floor, player)

    assert contact.normal.approximately(Vector2(0, 1))


def test_scale_affects_box_size() -> None:
    a = make_box(Vector2(0, 0))
    a.game_object.transform.scale = Vector2(4, 4)
    b = make_box(Vector2(1.5, 0))

    assert detect(a, b) is not None  # unscaled these would not touch


def test_offset_shifts_the_collider() -> None:
    a = make_box(Vector2(0, 0))
    a.offset = Vector2(3, 0)
    b = make_box(Vector2(3, 0))

    assert detect(a, b) is not None


# --- Circle vs Circle --------------------------------------------------------


def test_separated_circles() -> None:
    assert detect(make_circle(Vector2(0, 0)), make_circle(Vector2(3, 0))) is None


def test_overlapping_circles() -> None:
    a = make_circle(Vector2(0, 0), radius=1.0)
    b = make_circle(Vector2(1.5, 0), radius=1.0)
    contact = detect(a, b)

    assert contact is not None
    assert contact.penetration == pytest.approx(0.5)
    assert contact.normal.approximately(Vector2(1, 0))


def test_concentric_circles_do_not_crash() -> None:
    """Divide-by-zero guard: same center means no meaningful direction."""
    a = make_circle(Vector2(0, 0), radius=1.0)
    b = make_circle(Vector2(0, 0), radius=1.0)
    contact = detect(a, b)

    assert contact is not None
    assert contact.normal.magnitude == pytest.approx(1.0)


def test_diagonal_circle_normal() -> None:
    a = make_circle(Vector2(0, 0), radius=1.0)
    b = make_circle(Vector2(1, 1), radius=1.0)
    contact = detect(a, b)

    assert contact.normal.magnitude == pytest.approx(1.0)
    assert contact.normal.x == pytest.approx(contact.normal.y)


# --- Box vs Circle -----------------------------------------------------------


def test_box_and_circle_separated() -> None:
    assert detect(make_box(Vector2(0, 0)), make_circle(Vector2(5, 0))) is None


def test_box_and_circle_overlap() -> None:
    box = make_box(Vector2(0, 0), size=Vector2(2, 2))
    circle = make_circle(Vector2(1.2, 0), radius=0.5)
    contact = detect(box, circle)

    assert contact is not None
    assert contact.normal.approximately(Vector2(1, 0))


def test_circle_box_order_is_symmetric() -> None:
    """detect(a, b) and detect(b, a) must describe the same contact."""
    box = make_box(Vector2(0, 0), size=Vector2(2, 2))
    circle = make_circle(Vector2(1.2, 0), radius=0.5)

    forward = detect(box, circle)
    backward = detect(circle, box)

    assert forward.penetration == pytest.approx(backward.penetration)
    assert forward.normal.approximately(-backward.normal)


def test_circle_at_box_corner() -> None:
    box = make_box(Vector2(0, 0), size=Vector2(2, 2))
    circle = make_circle(Vector2(1.2, 1.2), radius=0.5)
    contact = detect(box, circle)

    assert contact is not None
    assert contact.normal.magnitude == pytest.approx(1.0)


def test_circle_center_inside_box() -> None:
    """Deep overlap must still produce a valid escape direction."""
    box = make_box(Vector2(0, 0), size=Vector2(4, 4))
    circle = make_circle(Vector2(0.5, 0), radius=0.5)
    contact = detect(box, circle)

    assert contact is not None
    assert contact.penetration > 0
    assert contact.normal.magnitude == pytest.approx(1.0)


# --- Contact bookkeeping -----------------------------------------------------


def test_pair_key_is_order_independent() -> None:
    a = make_box(Vector2(0, 0))
    b = make_box(Vector2(0.5, 0))

    assert detect(a, b).pair_key == detect(b, a).pair_key


def test_flipped_contact_reverses_normal() -> None:
    a = make_box(Vector2(0, 0))
    b = make_box(Vector2(0.5, 0))
    contact = detect(a, b)
    flipped = contact.flipped()

    assert flipped.collider_a is contact.collider_b
    assert flipped.normal.approximately(-contact.normal)
    assert flipped.penetration == contact.penetration


# --- Bounds ------------------------------------------------------------------


def test_bounds_contains_point() -> None:
    box = make_box(Vector2(0, 0), size=Vector2(2, 2))
    assert box.bounds.contains(Vector2(0.5, 0.5)) is True
    assert box.bounds.contains(Vector2(5, 5)) is False


def test_circle_bounds_track_radius_and_scale() -> None:
    circle = make_circle(Vector2(0, 0), radius=2.0)
    circle.game_object.transform.scale = Vector2(3, 3)

    assert circle.world_radius == pytest.approx(6.0)
    assert circle.bounds.half_extents.x == pytest.approx(6.0)
