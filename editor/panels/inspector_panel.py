"""Inspector panel: view and edit the selected object's components.

Right side of the editor.

Property widgets are **generated from `serialized_fields`**, not hand-written
per component. This is the payoff of putting property reflection on the
`Component` base class back in Phase 2: a component a user writes today
gets a working Inspector with no editor code at all, and the same
reflection drives scene serialization and the AI layer's SetProperty.
Hand-written editors would mean user scripts could never be inspected.

Every edit goes through `SceneCommandExecutor`, so Inspector changes are
undoable and identical in effect to an AI tool call.
"""

from __future__ import annotations

from typing import Any, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from editor.widgets import SafeComboBox, SafeDoubleSpinBox, SafeSpinBox

from engine.ai_integration.command_executor import SceneCommandExecutor
from engine.components.component import Component
from engine.localization import tr
from engine.math.vector2 import Vector2
from engine.rendering.color import Color

#: Spin box range. Wide enough for any sane world coordinate, finite so the
#: widget cannot be driven to infinity by a stray keypress.
NUMBER_RANGE = 1_000_000.0


class InspectorPanel(QWidget):
    """Shows the components of the selected GameObject."""

    def __init__(self, executor: SceneCommandExecutor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.executor = executor
        self.object_id: str = ""
        self._updating = False

        self._content = QWidget()
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setAlignment(Qt.AlignTop)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._content)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)

    # --- Population -----------------------------------------------------------

    def show_object(self, object_id: str) -> None:
        """Display the given GameObject, or clear if the id is empty."""
        self.object_id = object_id
        self.refresh()

    def refresh(self) -> None:
        """Rebuild the property widgets from the current object."""
        self._clear()

        obj = self.executor.find_object(self.object_id) if self.object_id else None
        if obj is None:
            self._content_layout.addWidget(QLabel(tr("inspector.no_selection")))
            return

        self._updating = True
        self._content_layout.addWidget(self._build_header(obj))
        for component in obj.components:
            self._content_layout.addWidget(self._build_component_box(component))
        self._content_layout.addWidget(self._build_add_component_row())
        self._updating = False

    def _clear(self) -> None:
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _build_header(self, obj) -> QWidget:
        box = QFrame()
        box.setFrameShape(QFrame.StyledPanel)
        layout = QHBoxLayout(box)

        active = QCheckBox()
        active.setChecked(obj.active)
        active.toggled.connect(
            lambda checked: self.executor.set_active(self.object_id, checked)
        )

        name = QLineEdit(obj.name)
        name.editingFinished.connect(
            lambda: self.executor.rename_object(self.object_id, name.text())
        )

        layout.addWidget(active)
        layout.addWidget(name)
        return box

    def _build_component_box(self, component: Component) -> QWidget:
        type_name = type(component).__name__
        box = QFrame()
        box.setFrameShape(QFrame.StyledPanel)
        outer = QVBoxLayout(box)

        header = QHBoxLayout()
        enabled = QCheckBox()
        enabled.setChecked(component.enabled)
        enabled.toggled.connect(lambda checked: self._set_enabled(component, checked))
        header.addWidget(enabled)
        header.addWidget(QLabel(f"<b>{type_name}</b>"))
        header.addStretch()

        if type_name != "Transform":
            remove = QPushButton(tr("inspector.remove"))
            remove.clicked.connect(
                lambda: self.executor.remove_component(self.object_id, type_name)
            )
            header.addWidget(remove)
        outer.addLayout(header)

        form = QFormLayout()
        for field_name in component.serialized_fields:
            widget = self._build_field(component, type_name, field_name)
            if widget is not None:
                form.addRow(field_name, widget)
        outer.addLayout(form)
        return box

    def _set_enabled(self, component: Component, enabled: bool) -> None:
        if not self._updating:
            component.enabled = enabled

    # --- Property widgets ------------------------------------------------------

    def _build_field(
        self, component: Component, type_name: str, field_name: str
    ) -> Optional[QWidget]:
        """Pick a widget based on the property's current value type.

        Type is inferred from the live value rather than declared
        separately, so user components need no extra metadata to get a
        sensible editor.
        """
        value = component.get_property(field_name)

        if isinstance(value, bool):
            widget = QCheckBox()
            widget.setChecked(value)
            widget.toggled.connect(
                lambda checked: self._commit(type_name, field_name, checked)
            )
            return widget

        if isinstance(value, Vector2):
            return self._build_vector_field(type_name, field_name, value)

        if isinstance(value, Color):
            widget = QLineEdit(f"#{value.r:02X}{value.g:02X}{value.b:02X}")
            widget.editingFinished.connect(
                lambda: self._commit(type_name, field_name, widget.text())
            )
            return widget

        if isinstance(value, int):
            widget = SafeSpinBox()
            widget.setRange(int(-NUMBER_RANGE), int(NUMBER_RANGE))
            widget.setValue(value)
            widget.valueChanged.connect(
                lambda number: self._commit(type_name, field_name, number)
            )
            return widget

        if isinstance(value, float):
            widget = SafeDoubleSpinBox()
            widget.setRange(-NUMBER_RANGE, NUMBER_RANGE)
            widget.setDecimals(3)
            widget.setValue(value)
            widget.valueChanged.connect(
                lambda number: self._commit(type_name, field_name, number)
            )
            return widget

        # Enums (BodyType) and anything else fall back to text.
        widget = QLineEdit(str(getattr(value, "value", value)))
        widget.editingFinished.connect(
            lambda: self._commit(type_name, field_name, widget.text())
        )
        return widget

    def _build_vector_field(
        self, type_name: str, field_name: str, value: Vector2
    ) -> QWidget:
        box = QWidget()
        layout = QHBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)

        spins = []
        for axis_value in (value.x, value.y):
            spin = SafeDoubleSpinBox()
            spin.setRange(-NUMBER_RANGE, NUMBER_RANGE)
            spin.setDecimals(3)
            spin.setValue(axis_value)
            spins.append(spin)

        def commit() -> None:
            self._commit(type_name, field_name, [spins[0].value(), spins[1].value()])

        for label, spin in zip("XY", spins):
            layout.addWidget(QLabel(label))
            layout.addWidget(spin)
            spin.valueChanged.connect(lambda _: commit())

        return box

    def _commit(self, component_type: str, field_name: str, value: Any) -> None:
        """Apply an edit through the executor, unless we are repopulating.

        The guard matters: setting a widget's value programmatically during
        refresh fires its changed signal, which would otherwise write the
        value straight back and flood the undo stack with no-op entries.
        """
        if self._updating or not self.object_id:
            return
        self.executor.set_property(self.object_id, component_type, field_name, value)

    def _build_add_component_row(self) -> QWidget:
        box = QWidget()
        layout = QHBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)

        chooser = SafeComboBox()
        chooser.addItem(tr("inspector.add_component"))
        for name in self.executor.registry.all_names():
            if name != "Transform":
                chooser.addItem(name)

        def on_choice(index: int) -> None:
            if index <= 0 or self._updating:
                return
            self.executor.add_component(self.object_id, chooser.itemText(index))
            chooser.setCurrentIndex(0)

        chooser.currentIndexChanged.connect(on_choice)
        layout.addWidget(chooser)
        return box
