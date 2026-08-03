"""Console panel: log output, script errors, and the command audit trail.

Bottom of the editor.

Beginners will hit broken scripts constantly, so this panel is the single
place errors surface -- and it deliberately shows *who* made each change
(human or AI), which is how the audit trail from `HistoryLog` becomes
visible rather than theoretical.
"""

from __future__ import annotations

import logging
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from engine.localization import tr
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

#: Cap on retained lines. A runaway script printing every frame would
#: otherwise grow the list until the editor runs out of memory.
MAX_LINES: int = 500

#: Fallback colors, replaced by `apply_theme` once a theme is active.
#: Console text must stay legible on light, gray, and dark backgrounds,
#: so these come from the palette rather than being hard-coded.
DEFAULT_LEVEL_COLORS = {
    "error": "#C0392B",
    "warning": "#9A6700",
    "ai": "#0B6E99",
}


class ConsolePanel(QWidget):
    """Displays engine logs, script errors, and executed commands."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)

        self.autoscroll = QCheckBox(tr("console.autoscroll"))
        self.autoscroll.setChecked(True)

        self.clear_button = QPushButton(tr("console.clear"))
        clear = self.clear_button
        clear.clicked.connect(self.list.clear)

        toolbar = QHBoxLayout()
        toolbar.addWidget(clear)
        toolbar.addWidget(self.autoscroll)
        toolbar.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(toolbar)
        layout.addWidget(self.list)

        self._level_colors = dict(DEFAULT_LEVEL_COLORS)

    def apply_theme(self, theme) -> None:
        """Adopt a theme's console colors for future lines."""
        self._level_colors = {
            "error": theme.console_error,
            "warning": theme.console_warning,
            "ai": theme.console_ai,
        }

    def retranslate(self) -> None:
        """Re-apply translated labels after a language change."""
        self.clear_button.setText(tr("console.clear"))
        self.autoscroll.setText(tr("console.autoscroll"))

    def log(self, message: str, level: str = "info") -> None:
        """Append a line to the console."""
        stamp = datetime.now().strftime("%H:%M:%S")
        item = QListWidgetItem(f"[{stamp}] {message}")
        color = self._level_colors.get(level)
        if color is not None:
            item.setForeground(QColor(color))
        self.list.addItem(item)

        while self.list.count() > MAX_LINES:
            self.list.takeItem(0)

        if self.autoscroll.isChecked():
            self.list.scrollToBottom()

    def log_command(self, description: str, actor) -> None:
        """Record an executed command, tagged with who performed it."""
        actor_name = getattr(actor, "value", str(actor))
        level = "ai" if actor_name == "ai" else "info"
        self.log(f"{actor_name}: {description}", level)

    def log_script_errors(self, errors) -> None:
        """Report script load failures."""
        for error in errors:
            self.log(str(error), "error")


class ConsoleLogHandler(logging.Handler):
    """Routes Python logging records into the Console panel.

    Engine subsystems already log through the standard `logging` module, so
    piping that here means every existing warning (a missing texture, a
    failed script, an unavailable audio device) shows up in the editor
    without any subsystem needing to know the editor exists.
    """

    LEVEL_MAP = {
        logging.ERROR: "error",
        logging.CRITICAL: "error",
        logging.WARNING: "warning",
    }

    def __init__(self, console: ConsolePanel) -> None:
        super().__init__()
        self.console = console

    def emit(self, record: logging.LogRecord) -> None:
        level = self.LEVEL_MAP.get(record.levelno, "info")
        try:
            self.console.log(self.format(record), level)
        except RuntimeError:
            # The panel was destroyed while a log was in flight during
            # shutdown; dropping the line is correct, crashing is not.
            pass
