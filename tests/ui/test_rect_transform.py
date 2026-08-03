import pytest

from engine.components.rect_transform import (
    ANCHOR_BOTTOM_RIGHT,
    ANCHOR_CENTER,
    ANCHOR_STRETCH,
    ANCHOR_TOP_LEFT,
    RectTransform,
)
from engine.math.vector2 import Vector2


def test_center_anchor_default() -> None:
    rt = RectTransform(size=Vector2(100, 50))
    rect = rt.compute_rect(1280, 720)
    assert rect.center == Vector2(640, 360)
    assert rect.width == 100
    assert rect.height == 50


def test_top_left_point_anchor() -> None:
    rt = RectTransform(*ANCHOR_TOP_LEFT, anchored_position=Vector2(120, 35), size=Vector2(200, 30))
    rect = rt.compute_rect(1280, 720)
    assert rect.x == pytest.approx(20)
    assert rect.y == pytest.approx(20)


def test_bottom_right_point_anchor() -> None:
    rt = RectTransform(*ANCHOR_BOTTOM_RIGHT, anchored_position=Vector2(-60, -30), size=Vector2(100, 40))
    rect = rt.compute_rect(1280, 720)
    assert rect.x + rect.width == pytest.approx(1280 - 10)
    assert rect.y + rect.height == pytest.approx(720 - 10)


def test_full_stretch_fills_canvas() -> None:
    rt = RectTransform(*ANCHOR_STRETCH)
    rect = rt.compute_rect(1280, 720)
    assert (rect.x, rect.y, rect.width, rect.height) == (0, 0, 1280, 720)


def test_stretch_only_one_axis() -> None:
    """Full width, fixed height -- a top bar."""
    rt = RectTransform(Vector2(0, 0), Vector2(1, 0), size=Vector2(0, 50))
    rect = rt.compute_rect(1280, 720)
    assert rect.width == 1280
    assert rect.height == 50


def test_contains_point() -> None:
    rt = RectTransform(*ANCHOR_CENTER, size=Vector2(200, 100))
    rect = rt.compute_rect(1280, 720)
    assert rect.contains(Vector2(640, 360)) is True
    assert rect.contains(Vector2(0, 0)) is False


def test_contains_is_inclusive_of_edges() -> None:
    rect = RectTransform(*ANCHOR_TOP_LEFT, anchored_position=Vector2(50, 50), size=Vector2(100, 100)).compute_rect(800, 600)
    assert rect.contains(Vector2(rect.x, rect.y)) is True
    assert rect.contains(Vector2(rect.x + rect.width, rect.y + rect.height)) is True


def test_serialization_round_trip() -> None:
    rt = RectTransform(Vector2(0, 0), Vector2(1, 1), Vector2(5, -5), Vector2(300, 150))
    data = rt.to_dict()
    restored = RectTransform()
    restored.apply_dict(data)
    assert restored.anchor_min == Vector2(0, 0)
    assert restored.anchor_max == Vector2(1, 1)
    assert restored.anchored_position == Vector2(5, -5)
    assert restored.size == Vector2(300, 150)


def test_resolution_independence() -> None:
    """A center-anchored element must recenter itself at any resolution."""
    rt = RectTransform(*ANCHOR_CENTER, size=Vector2(100, 50))
    small = rt.compute_rect(640, 360)
    large = rt.compute_rect(1920, 1080)
    assert small.center == Vector2(320, 180)
    assert large.center == Vector2(960, 540)
