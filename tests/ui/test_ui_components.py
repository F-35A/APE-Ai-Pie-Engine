from engine.components.button import Button
from engine.components.ui_image import UIImage
from engine.components.ui_text import UIText, TextAlign
from engine.rendering.color import Color


def test_canvas_defaults() -> None:
    from engine.components.canvas import Canvas

    canvas = Canvas()
    assert canvas.sorting_order == 0


def test_ui_image_defaults() -> None:
    image = UIImage()
    assert image.color == Color.white()
    assert image.texture is None


def test_ui_image_needs_reload_tracks_path() -> None:
    image = UIImage(sprite_path="a.png")
    assert image.needs_reload() is True
    image.mark_loaded(None)
    assert image.needs_reload() is False
    image.sprite_path = "b.png"
    assert image.needs_reload() is True


def test_ui_image_serialization() -> None:
    image = UIImage(sprite_path="assets/icon.png", color=Color(1, 2, 3, 4))
    data = image.to_dict()
    restored = UIImage()
    restored.apply_dict(data)
    assert restored.sprite_path == "assets/icon.png"
    assert restored.color == Color(1, 2, 3, 4)


def test_ui_text_defaults() -> None:
    text = UIText()
    assert text.text == "Text"
    assert text.alignment == TextAlign.LEFT


def test_ui_text_needs_reload_on_any_visual_change() -> None:
    text = UIText(text="Hi", font_size=20, color=Color.white())
    text.mark_loaded(None)
    assert text.needs_reload() is False

    text.text = "Bye"
    assert text.needs_reload() is True
    text.mark_loaded(None)

    text.font_size = 30
    assert text.needs_reload() is True
    text.mark_loaded(None)

    text.color = Color.red()
    assert text.needs_reload() is True


def test_ui_text_alignment_from_string() -> None:
    text = UIText()
    text.set_property("alignment", "center")
    assert text.alignment == TextAlign.CENTER


def test_ui_text_serialization() -> None:
    text = UIText(text="Score: 0", font_size=18, alignment=TextAlign.RIGHT)
    data = text.to_dict()
    restored = UIText()
    restored.apply_dict(data)
    assert restored.text == "Score: 0"
    assert restored.font_size == 18
    assert restored.alignment == TextAlign.RIGHT


def test_button_defaults() -> None:
    button = Button()
    assert button.interactable is True
    assert button.hovered is False
    assert button.pressed is False
