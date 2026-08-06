"""Hierarchy panel: the scene's GameObject tree.

Left side of the editor. Shows the object tree, lets the user select,
rename, re-parent by drag, and delete.

Every mutation is routed through `SceneCommandExecutor` -- the panel never
touches a GameObject directly. That is the Phase 0 rule, and it is what
makes drag-to-reparent undoable and keeps the AI layer in sync for free.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QMenu,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from engine.ai_integration.command_executor import SceneCommandExecutor
from engine.localization import tr
from engine.scene.game_object import GameObject

#: Qt item data role used to stash a GameObject's stable id on its row.
#: Ids rather than object references, so a rebuilt tree cannot hold stale
#: pointers to destroyed objects.
OBJECT_ID_ROLE = Qt.UserRole + 1


class HierarchyPanel(QWidget):
    """Displays and edits the scene tree."""

    #: Emitted with a GameObject id when the selection changes, or "" when
    #: nothing is selected.
    selection_changed = Signal(str)

    #: Emitted with a GameObject id when the user asks to save it as a
    #: prefab. The main window owns the actual save (it needs the project
    #: root and a name prompt this panel doesn't hold).
    create_prefab_requested = Signal(str)

    def __init__(self, executor: SceneCommandExecutor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.executor = executor
        self._refreshing = False

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("panel.scene")])
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setDragDropMode(QAbstractItemView.InternalMove)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.setEditTriggers(QAbstractItemView.EditKeyPressed)

        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.customContextMenuRequested.connect(self._show_context_menu)
        self.tree.itemChanged.connect(self._on_item_renamed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tree)

    # --- Population -----------------------------------------------------------

    def retranslate(self) -> None:
        """Re-apply translated labels after a language change."""
        self.tree.setHeaderLabels([tr("panel.scene")])

    def refresh(self) -> None:
        """Rebuild the tree from the current scene, preserving selection.

        Losing the selected object on every refresh would make the
        Inspector flicker empty during edits, so the id is captured and
        restored around the rebuild.
        """
        selected = self.selected_object_id()
        self._refreshing = True
        self.tree.clear()

        scene = self.executor.scene
        if scene is not None:
            for root in scene.root_objects:
                self.tree.addTopLevelItem(self._build_item(root))
            self.tree.expandAll()

        self._refreshing = False
        if selected:
            self.select_object(selected)

    def _build_item(self, obj: GameObject) -> QTreeWidgetItem:
        item = QTreeWidgetItem([obj.name])
        item.setData(0, OBJECT_ID_ROLE, obj.object_id)
        item.setFlags(item.flags() | Qt.ItemIsEditable)
        if not obj.active:
            # Inactive objects are dimmed rather than hidden, so users can
            # still find and re-enable them.
            item.setForeground(0, Qt.gray)
        for child in obj.children:
            item.addChild(self._build_item(child))
        return item

    # --- Selection ------------------------------------------------------------

    def selected_object_id(self) -> str:
        """Id of the selected GameObject, or "" if none."""
        items = self.tree.selectedItems()
        if not items:
            return ""
        return items[0].data(0, OBJECT_ID_ROLE) or ""

    def select_object(self, object_id: str) -> None:
        """Select a GameObject by id, if it is present in the tree."""
        item = self._find_item(object_id)
        if item is not None:
            self.tree.setCurrentItem(item)

    def _find_item(self, object_id: str) -> Optional[QTreeWidgetItem]:
        stack = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        while stack:
            item = stack.pop()
            if item is None:
                continue
            if item.data(0, OBJECT_ID_ROLE) == object_id:
                return item
            stack.extend(item.child(i) for i in range(item.childCount()))
        return None

    def _on_selection_changed(self) -> None:
        if self._refreshing:
            return
        self.selection_changed.emit(self.selected_object_id())

    # --- Editing --------------------------------------------------------------

    def _on_item_renamed(self, item: QTreeWidgetItem, column: int) -> None:
        if self._refreshing:
            return
        object_id = item.data(0, OBJECT_ID_ROLE)
        if not object_id:
            return
        self.executor.rename_object(object_id, item.text(column))

    def _show_context_menu(self, position) -> None:
        menu = QMenu(self)
        item = self.tree.itemAt(position)
        object_id = item.data(0, OBJECT_ID_ROLE) if item else ""

        menu.addAction(tr("hierarchy.create_empty"), lambda: self._create(None))
        if object_id:
            menu.addAction(tr("hierarchy.create_child"), lambda: self._create(object_id))
            menu.addSeparator()
            menu.addAction(tr("hierarchy.rename"), lambda: self.tree.editItem(item, 0))
            menu.addAction(tr("hierarchy.create_prefab"),
                           lambda: self.create_prefab_requested.emit(object_id))
            menu.addAction(tr("hierarchy.delete"),
                           lambda: self.executor.delete_object(object_id))

        menu.exec(self.tree.viewport().mapToGlobal(position))

    def _create(self, parent_id: Optional[str]) -> None:
        self.executor.create_object("GameObject", parent_id)

    def delete_selected(self) -> None:
        """Delete the selected GameObject, if any."""
        object_id = self.selected_object_id()
        if object_id:
            self.executor.delete_object(object_id)
