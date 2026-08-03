import pygame
import pytest

from engine.input import input as input_facade
from engine.input.input import Input
from engine.input.input_manager import InputManager
from engine.input.keys import Key, MouseButton
from engine.input.pygame_backend import PygameInputBackend
from engine.math.vector2 import Vector2


@pytest.fixture
def bound_manager():
    manager = InputManager()
    input_facade.bind(manager)
    yield manager
    input_facade.bind(None)


# --- Facade ------------------------------------------------------------------


def test_facade_is_safe_when_nothing_is_bound() -> None:
    input_facade.bind(None)
    assert Input.get_key(Key.SPACE) is False
    assert Input.get_axis("Horizontal") == 0.0
    assert Input.mouse_position() == Vector2.zero()
    assert Input.get_movement_vector() == Vector2.zero()
    assert Input.scroll_delta() == 0.0


def test_facade_forwards_to_bound_manager(bound_manager) -> None:
    bound_manager.begin_frame()
    bound_manager.press_key(Key.SPACE)

    assert Input.get_key_down(Key.SPACE) is True
    assert Input.get_key(Key.SPACE) is True


def test_facade_mouse_forwarding(bound_manager) -> None:
    bound_manager.begin_frame()
    bound_manager.set_mouse_position(Vector2(42, 24))
    bound_manager.press_mouse_button(MouseButton.RIGHT)

    assert Input.mouse_position() == Vector2(42, 24)
    assert Input.get_mouse_button_down(MouseButton.RIGHT) is True
    assert Input.get_mouse_button_down() is False  # defaults to LEFT


def test_facade_axis_forwarding(bound_manager) -> None:
    bound_manager.begin_frame()
    bound_manager.press_key(Key.D)
    bound_manager.update(1.0)

    assert Input.get_axis_raw("Horizontal") == 1.0


def test_bind_and_current() -> None:
    manager = InputManager()
    input_facade.bind(manager)
    assert input_facade.current() is manager
    input_facade.bind(None)
    assert input_facade.current() is None


# --- pygame backend ----------------------------------------------------------


@pytest.fixture
def backend():
    manager = InputManager()
    return PygameInputBackend(manager), manager


def make_event(event_type: int, **kwargs) -> pygame.event.Event:
    return pygame.event.Event(event_type, **kwargs)


def test_keydown_maps_to_engine_key(backend) -> None:
    adapter, manager = backend
    manager.begin_frame()
    adapter.process_events([make_event(pygame.KEYDOWN, key=pygame.K_SPACE)])

    assert manager.get_key_down(Key.SPACE) is True


def test_letter_and_digit_mapping(backend) -> None:
    adapter, manager = backend
    manager.begin_frame()
    adapter.process_events([
        make_event(pygame.KEYDOWN, key=pygame.K_w),
        make_event(pygame.KEYDOWN, key=pygame.K_5),
    ])

    assert manager.get_key(Key.W) is True
    assert manager.get_key(Key.NUM_5) is True


def test_left_and_right_modifiers_collapse(backend) -> None:
    """Both shift keys must read as Key.SHIFT."""
    adapter, manager = backend

    manager.begin_frame()
    adapter.process_events([make_event(pygame.KEYDOWN, key=pygame.K_LSHIFT)])
    assert manager.get_key(Key.SHIFT) is True

    manager.reset()
    manager.begin_frame()
    adapter.process_events([make_event(pygame.KEYDOWN, key=pygame.K_RSHIFT)])
    assert manager.get_key(Key.SHIFT) is True


def test_keyup_releases(backend) -> None:
    adapter, manager = backend
    manager.begin_frame()
    adapter.process_events([make_event(pygame.KEYDOWN, key=pygame.K_a)])
    manager.begin_frame()
    adapter.process_events([make_event(pygame.KEYUP, key=pygame.K_a)])

    assert manager.get_key(Key.A) is False
    assert manager.get_key_up(Key.A) is True


def test_unmapped_key_is_ignored(backend) -> None:
    adapter, manager = backend
    manager.begin_frame()
    # Should not raise on a key the engine has no enum for.
    adapter.process_events([make_event(pygame.KEYDOWN, key=pygame.K_CAPSLOCK)])
    assert manager.any_key_down() is False


def test_mouse_events(backend) -> None:
    adapter, manager = backend
    manager.begin_frame()
    adapter.process_events([
        make_event(pygame.MOUSEBUTTONDOWN, button=1),
        make_event(pygame.MOUSEMOTION, pos=(200, 150)),
        make_event(pygame.MOUSEWHEEL, y=2),
    ])

    assert manager.get_mouse_button_down(MouseButton.LEFT) is True
    assert manager.mouse_position == Vector2(200, 150)
    assert manager.scroll_delta == 2.0


def test_quit_event_stops_the_loop(backend) -> None:
    adapter, manager = backend
    assert adapter.process_events([make_event(pygame.QUIT)]) is False
    assert adapter.process_events([]) is True


def test_focus_loss_clears_held_keys(backend) -> None:
    adapter, manager = backend
    manager.begin_frame()
    adapter.process_events([make_event(pygame.KEYDOWN, key=pygame.K_d)])
    assert manager.get_key(Key.D) is True

    adapter.process_events([make_event(pygame.WINDOWFOCUSLOST)])
    assert manager.get_key(Key.D) is False
