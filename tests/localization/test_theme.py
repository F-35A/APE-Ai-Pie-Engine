import pytest

from editor.editor_settings import EditorSettings
from editor.theme import THEMES, ThemeName, build_stylesheet, get_theme


def test_all_three_themes_exist() -> None:
    assert set(THEMES) == {ThemeName.LIGHT, ThemeName.GRAY, ThemeName.DARK}


def test_unknown_theme_falls_back_to_dark() -> None:
    assert get_theme("nonsense").name is ThemeName.DARK


def test_theme_names_accept_strings() -> None:
    assert get_theme("light").name is ThemeName.LIGHT


def test_stylesheet_contains_palette_colors() -> None:
    for theme in THEMES.values():
        css = build_stylesheet(theme)
        assert theme.window in css
        assert theme.text in css
        assert theme.accent in css


def test_themes_have_distinct_backgrounds() -> None:
    backgrounds = {theme.scene_background.to_tuple() for theme in THEMES.values()}
    assert len(backgrounds) == 3


def test_light_and_dark_have_inverted_contrast() -> None:
    """Text must be dark on light and light on dark, or nothing is readable."""

    def brightness(hex_color: str) -> int:
        value = hex_color.lstrip("#")
        return sum(int(value[i:i + 2], 16) for i in (0, 2, 4)) // 3

    light = THEMES[ThemeName.LIGHT]
    dark = THEMES[ThemeName.DARK]

    assert brightness(light.window) > brightness(light.text)
    assert brightness(dark.window) < brightness(dark.text)


def test_every_theme_has_readable_text() -> None:
    def brightness(hex_color: str) -> int:
        value = hex_color.lstrip("#")
        return sum(int(value[i:i + 2], 16) for i in (0, 2, 4)) // 3

    for theme in THEMES.values():
        contrast = abs(brightness(theme.window) - brightness(theme.text))
        assert contrast > 80, f"{theme.name.value} text is too low-contrast"


def test_console_colors_differ_per_theme() -> None:
    """Console colors are palette-driven so they stay legible everywhere."""
    errors = {theme.console_error for theme in THEMES.values()}
    assert len(errors) == 3


# --- Settings persistence ----------------------------------------------------


def test_settings_round_trip(tmp_path) -> None:
    EditorSettings(theme="light", language="ko-KR").save(tmp_path)
    loaded = EditorSettings.load(tmp_path)

    assert loaded.theme == "light"
    assert loaded.language == "ko-KR"


def test_missing_settings_returns_defaults(tmp_path) -> None:
    assert EditorSettings.load(tmp_path).theme == "dark"


def test_corrupt_settings_do_not_block_startup(tmp_path) -> None:
    path = EditorSettings.path_for(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")

    assert EditorSettings.load(tmp_path).theme == "dark"


def test_settings_live_outside_project_ape(tmp_path) -> None:
    """Theme is a personal preference, not project configuration."""
    EditorSettings(theme="gray").save(tmp_path)

    assert (tmp_path / "settings" / "editor.json").is_file()
    assert not (tmp_path / "project.ape").exists()


def _brightness(hex_color: str) -> int:
    value = hex_color.lstrip("#")
    return sum(int(value[i:i + 2], 16) for i in (0, 2, 4)) // 3


def test_gray_sits_between_light_and_dark() -> None:
    """Gray must read as a mid tone, not as a dimmed dark theme.

    An earlier palette was dark enough that Gray looked like the screen
    brightness had dropped rather than like a distinct theme.
    """
    light = _brightness(THEMES[ThemeName.LIGHT].window)
    gray = _brightness(THEMES[ThemeName.GRAY].window)
    dark = _brightness(THEMES[ThemeName.DARK].window)

    assert dark < gray < light
    assert gray > 180, "Gray is too dark to read as a light-mid theme"


def test_light_themes_layer_from_dim_to_bright() -> None:
    """Panels and inputs must sit brighter than the window behind them."""
    for name in (ThemeName.LIGHT, ThemeName.GRAY):
        theme = THEMES[name]
        assert _brightness(theme.window) <= _brightness(theme.panel) <= _brightness(theme.base)


def test_scene_background_matches_theme_brightness() -> None:
    """The Scene View backdrop must not look out of place in its theme."""
    for name in (ThemeName.LIGHT, ThemeName.GRAY, ThemeName.DARK):
        theme = THEMES[name]
        window = _brightness(theme.window)
        scene = sum(theme.scene_background.to_tuple()[:3]) // 3
        assert abs(window - scene) < 70, f"{name.value} scene backdrop clashes"
