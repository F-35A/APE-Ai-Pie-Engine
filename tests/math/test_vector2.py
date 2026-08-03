import math

import pytest

from engine.math.vector2 import Vector2


def test_arithmetic() -> None:
    a = Vector2(1, 2)
    b = Vector2(3, 5)
    assert a + b == Vector2(4, 7)
    assert b - a == Vector2(2, 3)
    assert a * 3 == Vector2(3, 6)
    assert 3 * a == Vector2(3, 6)
    assert a * Vector2(2, 4) == Vector2(2, 8)
    assert Vector2(6, 8) / 2 == Vector2(3, 4)
    assert -a == Vector2(-1, -2)


def test_magnitude_and_normalize() -> None:
    v = Vector2(3, 4)
    assert v.magnitude == 5.0
    assert v.sqr_magnitude == 25.0
    assert v.normalized().approximately(Vector2(0.6, 0.8))


def test_normalizing_zero_vector_is_safe() -> None:
    assert Vector2.zero().normalized() == Vector2.zero()


def test_dot_and_distance() -> None:
    assert Vector2(1, 0).dot(Vector2(0, 1)) == 0.0
    assert Vector2(0, 0).distance_to(Vector2(3, 4)) == 5.0


def test_rotation() -> None:
    rotated = Vector2(1, 0).rotated(90)
    assert rotated.approximately(Vector2(0, 1))
    assert Vector2(1, 0).rotated(360).approximately(Vector2(1, 0))


def test_immutability() -> None:
    v = Vector2(1, 2)
    with pytest.raises(Exception):
        v.x = 99  # type: ignore[misc]


def test_unpacking() -> None:
    x, y = Vector2(7, 9)
    assert (x, y) == (7, 9)


def test_from_any_accepts_multiple_shapes() -> None:
    assert Vector2.from_any([1, 2]) == Vector2(1, 2)
    assert Vector2.from_any((3, 4)) == Vector2(3, 4)
    assert Vector2.from_any({"x": 5, "y": 6}) == Vector2(5, 6)
    assert Vector2.from_any(Vector2(7, 8)) == Vector2(7, 8)


def test_from_any_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        Vector2.from_any("nonsense")
