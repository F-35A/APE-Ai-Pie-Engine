"""Project panel: browse and manage the project's scripts, prefabs, and assets.

The Unity-style "Project" tab that sits alongside "Console" at the bottom
of the editor. Three sections, each backed directly by a folder on disk
(`scripts/`, `prefabs/`, `assets/`) rather than an imported asset
database -- consistent with the rest of this engine's file-is-the-source-
of-truth approach (a scene *is* its `.scene` JSON file; a prefab *is* its
`.prefab` JSON file). Double-click a script to edit it in place
(`ScriptEditorDialog`); double-click a prefab to instantiate it into the
active scene.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QMenu,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from engine.ai_integration.command_executor import SceneCommandExecutor
from engine.localization import tr
from engine.scripting.script_manager import ScriptManager

#: Qt item data roles used to tag what a row represents and where its file
#: lives, so double-click/context-menu handlers don't need to re-derive it
#: from the display text.
KIND_ROLE = Qt.UserRole + 1
PATH_ROLE = Qt.UserRole + 2

KIND_SCRIPT = "script"
KIND_PREFAB = "prefab"
KIND_ASSET = "asset"


class ProjectPanel(QWidget):
    """Browses `scripts/`, `prefabs/`, and `assets/` for the current project."""

    #: Emitted with a script Path when the user asks to edit it. The main
    #: window owns opening `ScriptEditorDialog` (it needs the live
    #: ScriptManager/scene references this panel doesn't hold).
    edit_script_requested = Signal(Path)

    def __init__(self, executor: SceneCommandExecutor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.executor = executor
        self.project_root: Optional[Path] = None

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("panel.project")])
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        self.tree.customContextMenuRequested.connect(self._show_context_menu)

        refresh_button = QPushButton(tr("project.refresh"))
        refresh_button.clicked.connect(self.refresh)
        toolbar = QHBoxLayout()
        toolbar.addStretch()
        toolbar.addWidget(refresh_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(toolbar)
        layout.addWidget(self.tree)

    # --- Population -----------------------------------------------------------

    def set_project_root(self, project_root: Path) -> None:
        """Point the panel at a (possibly new) project and refresh."""
        self.project_root = Path(project_root)
        self.refresh()

    def retranslate(self) -> None:
        self.tree.setHeaderLabels([tr("panel.project")])
        self.refresh()

    def refresh(self) -> None:
        """Rebuild the tree from what's currently on disk."""
        self.tree.clear()
        if self.project_root is None:
            return

        self._add_section(
            tr("project.scripts"), KIND_SCRIPT, self.project_root / "scripts", "*.py",
            skip_prefixed_underscore=True,
        )
        self._add_section(
            tr("project.prefabs"), KIND_PREFAB, self.project_root / "prefabs", "*.prefab",
        )
        self._add_section(
            tr("project.assets"), KIND_ASSET, self.project_root / "assets", "*",
            files_only=True,
        )
        self.tree.expandAll()

    def _add_section(
        self,
        title: str,
        kind: str,
        directory: Path,
        pattern: str,
        skip_prefixed_underscore: bool = False,
        files_only: bool = False,
    ) -> None:
        section = QTreeWidgetItem([title])
        section.setFlags(Qt.ItemIsEnabled)  # a header, not a selectable row
        self.tree.addTopLevelItem(section)

        if not directory.is_dir():
            return

        paths = sorted(directory.rglob(pattern)) if not files_only else sorted(
            p for p in directory.rglob(pattern) if p.is_file()
        )
        for path in paths:
            if not path.is_file():
                continue
            if skip_prefixed_underscore and path.name.startswith("_"):
                continue
            relative = path.relative_to(directory)
            item = QTreeWidgetItem([str(relative)])
            item.setData(0, KIND_ROLE, kind)
            item.setData(0, PATH_ROLE, str(path))
            section.addChild(item)

    # --- Interaction ------------------------------------------------------------

    def _on_double_click(self, item: QTreeWidgetItem, _column: int) -> None:
        kind = item.data(0, KIND_ROLE)
        path = item.data(0, PATH_ROLE)
        if kind is None or path is None:
            return  # a section header
        path = Path(path)

        if kind == KIND_SCRIPT:
            self.edit_script_requested.emit(path)
        elif kind == KIND_PREFAB:
            self._instantiate(path)
        # Assets: no default double-click action in v1 (no in-app image
        # viewer/audio previewer yet) -- selecting is still useful for the
        # context menu's "Delete", so the row exists either way.

    def _instantiate(self, prefab_path: Path) -> None:
        result = self.executor.instantiate_prefab(str(prefab_path))
        if not result.success:
            QMessageBox.warning(self, tr("panel.project"), result.message)

    def _show_context_menu(self, position) -> None:
        item = self.tree.itemAt(position)
        if item is None:
            return
        kind = item.data(0, KIND_ROLE)
        path = item.data(0, PATH_ROLE)
        if kind is None or path is None:
            return
        path = Path(path)

        menu = QMenu(self)
        if kind == KIND_SCRIPT:
            menu.addAction(tr("project.edit_script"), lambda: self.edit_script_requested.emit(path))
        elif kind == KIND_PREFAB:
            menu.addAction(tr("project.instantiate"), lambda: self._instantiate(path))
        menu.addSeparator()
        menu.addAction(tr("project.delete"), lambda: self._delete(path))
        menu.exec(self.tree.viewport().mapToGlobal(position))

    def _delete(self, path: Path) -> None:
        choice = QMessageBox.question(
            self,
            tr("project.confirm_delete_title"),
            tr("project.confirm_delete_body", name=path.name),
        )
        if choice != QMessageBox.Yes:
            return
        try:
            path.unlink()
        except OSError as exc:
            QMessageBox.warning(self, tr("project.confirm_delete_title"), str(exc))
            return
        self.refresh()
