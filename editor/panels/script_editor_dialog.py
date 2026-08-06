"""Script Editor: an in-app text editor for one Component script.

The beginner workflow this closes: before this dialog existed, "New
Script" created a file but the only way to actually write the component's
logic was to leave the editor and open an external text editor. Unity and
Godot both let you go from "create the script" to "write the script"
without ever leaving the app; this is that same loop for AI Pie Engine.

Deliberately plain -- no syntax highlighting, no autocomplete. A real code
editor is a project of its own; this is "good enough to fix a typo or
write a short Component without alt-tabbing," which covers the actual
beginner need. Anyone who wants a full IDE experience already has one and
can keep editing the same file there -- saving from here or from an
external editor both land on disk the same way, and `ScriptManager`'s
hot-reload picks up either.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
)

from engine.localization import tr
from engine.scripting.script_manager import ScriptManager


class ScriptEditorDialog(QDialog):
    """Edits one script file, saving and hot-reloading it in place.

    Args:
        script_path: The `.py` file to edit. Must already exist.
        scripts: The project's ScriptManager, used to reload the file (and
            rebind any live component instances) after a save.
        scene: The active scene, passed through to `reload_changed` so
            components already placed in it pick up the edit immediately
            rather than only on the next scene load.
    """

    def __init__(
        self,
        script_path: Path,
        scripts: ScriptManager,
        scene=None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.script_path = Path(script_path)
        self.scripts = scripts
        self.scene = scene
        self._saved_text = self.script_path.read_text(encoding="utf-8")

        self.setWindowTitle(tr("script_editor.title", name=self.script_path.name))
        self.resize(720, 560)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        self.editor = QPlainTextEdit(self._saved_text)
        monospace = QFont("Monospace")
        monospace.setStyleHint(QFont.TypeWriter)
        self.editor.setFont(monospace)
        self.editor.setTabStopDistance(28)
        layout.addWidget(self.editor)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self._on_close_requested)
        save_button = buttons.addButton(
            tr("script_editor.save_and_reload"), QDialogButtonBox.AcceptRole
        )
        save_button.clicked.connect(self.save)
        layout.addWidget(buttons)

        QShortcut(QKeySequence.Save, self, activated=self.save)

    @property
    def has_unsaved_changes(self) -> bool:
        return self.editor.toPlainText() != self._saved_text

    def save(self) -> bool:
        """Write the editor's contents to disk and hot-reload the script.

        Returns True if the save succeeded (write + reload attempted;
        reload *errors*, like a syntax mistake, are reported in-dialog
        rather than blocking the save -- the file is still on disk exactly
        as the user left it, so they can fix the error and save again).
        """
        text = self.editor.toPlainText()
        try:
            self.script_path.write_text(text, encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, self.windowTitle(), str(exc))
            return False

        self._saved_text = text
        report = self.scripts.reload_changed(self.scene)
        if report.load_result.errors:
            QMessageBox.warning(
                self,
                self.windowTitle(),
                "\n".join(str(error) for error in report.load_result.errors),
            )
        return True

    def _on_close_requested(self) -> None:
        if self.has_unsaved_changes:
            choice = QMessageBox.question(
                self, self.windowTitle(), tr("script_editor.unsaved_changes")
            )
            if choice != QMessageBox.Yes:
                return
        self.reject()
