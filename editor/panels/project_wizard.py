"""Project Wizard: the "New Project" dialog.

Matches the design brief's PROJECT CREATION spec: a template gallery
(Empty2D, Platformer, TopDown, TopDownAngled, VisualNovel, Custom) plus an
Advanced section (physics / tilemap / UI / audio / pixel-perfect /
resolution) that "default users should not need" -- so it starts
collapsed, pre-filled with that template's recommended defaults, and only
needs opening by someone who wants to override something.

Choosing a template immediately re-fills the Advanced fields with that
template's defaults (but only fields the user hasn't already touched by
hand -- picking Platformer then manually unchecking Tilemap and *then*
glancing at Empty2D must not silently re-check it).
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from editor.widgets import SafeSpinBox

from engine.localization import tr
from engine.project.project_config import ProjectConfig, ProjectSettings, ProjectSystems
from engine.project.templates import TEMPLATES, ProjectTemplate, get_template


class ProjectWizard(QDialog):
    """Dialog for creating a new project.

    On accept, `self.result_project_root` holds the created project's
    path; the caller opens it in a new `EditorWindow`.
    """

    def __init__(self, default_location: Path | str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("wizard.title"))
        self.resize(640, 520)

        self.default_location = Path(default_location)
        self.result_project_root: Optional[Path] = None
        #: Advanced fields the user has changed by hand, so switching
        #: templates afterwards does not clobber a deliberate override.
        self._touched_fields: set[str] = set()

        self._build_ui()
        self._apply_template_defaults(ProjectTemplate.EMPTY_2D)

    # --- UI construction ---------------------------------------------------------

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.name_field = QLineEdit("MyGame")
        form.addRow(tr("wizard.name"), self.name_field)

        location_row = QHBoxLayout()
        self.location_field = QLineEdit(str(self.default_location))
        browse_button = QLabel()
        from PySide6.QtWidgets import QPushButton

        browse = QPushButton(tr("wizard.browse"))
        browse.clicked.connect(self._browse_location)
        location_row.addWidget(self.location_field)
        location_row.addWidget(browse)
        form.addRow(tr("wizard.location"), location_row)
        layout.addLayout(form)

        layout.addWidget(QLabel(f"<b>{tr('wizard.template')}</b>"))
        self.template_list = QListWidget()
        self.template_list.setMaximumHeight(160)
        for template in TEMPLATES:
            item = QListWidgetItem(tr(f"template.{template.value}"))
            item.setData(Qt.UserRole, template)
            self.template_list.addItem(item)
        self.template_list.setCurrentRow(0)
        self.template_list.currentItemChanged.connect(self._on_template_changed)
        layout.addWidget(self.template_list)

        self.description_label = QLabel()
        self.description_label.setWordWrap(True)
        layout.addWidget(self.description_label)

        self.advanced_box = QGroupBox(tr("wizard.advanced"))
        self.advanced_box.setCheckable(True)
        self.advanced_box.setChecked(False)  # collapsed by default
        self._build_advanced_fields()
        layout.addWidget(self.advanced_box)

        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        create_button = buttons.addButton(tr("wizard.create"), QDialogButtonBox.AcceptRole)
        create_button.setDefault(True)
        buttons.accepted.connect(self._on_create)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _build_advanced_fields(self) -> None:
        form = QFormLayout(self.advanced_box)

        self.physics_check = QCheckBox(tr("wizard.opt.physics"))
        self.tilemap_check = QCheckBox(tr("wizard.opt.tilemap"))
        self.ui_check = QCheckBox(tr("wizard.opt.ui"))
        self.audio_check = QCheckBox(tr("wizard.opt.audio"))
        self.pixel_perfect_check = QCheckBox(tr("wizard.opt.pixel_perfect"))

        for name, checkbox in (
            ("physics", self.physics_check),
            ("tilemap", self.tilemap_check),
            ("ui", self.ui_check),
            ("audio", self.audio_check),
            ("pixel_perfect", self.pixel_perfect_check),
        ):
            checkbox.toggled.connect(lambda _checked=False, n=name: self._touched_fields.add(n))
            form.addRow(checkbox)

        resolution_row = QHBoxLayout()
        self.width_field = SafeSpinBox()
        self.width_field.setRange(64, 7680)
        self.height_field = SafeSpinBox()
        self.height_field.setRange(64, 4320)
        self.width_field.valueChanged.connect(lambda _v: self._touched_fields.add("resolution"))
        self.height_field.valueChanged.connect(lambda _v: self._touched_fields.add("resolution"))
        resolution_row.addWidget(self.width_field)
        resolution_row.addWidget(QLabel("x"))
        resolution_row.addWidget(self.height_field)
        form.addRow(tr("wizard.opt.resolution"), resolution_row)

    # --- Template selection --------------------------------------------------------

    def selected_template(self) -> ProjectTemplate:
        """The currently highlighted template.

        Coerced through `ProjectTemplate.from_any` rather than trusting
        the stored type directly: because `ProjectTemplate` subclasses
        `str`, Qt's `QVariant` round-trip can hand back a plain `str`
        instead of the enum member it was given, depending on the binding
        and platform. Reading it back typed either way is cheap insurance
        against a real bug we hit while testing this exact path.
        """
        item = self.template_list.currentItem()
        if item is None:
            return ProjectTemplate.EMPTY_2D
        return ProjectTemplate.from_any(item.data(Qt.UserRole))

    def _on_template_changed(self, current: QListWidgetItem, _previous) -> None:
        if current is None:
            return
        self._apply_template_defaults(ProjectTemplate.from_any(current.data(Qt.UserRole)))

    def _apply_template_defaults(self, template: ProjectTemplate) -> None:
        """Fill the Advanced section with this template's recommendations.

        Only fields the user has not already overridden by hand are
        touched, so switching templates to compare them doesn't erase a
        deliberate choice.

        Every `setChecked`/`setValue` below is wrapped in `blockSignals`.
        Without that, the *programmatic* change fires the same
        `toggled`/`valueChanged` signal a real click does, which would mark
        the field "touched" by the act of applying a template default --
        including the very first defaults applied in `__init__`. The
        practical effect of that bug: picking Visual Novel after the
        dialog opened on Empty2D silently kept Empty2D's Physics=On,
        because the initial fill had already (wrongly) marked "physics" as
        user-touched.
        """
        info = get_template(template)
        defaults = info.defaults
        self.description_label.setText(tr(defaults.description_key))

        for name, widget, value in (
            ("physics", self.physics_check, defaults.physics),
            ("tilemap", self.tilemap_check, defaults.tilemap),
            ("ui", self.ui_check, defaults.ui),
            ("audio", self.audio_check, defaults.audio),
            ("pixel_perfect", self.pixel_perfect_check, defaults.pixel_perfect),
        ):
            if name in self._touched_fields:
                continue
            widget.blockSignals(True)
            widget.setChecked(value)
            widget.blockSignals(False)

        if "resolution" not in self._touched_fields:
            for widget, value in (
                (self.width_field, defaults.resolution[0]),
                (self.height_field, defaults.resolution[1]),
            ):
                widget.blockSignals(True)
                widget.setValue(value)
                widget.blockSignals(False)

    def _browse_location(self) -> None:
        directory = QFileDialog.getExistingDirectory(
            self, tr("wizard.location"), self.location_field.text()
        )
        if directory:
            self.location_field.setText(directory)

    # --- Creation --------------------------------------------------------------------

    def _on_create(self) -> None:
        name = self.name_field.text().strip()
        if not name:
            QMessageBox.warning(self, tr("wizard.title"), tr("wizard.name"))
            return

        project_root = Path(self.location_field.text()).expanduser() / name
        if (project_root / "project.ape").exists():
            QMessageBox.warning(
                self, tr("wizard.title"), f"'{project_root}' already has a project.ape"
            )
            return

        self.result_project_root = self.create_project(project_root)
        self.accept()

    def create_project(self, project_root: Path) -> Path:
        """Write project.ape, folders, and the template's starter scene.

        Split out from `_on_create` so tests (and any future non-interactive
        caller, like a CLI or an AI ProjectWizard-equivalent) can create a
        project the exact same way the dialog does, without a live QDialog.
        """
        import engine.components  # noqa: F401 -- registers built-in components
        from engine.ai_integration.command_executor import SceneCommandExecutor
        from engine.project.templates import build_starter_scene
        from engine.scene.scene import Scene

        template = self.selected_template()
        tilemap_enabled = self.tilemap_check.isChecked()

        config = ProjectConfig(
            project_name=self.name_field.text().strip(),
            template=template.value,
            systems=ProjectSystems(
                physics=self.physics_check.isChecked(),
                tilemap=tilemap_enabled,
                audio=self.audio_check.isChecked(),
                ui=self.ui_check.isChecked(),
                animation=True,
            ),
            settings=ProjectSettings(
                resolution=(self.width_field.value(), self.height_field.value()),
                pixel_perfect=self.pixel_perfect_check.isChecked(),
            ),
        )
        config.save(project_root)
        for folder in ("scenes", "assets", "scripts", "settings"):
            (project_root / folder).mkdir(parents=True, exist_ok=True)

        scene = Scene("Main")
        executor = SceneCommandExecutor(scene)
        build_starter_scene(template, executor, tilemap_enabled)
        scene.save(project_root / "scenes")

        return project_root
