"""Tests for UISystem hover/press/click dispatch."""

import pytest

from engine.components.button import Button
from engine.components.canvas import Canvas
from engine.components.component import Component
from engine.components.rect_transform import ANCHOR_TOP_LEFT, RectTransform
from engine.input.input_manager import InputManager
from engine.input.keys import MouseButton
from engine.math.vector2 import Vector2
from engine.scene.scene import Scene
from engine.ui.ui_system import UISystem

VIEWPORT = (800, 600)


class ClickRecorder(Component):
    def __init__(self) -> None:
        super().__init__()
        self.clicks = 0

    def on_click(self) -> None:
        self.clicks += 1


def make_button(scene: Scene, canvas_obj, x, y, w, h, name="Btn"):
    obj = scene.create_object(name, parent=canvas_obj)
    obj.add_component(RectTransform(*ANCHOR_TOP_LEFT, anchored_position=Vector2(x + w / 2, y + h / 2), size=Vector2(w, h)))
    obj.add_component(Button())
    return obj


@pytest.fixture
def scene_with_canvas():
    scene = Scene("T")
    canvas_obj = scene.create_object("Canvas")
    canvas_obj.add_component(Canvas())
    return scene, canvas_obj


def click_at(system, scene, input_manager, position):
    input_manager.begin_frame()
    input_manager.set_mouse_position(position)
    input_manager.press_mouse_button(MouseButton.LEFT)
    system.update(scene, input_manager, VIEWPORT)
    input_manager.begin_frame()
    input_manager.release_mouse_button(MouseButton.LEFT)
    system.update(scene, input_manager, VIEWPORT)


def test_hover_tracks_mouse_over_button(scene_with_canvas) -> None:
    scene, canvas_obj = scene_with_canvas
    obj = make_button(scene, canvas_obj, 100, 100, 100, 40)
    button = obj.get_component(Button)

    system = UISystem()
    inputs = InputManager()
    inputs.begin_frame()
    inputs.set_mouse_position(Vector2(150, 120))
    system.update(scene, inputs, VIEWPORT)

    assert button.hovered is True


def test_no_hover_when_mouse_elsewhere(scene_with_canvas) -> None:
    scene, canvas_obj = scene_with_canvas
    obj = make_button(scene, canvas_obj, 100, 100, 100, 40)
    button = obj.get_component(Button)

    system = UISystem()
    inputs = InputManager()
    inputs.begin_frame()
    inputs.set_mouse_position(Vector2(5, 5))
    system.update(scene, inputs, VIEWPORT)

    assert button.hovered is False


def test_click_fires_on_click(scene_with_canvas) -> None:
    scene, canvas_obj = scene_with_canvas
    obj = make_button(scene, canvas_obj, 100, 100, 100, 40)
    recorder = ClickRecorder()
    obj.add_component(recorder)

    system = UISystem()
    inputs = InputManager()
    click_at(system, scene, inputs, Vector2(150, 120))

    assert recorder.clicks == 1


def test_press_drag_off_release_does_not_click(scene_with_canvas) -> None:
    """Standard button semantics: press and release must land on the same button."""
    scene, canvas_obj = scene_with_canvas
    obj = make_button(scene, canvas_obj, 100, 100, 100, 40)
    recorder = ClickRecorder()
    obj.add_component(recorder)

    system = UISystem()
    inputs = InputManager()

    inputs.begin_frame()
    inputs.set_mouse_position(Vector2(150, 120))
    inputs.press_mouse_button(MouseButton.LEFT)
    system.update(scene, inputs, VIEWPORT)

    inputs.begin_frame()
    inputs.set_mouse_position(Vector2(5, 5))
    inputs.release_mouse_button(MouseButton.LEFT)
    system.update(scene, inputs, VIEWPORT)

    assert recorder.clicks == 0


def test_disabled_button_ignores_clicks(scene_with_canvas) -> None:
    scene, canvas_obj = scene_with_canvas
    obj = make_button(scene, canvas_obj, 100, 100, 100, 40)
    obj.get_component(Button).interactable = False
    recorder = ClickRecorder()
    obj.add_component(recorder)

    system = UISystem()
    inputs = InputManager()
    click_at(system, scene, inputs, Vector2(150, 120))

    assert recorder.clicks == 0
    assert obj.get_component(Button).hovered is False


def test_topmost_button_wins_when_overlapping(scene_with_canvas) -> None:
    """A modal's Close button must not also click whatever is behind it."""
    scene, canvas_obj = scene_with_canvas
    back = make_button(scene, canvas_obj, 100, 100, 200, 200, name="Back")
    front = make_button(scene, canvas_obj, 150, 150, 50, 50, name="Front")

    back_clicks = ClickRecorder()
    front_clicks = ClickRecorder()
    back.add_component(back_clicks)
    front.add_component(front_clicks)

    system = UISystem()
    inputs = InputManager()
    click_at(system, scene, inputs, Vector2(175, 175))  # inside both rects

    assert front_clicks.clicks == 1
    assert back_clicks.clicks == 0


def test_broken_click_handler_does_not_crash(scene_with_canvas) -> None:
    class Exploding(Component):
        def on_click(self) -> None:
            raise RuntimeError("boom")

    scene, canvas_obj = scene_with_canvas
    obj = make_button(scene, canvas_obj, 100, 100, 100, 40)
    obj.add_component(Exploding())

    system = UISystem()
    inputs = InputManager()
    click_at(system, scene, inputs, Vector2(150, 120))  # must not raise


def test_inactive_canvas_is_ignored() -> None:
    scene = Scene("T")
    canvas_obj = scene.create_object("Canvas")
    canvas_obj.add_component(Canvas())
    obj = make_button(scene, canvas_obj, 100, 100, 100, 40)
    canvas_obj.active = False

    system = UISystem()
    inputs = InputManager()
    inputs.begin_frame()
    inputs.set_mouse_position(Vector2(150, 120))
    system.update(scene, inputs, VIEWPORT)

    assert obj.get_component(Button).hovered is False


def test_disabled_system_does_nothing(scene_with_canvas) -> None:
    scene, canvas_obj = scene_with_canvas
    obj = make_button(scene, canvas_obj, 100, 100, 100, 40)
    recorder = ClickRecorder()
    obj.add_component(recorder)

    system = UISystem()
    system.enabled = False
    inputs = InputManager()
    click_at(system, scene, inputs, Vector2(150, 120))

    assert recorder.clicks == 0


def test_no_scene_is_safe() -> None:
    system = UISystem()
    system.update(None, InputManager(), VIEWPORT)  # must not raise
