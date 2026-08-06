"""CodeEditor: a lightweight, snippet-based autocomplete text editor.

Not a full IDE -- no syntax highlighting, no static analysis, no
language-server. What it gives a beginner is the specific thing asked for:
type a couple of letters, a short popup of matching Python
keywords/builtins (plus a handful of AI Pie Engine Component method
skeletons) appears, and picking one inserts the *whole shape*, not just
the bare word -- selecting "print" after typing "p" inserts `print("")`
with the cursor already sitting between the quotes, ready to type. The
value isn't the word-completion itself (any editor has that); it's not
needing to already know that a print statement needs parentheses and
quotes before you can use it.

Cursor placement uses a marker character (`\\x00`, a byte that can never
appear in typed source) embedded in each template at authoring time, so
"where does the cursor end up" is computed once from the template string
itself rather than hand-counted per snippet -- hand-counting character
offsets is exactly the kind of thing that quietly drifts wrong the moment
a template is edited later.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import QCompleter, QPlainTextEdit


@dataclass
class CodeSnippet:
    """One completion entry.

    Attributes:
        trigger: What's typed to match, and what the popup list shows.
        template: The full text inserted when this entry is chosen.
        cursor_position: Where the cursor lands afterward, as a character
            offset from the start of `template`.
    """

    trigger: str
    template: str
    cursor_position: int


_CURSOR_MARKER = "\x00"


def _snippet(trigger: str, template_with_marker: str) -> CodeSnippet:
    """Build a CodeSnippet from a template containing one cursor marker."""
    position = template_with_marker.index(_CURSOR_MARKER)
    return CodeSnippet(trigger, template_with_marker.replace(_CURSOR_MARKER, ""), position)


_M = _CURSOR_MARKER

#: Curated, not exhaustive: common builtins/keywords, plus the Component
#: lifecycle methods a script in this engine reaches for constantly (see
#: projects/DemoProject/scripts/example_components.py). Anything not
#: listed here still works fine to type by hand; it just doesn't get a
#: one-key snippet.
PYTHON_SNIPPETS: list[CodeSnippet] = [
    # Builtins that always take an argument -- the snippet's whole value
    # is not having to remember the parens/quotes shape by hand.
    _snippet("print", f'print("{_M}")'),
    _snippet("len", f"len({_M})"),
    _snippet("range", f"range({_M})"),
    _snippet("str", f"str({_M})"),
    _snippet("int", f"int({_M})"),
    _snippet("float", f"float({_M})"),
    _snippet("bool", f"bool({_M})"),
    _snippet("list", f"list({_M})"),
    _snippet("dict", f"dict({_M})"),
    _snippet("super", f"super().__init__(){_M}"),
    # Control flow, cursor left where a condition/name/body goes.
    _snippet("if", f"if {_M}:\n    "),
    _snippet("elif", f"elif {_M}:\n    "),
    _snippet("else", f"else:\n    {_M}"),
    _snippet("for", f"for i in range({_M}):\n    "),
    _snippet("while", f"while {_M}:\n    "),
    _snippet("def", f"def {_M}():\n    "),
    _snippet("class", f"class {_M}:\n    "),
    _snippet("return", f"return {_M}"),
    _snippet("import", f"import {_M}"),
    _snippet("from", f"from {_M} import "),
    _snippet("pass", f"pass{_M}"),
    _snippet("break", f"break{_M}"),
    _snippet("continue", f"continue{_M}"),
    _snippet("True", f"True{_M}"),
    _snippet("False", f"False{_M}"),
    _snippet("None", f"None{_M}"),
    _snippet("self", f"self{_M}"),
    # AI Pie Engine Component method skeletons.
    _snippet("start", f"def start(self) -> None:\n        {_M}"),
    _snippet("update", f"def update(self, delta_time: float) -> None:\n        {_M}"),
    _snippet(
        "oncollision", f"def on_collision_enter(self, collision) -> None:\n        {_M}"
    ),
    _snippet("ontrigger", f"def on_trigger_enter(self, other) -> None:\n        {_M}"),
    _snippet("onclick", f"def on_click(self) -> None:\n        {_M}"),
    _snippet("vector2", f"Vector2({_M}, )"),
]


class CodeEditor(QPlainTextEdit):
    """A QPlainTextEdit with popup-list snippet completion.

    Args:
        snippets: Completion entries, keyed internally by trigger.
            Defaults to `PYTHON_SNIPPETS`; overridable mainly so tests can
            supply a small, exact list instead of the full curated one.
    """

    def __init__(self, snippets: Optional[list[CodeSnippet]] = None, parent=None) -> None:
        super().__init__(parent)
        self.snippets: dict[str, CodeSnippet] = {
            s.trigger: s for s in (snippets if snippets is not None else PYTHON_SNIPPETS)
        }

        monospace = QFont("Monospace")
        monospace.setStyleHint(QFont.TypeWriter)
        self.setFont(monospace)
        self.setTabStopDistance(28)

        self.completer = QCompleter(sorted(self.snippets), self)
        self.completer.setWidget(self)
        self.completer.setCompletionMode(QCompleter.PopupCompletion)
        self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.completer.activated.connect(self._insert_completion)

    # --- Completion plumbing ----------------------------------------------

    def _word_under_cursor(self) -> str:
        cursor = self.textCursor()
        cursor.select(QTextCursor.WordUnderCursor)
        return cursor.selectedText()

    def _insert_completion(self, trigger: str) -> None:
        """Replace the just-typed prefix with the chosen snippet's template.

        The cursor lands exactly where `CodeSnippet.cursor_position` says,
        computed by capturing the insertion start position *before*
        inserting rather than walking backward from the end -- simpler to
        reason about and immune to the kind of off-by-one drift manual
        "move left N characters" arithmetic invites.
        """
        cursor = self.textCursor()
        cursor.select(QTextCursor.WordUnderCursor)
        insertion_start = cursor.selectionStart()
        cursor.removeSelectedText()

        snippet = self.snippets.get(trigger)
        if snippet is None:
            cursor.insertText(trigger)
            self.setTextCursor(cursor)
            return

        cursor.insertText(snippet.template)
        cursor.setPosition(insertion_start + snippet.cursor_position)
        self.setTextCursor(cursor)

    def _has_match(self, prefix: str) -> bool:
        lowered = prefix.lower()
        return any(trigger.lower().startswith(lowered) for trigger in self.snippets)

    def keyPressEvent(self, event) -> None:
        if self.completer.popup().isVisible():
            # These keys belong to the popup (accept/dismiss/navigate)
            # while it's open. QCompleter installs its own event handling
            # on this widget via `setWidget(self)`, so ignoring the event
            # here -- rather than letting the base class insert a literal
            # newline/tab -- is what lets the completer's own handling run.
            if event.key() in (
                Qt.Key_Enter, Qt.Key_Return, Qt.Key_Escape, Qt.Key_Tab, Qt.Key_Backtab,
            ):
                event.ignore()
                return

        is_manual_trigger = (
            bool(event.modifiers() & Qt.ControlModifier) and event.key() == Qt.Key_Space
        )
        if not is_manual_trigger:
            super().keyPressEvent(event)

        prefix = self._word_under_cursor()
        if not is_manual_trigger and (not prefix or not self._has_match(prefix)):
            self.completer.popup().hide()
            return

        if prefix != self.completer.completionPrefix():
            self.completer.setCompletionPrefix(prefix)
            self.completer.popup().setCurrentIndex(
                self.completer.completionModel().index(0, 0)
            )

        rect = self.cursorRect()
        rect.setWidth(
            self.completer.popup().sizeHintForColumn(0)
            + self.completer.popup().verticalScrollBar().sizeHint().width()
        )
        self.completer.complete(rect)
