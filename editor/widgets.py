"""Scroll-safe input widgets.

Plain `QSpinBox`/`QDoubleSpinBox`/`QComboBox` capture the mouse wheel the
moment the cursor passes over them, whether or not they're focused. The
Inspector lives inside a `QScrollArea`, so scrolling down the panel with
the cursor happening to cross a "mass" or "position X" field silently
changes that value instead of scrolling past it -- a genuinely nasty
beginner trap, since the value change looks like nothing happened until
Play mode behaves strangely.

These subclasses restore the behavior people actually expect: the wheel
only adjusts the value once the field has been clicked into first, and
otherwise the event is left alone so it bubbles up to whatever should
really be scrolling.

`Qt.StrongFocus` (click or Tab, but not wheel) replaces the Qt default of
`Qt.WheelFocus` on these widgets -- without that change, the first
scroll-past would still steal keyboard focus even though this class's
`wheelEvent` override stops it from also changing the value, which is a
confusing halfway state (focus moved, but nothing visibly happened).
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QSpinBox


class _NoScrollMixin:
    """Ignores wheel events unless this widget already has keyboard focus."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class SafeSpinBox(_NoScrollMixin, QSpinBox):
    """A QSpinBox that only responds to the wheel when focused."""


class SafeDoubleSpinBox(_NoScrollMixin, QDoubleSpinBox):
    """A QDoubleSpinBox that only responds to the wheel when focused."""


class SafeComboBox(_NoScrollMixin, QComboBox):
    """A QComboBox that only responds to the wheel when focused."""
