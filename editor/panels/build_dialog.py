"""Build Game dialog: exports the current project as a standalone player.

Runs the build in a background `QThread`. A real build -- even for a
small project -- takes tens of seconds, since PyInstaller has to trace
the whole dependency graph; freezing the entire editor for that long
would read as a hang, not a running build.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from engine.localization import tr
from engine.packaging.build_player import BuildResult, build_player


class _BuildWorker(QThread):
    """Runs `build_player` off the UI thread, forwarding log lines live."""

    log_line = Signal(str)
    finished_build = Signal(object)  # BuildResult

    def __init__(self, project_root: Path, output_dir: Path) -> None:
        super().__init__()
        self.project_root = project_root
        self.output_dir = output_dir

    def run(self) -> None:
        result = build_player(self.project_root, self.output_dir, on_log=self.log_line.emit)
        self.finished_build.emit(result)


class BuildDialog(QDialog):
    """"Build Game" -- exports the project as a standalone executable."""

    def __init__(self, project_root: Path, parent=None) -> None:
        super().__init__(parent)
        self.project_root = Path(project_root)
        self.worker: _BuildWorker | None = None

        self.setWindowTitle(tr("build.title"))
        self.resize(600, 440)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        row = QHBoxLayout()
        self.output_field = QLineEdit(str(self.project_root / "builds"))
        browse = QPushButton(tr("wizard.browse"))
        browse.clicked.connect(self._browse)
        row.addWidget(QLabel(tr("build.output")))
        row.addWidget(self.output_field)
        row.addWidget(browse)
        layout.addLayout(row)

        layout.addWidget(QLabel(tr("build.log")))
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        layout.addWidget(self.log_view)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        self.build_button = buttons.addButton(tr("build.start"), QDialogButtonBox.AcceptRole)
        self.build_button.clicked.connect(self._start_build)
        layout.addWidget(buttons)

    def _browse(self) -> None:
        directory = QFileDialog.getExistingDirectory(
            self, tr("build.output"), self.output_field.text()
        )
        if directory:
            self.output_field.setText(directory)

    def _start_build(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return  # a build is already in progress
        self.build_button.setEnabled(False)
        self.log_view.clear()

        output_dir = Path(self.output_field.text())
        self.worker = _BuildWorker(self.project_root, output_dir)
        self.worker.log_line.connect(self.log_view.append)
        self.worker.finished_build.connect(self._on_finished)
        self.worker.start()

    def _on_finished(self, result: BuildResult) -> None:
        self.build_button.setEnabled(True)
        prefix = "\u2713 " if result.success else "\u2717 "
        self.log_view.append(prefix + result.message)
        if result.success and result.output_path is not None:
            self.log_view.append(tr("build.output_at", path=str(result.output_path)))
