import pytest

from engine.input.input_manager import InputManager
from engine.input.keys import Key, MouseButton
from engine.math.vector2 import Vector2


@pytest.fixture
def manager() -> InputManager:
    return InputManager()


def frame(manager: InputManager, delta_time: float = 1.0) -> None:
    """Advance to the next frame with no new events."""
    manager.begin_frame()
    manager.update(delta_time)


# --- Keys --------------------------------------------------------------------


def test_key_down_is_true_only_on_press_frame(manager) -> None:
    manager.begin_frame()
    manager.press_key(Key.SPACE)

    assert manager.get_key_down(Key.SPACE) is True
    assert manager.get_key(Key.SPACE) is True

    frame(manager)
    # Still held, but no longer "down this frame" -- press vs. hold.
    assert manager.get_key_down(Key.SPACE) is False
    assert manager.get_key(Key.SPACE) is True


def test_key_up_is_true_only_on_release_frame(manager) -> None:
    manager.begin_frame()
    manager.press_key(Key.SPACE)
    frame(manager)

    manager.begin_frame()
    manager.release_key(Key.SPACE)

    assert manager.get_key_up(Key.SPACE) is True
    assert manager.get_key(Key.SPACE) is False

    frame(manager)
    assert manager.get_key_up(Key.SPACE) is False


def test_repeated_press_without_release_does_not_retrigger(manager) -> None:
    """OS key-repeat must not look like a fresh press."""
    manager.begin_frame()
    manager.press_key(Key.A)
    frame(manager)

    manager.begin_frame()
    manager.press_key(Key.A)  # key-repeat event
    assert manager.get_key_down(Key.A) is False


def test_keys_accept_plain_strings(manager) -> None:
    manager.begin_frame()
    manager.press_key("space")
    assert manager.get_key(Key.SPACE) is True
    assert manager.get_key("space") is True


def test_unknown_key_raises(manager) -> None:
    with pytest.raises(ValueError):
        manager.press_key("banana")


def test_any_key_down(manager) -> None:
    manager.begin_frame()
    assert manager.any_key_down() is False
    manager.press_key(Key.Q)
    assert manager.any_key_down() is True


def test_held_keys_snapshot(manager) -> None:
    manager.begin_frame()
    manager.press_key(Key.W)
    manager.press_key(Key.D)
    assert manager.held_keys == frozenset({Key.W, Key.D})


def test_reset_clears_stuck_keys(manager) -> None:
    """Focus loss must not leave a key held forever."""
    manager.begin_frame()
    manager.press_key(Key.SHIFT)
    manager.reset()
    assert manager.get_key(Key.SHIFT) is False


# --- Mouse -------------------------------------------------------------------


def test_mouse_button_edges(manager) -> None:
    manager.begin_frame()
    manager.press_mouse_button(MouseButton.LEFT)
    assert manager.get_mouse_button_down(MouseButton.LEFT) is True
    assert manager.get_mouse_button(MouseButton.LEFT) is True

    frame(manager)
    assert manager.get_mouse_button_down(MouseButton.LEFT) is False
    assert manager.get_mouse_button(MouseButton.LEFT) is True

    manager.begin_frame()
    manager.release_mouse_button(MouseButton.LEFT)
    assert manager.get_mouse_button_up(MouseButton.LEFT) is True
    assert manager.get_mouse_button(MouseButton.LEFT) is False


def test_mouse_position_and_delta(manager) -> None:
    manager.begin_frame()
    manager.set_mouse_position(Vector2(100, 50))
    manager.update(1.0)

    manager.begin_frame()
    manager.set_mouse_position(Vector2(110, 70))

    assert manager.mouse_position == Vector2(110, 70)
    assert manager.mouse_delta == Vector2(10, 20)


def test_scroll_accumulates_within_frame_then_clears(manager) -> None:
    manager.begin_frame()
    manager.add_scroll(1.0)
    manager.add_scroll(2.0)
    assert manager.scroll_delta == 3.0

    frame(manager)
    assert manager.scroll_delta == 0.0


# --- Axes --------------------------------------------------------------------


def test_default_axes_exist(manager) -> None:
    assert manager.has_axis("Horizontal") is True
    assert manager.has_axis("Vertical") is True


def test_raw_axis_is_instant(manager) -> None:
    manager.begin_frame()
    manager.press_key(Key.D)
    manager.update(0.016)
    assert manager.get_axis_raw("Horizontal") == 1.0


def test_arrow_keys_and_wasd_both_drive_axes(manager) -> None:
    manager.begin_frame()
    manager.press_key(Key.LEFT)
    manager.update(0.016)
    assert manager.get_axis_raw("Horizontal") == -1.0

    manager.reset()
    manager.begin_frame()
    manager.press_key(Key.A)
    manager.update(0.016)
    assert manager.get_axis_raw("Horizontal") == -1.0


def test_opposing_keys_cancel(manager) -> None:
    manager.begin_frame()
    manager.press_key(Key.A)
    manager.press_key(Key.D)
    manager.update(0.016)
    assert manager.get_axis_raw("Horizontal") == 0.0


def test_smoothed_axis_ramps_up_over_time(manager) -> None:
    manager.begin_frame()
    manager.press_key(Key.D)

    manager.update(0.016)
    partial = manager.get_axis("Horizontal")
    assert 0.0 < partial < 1.0  # ramping, not instant

    for _ in range(60):
        manager.update(0.016)
    assert manager.get_axis("Horizontal") == 1.0  # reaches full


def test_smoothed_axis_returns_to_zero_after_release(manager) -> None:
    manager.begin_frame()
    manager.press_key(Key.D)
    for _ in range(60):
        manager.update(0.016)

    manager.begin_frame()
    manager.release_key(Key.D)
    for _ in range(60):
        manager.update(0.016)

    assert manager.get_axis("Horizontal") == 0.0


def test_zero_smoothing_is_instant(manager) -> None:
    manager.add_axis("Instant", [Key.J], [Key.L], smoothing=0.0)
    manager.begin_frame()
    manager.press_key(Key.L)
    manager.update(0.016)
    assert manager.get_axis("Instant") == 1.0


def test_undefined_axis_returns_zero(manager) -> None:
    assert manager.get_axis("Nonexistent") == 0.0
    assert manager.get_axis_raw("Nonexistent") == 0.0


def test_custom_axis(manager) -> None:
    manager.add_axis("Zoom", [Key.Q], [Key.E])
    manager.begin_frame()
    manager.press_key(Key.E)
    manager.update(0.016)
    assert manager.get_axis_raw("Zoom") == 1.0


def test_diagonal_movement_is_not_faster(manager) -> None:
    """Classic beginner bug: diagonal moving ~1.41x speed. Must be clamped."""
    manager.begin_frame()
    manager.press_key(Key.D)
    manager.press_key(Key.W)
    manager.update(1.0)

    movement = manager.get_movement_vector(raw=True)
    assert movement.magnitude == pytest.approx(1.0)


def test_movement_vector_axis_directions(manager) -> None:
    manager.begin_frame()
    manager.press_key(Key.W)
    manager.update(1.0)
    # W is up, and world space is Y-up, so this must be positive Y.
    assert manager.get_movement_vector(raw=True).approximately(Vector2(0, 1))


def test_movement_vector_is_zero_when_idle(manager) -> None:
    manager.update(1.0)
    assert manager.get_movement_vector() == Vector2.zero()
