"""Editor themes: Light, Gray, and Dark.

Each theme is a palette plus a generated Qt stylesheet. Colors are defined
once as data and the stylesheet is built from them, so adding a fourth
theme means adding one `Theme` entry rather than writing another wall of
CSS.

Scene View background
---------------------
A theme also carries `scene_background`, applied to the *engine camera*
rather than the Qt widget. Otherwise a light-themed editor would still
show the game against near-black, which looks broken. This only changes
the default clear color: a scene whose Camera has an explicitly chosen
background keeps it, since that is a game design decision, not a UI
preference.

Contrast is deliberate in each palette -- selection and accent colors are
picked to stay legible against that theme's own background, which is the
usual failure of hand-tuned dark modes.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from engine.rendering.color import Color


class ThemeName(str, Enum):
    """Available editor themes."""

    LIGHT = "light"
    GRAY = "gray"
    DARK = "dark"

    @staticmethod
    def from_any(value: "ThemeName | str") -> "ThemeName":
        """Coerce a string or ThemeName, falling back to Dark."""
        if isinstance(value, ThemeName):
            return value
        try:
            return ThemeName(str(value).lower())
        except ValueError:
            return ThemeName.DARK


@dataclass(frozen=True)
class Theme:
    """A complete editor color palette.

    Attributes:
        name: Which theme this is.
        window: Main window and dock background.
        panel: Raised surfaces -- component boxes, list backgrounds.
        base: Input field backgrounds.
        text: Primary text.
        dim_text: Secondary text and disabled objects.
        border: Panel and widget outlines.
        accent: Selection highlight.
        accent_text: Text drawn on top of `accent`.
        hover: Subtle highlight for hovered rows and buttons.
        scene_background: Default Scene View clear color.
        console_error / console_warning / console_ai: Console line colors.
    """

    name: ThemeName
    window: str
    panel: str
    base: str
    text: str
    dim_text: str
    border: str
    accent: str
    accent_text: str
    hover: str
    scene_background: Color
    console_error: str
    console_warning: str
    console_ai: str


THEMES: dict[ThemeName, Theme] = {
    ThemeName.LIGHT: Theme(
        name=ThemeName.LIGHT,
        window="#F2F3F5",
        panel="#FFFFFF",
        base="#FFFFFF",
        text="#1E2126",
        dim_text="#8A9099",
        border="#D3D7DE",
        accent="#2E7DD1",
        accent_text="#FFFFFF",
        hover="#E4E8EF",
        scene_background=Color(226, 229, 235),
        console_error="#C0392B",
        console_warning="#9A6700",
        console_ai="#0B6E99",
    ),
    ThemeName.GRAY: Theme(
        name=ThemeName.GRAY,
        # Kept clearly brighter than the panel surfaces below it. An
        # earlier pass had the window darker than its own panels, which
        # made the whole editor read as "dimmed" rather than "gray".
        window="#C2C4C7",
        panel="#D4D6D9",
        base="#ECEDEF",
        text="#1A1C1F",
        dim_text="#63676C",
        border="#A6A9AD",
        accent="#2F6BAF",
        accent_text="#FFFFFF",
        hover="#CDCFD3",
        scene_background=Color(154, 157, 163),
        console_error="#A32318",
        console_warning="#7A5300",
        console_ai="#0F5A7A",
    ),
    ThemeName.DARK: Theme(
        name=ThemeName.DARK,
        window="#1F2126",
        panel="#2A2D34",
        base="#15171B",
        text="#E4E6EA",
        dim_text="#7A8089",
        border="#3A3E47",
        accent="#3D8BD4",
        accent_text="#FFFFFF",
        hover="#343841",
        scene_background=Color(30, 30, 40),
        console_error="#FF6B5E",
        console_warning="#E0B341",
        console_ai="#5FD0E8",
    ),
}


def get_theme(name: ThemeName | str) -> Theme:
    """Look up a theme, defaulting to Dark for unknown names."""
    return THEMES[ThemeName.from_any(name)]


def build_stylesheet(theme: Theme) -> str:
    """Generate the Qt stylesheet for a theme.

    Written as one f-string over the palette rather than three separate
    hand-maintained sheets: three copies would drift apart the first time
    a widget was restyled.
    """
    return f"""
    QWidget {{
        background-color: {theme.window};
        color: {theme.text};
    }}
    QMainWindow::separator {{
        background-color: {theme.border};
        width: 3px;
        height: 3px;
    }}
    QDockWidget {{
        titlebar-close-icon: none;
        font-weight: bold;
    }}
    QDockWidget::title {{
        background-color: {theme.panel};
        padding: 6px 8px;
        border-bottom: 1px solid {theme.border};
    }}
    QMenuBar {{
        background-color: {theme.panel};
        border-bottom: 1px solid {theme.border};
    }}
    QMenuBar::item:selected, QMenu::item:selected {{
        background-color: {theme.accent};
        color: {theme.accent_text};
    }}
    QMenu {{
        background-color: {theme.panel};
        border: 1px solid {theme.border};
    }}
    QMenu::item {{
        padding: 5px 24px 5px 20px;
    }}
    QTreeWidget, QListWidget {{
        background-color: {theme.base};
        border: 1px solid {theme.border};
        alternate-background-color: {theme.panel};
        outline: none;
    }}
    QTreeWidget::item, QListWidget::item {{
        padding: 3px;
    }}
    QTreeWidget::item:hover, QListWidget::item:hover {{
        background-color: {theme.hover};
    }}
    QTreeWidget::item:selected, QListWidget::item:selected {{
        background-color: {theme.accent};
        color: {theme.accent_text};
    }}
    QHeaderView::section {{
        background-color: {theme.panel};
        border: none;
        border-bottom: 1px solid {theme.border};
        padding: 4px;
        font-weight: bold;
    }}
    QFrame {{
        background-color: {theme.panel};
        border: 1px solid {theme.border};
        border-radius: 4px;
    }}
    QLabel {{
        background: transparent;
        border: none;
    }}
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background-color: {theme.base};
        border: 1px solid {theme.border};
        border-radius: 3px;
        padding: 3px 5px;
        selection-background-color: {theme.accent};
        selection-color: {theme.accent_text};
    }}
    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
        border: 1px solid {theme.accent};
    }}
    QComboBox QAbstractItemView {{
        background-color: {theme.panel};
        border: 1px solid {theme.border};
        selection-background-color: {theme.accent};
        selection-color: {theme.accent_text};
    }}
    QPushButton {{
        background-color: {theme.panel};
        border: 1px solid {theme.border};
        border-radius: 3px;
        padding: 5px 14px;
    }}
    QPushButton:hover {{
        background-color: {theme.hover};
    }}
    QPushButton:pressed, QPushButton:checked {{
        background-color: {theme.accent};
        color: {theme.accent_text};
        border: 1px solid {theme.accent};
    }}
    QCheckBox {{
        background: transparent;
        border: none;
        spacing: 6px;
    }}
    QScrollArea {{
        background-color: {theme.window};
        border: none;
    }}
    QScrollBar:vertical, QScrollBar:horizontal {{
        background-color: {theme.window};
        border: none;
    }}
    QScrollBar:vertical {{ width: 11px; }}
    QScrollBar:horizontal {{ height: 11px; }}
    QScrollBar::handle {{
        background-color: {theme.border};
        border-radius: 5px;
        min-height: 24px;
        min-width: 24px;
    }}
    QScrollBar::handle:hover {{
        background-color: {theme.dim_text};
    }}
    QScrollBar::add-line, QScrollBar::sub-line {{
        height: 0px;
        width: 0px;
    }}
    QToolTip {{
        background-color: {theme.panel};
        color: {theme.text};
        border: 1px solid {theme.border};
    }}
    """
