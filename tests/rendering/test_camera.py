import pytest

from engine.components.camera import Camera
from engine.math.vector2 import Vector2
from engine.rendering.color import Color
from engine.scene.game_object import GameObject


# --- Color -------------------------------------------------------------------


def test_color_defaults_to_opaque_white() -> None:
    assert Color() == Color(255, 255, 255, 255)


def test_color_from_hex() -> None:
    assert Color.from_any("#FF8000") == Color(255, 128, 0, 255)
    assert Color.from_any("FF800040") == Color(255, 128, 0, 64)


def test_color_from_list_and_dict() -> None:
    assert Color.from_any([10, 20, 30]) == Color(10, 20, 30, 255)
    assert Color.from_any([10, 20, 30, 40]) == Color(10, 20, 30, 40)
    assert Color.from_any({"r": 1, "g": 2, "b": 3}) == Color(1, 2, 3, 255)


def test_color_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        Color.from_any("not-a-color")
    with pytest.raises(ValueError):
        Color.from_any(42)


def test_color_with_alpha() -> None:
    assert Color(1, 2, 3).with_alpha(128) == Color(1, 2, 3, 128)


# --- Camera ------------------------------------------------------------------


def make_camera(ortho_size: float = 5.0, viewport=(800, 600)) -> Camera:
    obj = GameObject("Camera")
    camera = Camera(orthographic_size=ortho_size)
    obj.add_component(camera)
    camera.set_viewport_size(*viewport)
    return camera


def test_pixels_per_unit() -> None:
    camera = make_camera(ortho_size=5.0, viewport=(800, 600))
    # 600px tall / 10 world units visible = 60 px per unit
    assert camera.pixels_per_unit == 60.0


def test_world_size_follows_aspect_ratio() -> None:
    camera = make_camera(ortho_size=5.0, viewport=(800, 600))
    size = camera.world_size
    assert size.y == 10.0
    assert size.x == pytest.approx(10.0 * (800 / 600))


def test_world_origin_maps_to_screen_center() -> None:
    camera = make_camera(viewport=(800, 600))
    assert camera.world_to_screen(Vector2.zero()).approximately(Vector2(400, 300))


def test_screen_y_is_flipped() -> None:
    camera = make_camera(ortho_size=5.0, viewport=(800, 600))
    # +1 world unit UP should move UP the screen, i.e. smaller screen Y
    up = camera.world_to_screen(Vector2(0, 1))
    assert up.y < 300
    assert up.approximately(Vector2(400, 240))


def test_world_to_screen_and_back_round_trips() -> None:
    camera = make_camera(ortho_size=7.5, viewport=(1280, 720))
    original = Vector2(3.25, -4.5)
    screen = camera.world_to_screen(original)
    assert camera.screen_to_world(screen).approximately(original)


def test_camera_position_offsets_the_view() -> None:
    camera = make_camera(viewport=(800, 600))
    camera.game_object.transform.position = Vector2(10, 0)

    # The point the camera sits on must land at screen center.
    assert camera.world_to_screen(Vector2(10, 0)).approximately(Vector2(400, 300))


def test_visibility_culling() -> None:
    camera = make_camera(ortho_size=5.0, viewport=(600, 600))
    assert camera.is_visible(Vector2(0, 0)) is True
    assert camera.is_visible(Vector2(0, 4.9)) is True
    assert camera.is_visible(Vector2(0, 50)) is False
    # margin keeps large near-edge sprites alive
    assert camera.is_visible(Vector2(0, 6), margin=4.0) is True


def test_camera_serialization_round_trip() -> None:
    camera = Camera(orthographic_size=8.0, background_color=Color(10, 20, 30), depth=3)
    data = camera.to_dict()
    assert data["properties"]["background_color"] == [10, 20, 30, 255]

    restored = Camera()
    restored.apply_dict(data)
    assert restored.orthographic_size == 8.0
    assert restored.background_color == Color(10, 20, 30)
    assert restored.depth == 3
