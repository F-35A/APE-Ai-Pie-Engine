"""Tests for scroll-safe input widgets.

Regression coverage for a real Inspector bug: scrolling the panel with
the cursor passing over a numeric field silently changed that field's
value instead of scrolling past it.
"""

from unittest.mock import patch

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QComboBox

from editor.widgets import SafeComboBox, SafeDoubleSpinBox, SafeSpinBox


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def make_wheel_event(delta: int = 120) -> QWheelEvent:
    return QWheelEvent(
        QPointF(0, 0), QPointF(0, 0), QPoint(0, delta), QPoint(0, delta),
        Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False,
    )


def test_double_spin_box_ignores_wheel_when_unfocused(qapp) -> None:
    spin = SafeDoubleSpinBox()
    spin.setRange(-100, 100)
    spin.setValue(5.0)

    spin.wheelEvent(make_wheel_event())

    assert spin.value() == 5.0


def test_double_spin_box_responds_to_wheel_when_focused(qapp) -> None:
    spin = SafeDoubleSpinBox()
    spin.setRange(-100, 100)
    spin.setValue(5.0)

    with patch.object(SafeDoubleSpinBox, "hasFocus", return_value=True):
        spin.wheelEvent(make_wheel_event())

    assert spin.value() != 5.0


def test_int_spin_box_ignores_wheel_when_unfocused(qapp) -> None:
    spin = SafeSpinBox()
    spin.setRange(-100, 100)
    spin.setValue(3)

    spin.wheelEvent(make_wheel_event())

    assert spin.value() == 3


def test_combo_box_ignores_wheel_when_unfocused(qapp) -> None:
    combo = SafeComboBox()
    combo.addItems(["A", "B", "C"])
    combo.setCurrentIndex(0)

    combo.wheelEvent(make_wheel_event())

    assert combo.currentIndex() == 0


def test_combo_box_accepts_wheel_when_focused(qapp) -> None:
    """Verifies SafeComboBox's actual contract: pass the event through when
    focused, rather than Qt's own popup-scroll-to-change-index behavior --
    which, confirmed separately, doesn't reproduce for a stock QComboBox
    either under the offscreen platform this test suite runs on. What this
    class is responsible for is whether the event reaches the base class
    at all; QComboBox's own handling of it from there is Qt's concern, not
    this subclass's.
    """
    combo = SafeComboBox()
    combo.addItems(["A", "B", "C"])
    event = make_wheel_event()

    with patch.object(SafeComboBox, "hasFocus", return_value=True), \
         patch.object(QComboBox, "wheelEvent") as base_wheel_event:
        combo.wheelEvent(event)

    base_wheel_event.assert_called_once()


def test_focus_policy_excludes_wheel(qapp) -> None:
    """Scrolling past the field must not even steal keyboard focus."""
    spin = SafeDoubleSpinBox()
    assert spin.focusPolicy() == Qt.StrongFocus


def test_inspector_uses_only_safe_widgets(qapp) -> None:
    """End-to-end: every numeric/dropdown field in a real Inspector is safe."""
    import engine.components
    from editor.panels.inspector_panel import InspectorPanel
    from engine.ai_integration.command_executor import SceneCommandExecutor
    from engine.scene.scene import Scene
    from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QSpinBox

    executor = SceneCommandExecutor(Scene("T"))
    executor.create_object("Player")
    executor.add_component("Player", "Rigidbody2D")
    executor.add_component("Player", "SpriteRenderer")

    panel = InspectorPanel(executor)
    panel.show_object(executor.find_object("Player").object_id)

    assert len(panel.findChildren(SafeDoubleSpinBox)) > 0
    assert len(panel.findChildren(SafeSpinBox)) > 0
    assert len(panel.findChildren(SafeComboBox)) > 0

    # No *plain* Qt versions should have slipped in anywhere.
    plain_spins = [w for w in panel.findChildren(QDoubleSpinBox) if not isinstance(w, SafeDoubleSpinBox)]
    plain_ints = [w for w in panel.findChildren(QSpinBox) if not isinstance(w, SafeSpinBox)]
    plain_combos = [w for w in panel.findChildren(QComboBox) if not isinstance(w, SafeComboBox)]
    assert plain_spins == []
    assert plain_ints == []
    assert plain_combos == []
