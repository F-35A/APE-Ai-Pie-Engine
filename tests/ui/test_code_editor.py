"""Tests for CodeEditor's snippet-based autocomplete.

The core contract this covers: typing a short prefix and accepting a
completion inserts the *full shape* (parens, quotes, indented body) with
the cursor left exactly where typing should continue -- not just the bare
word. Cursor position is verified as an absolute index, computed by the
marker-based snippet construction in code_editor.py rather than by hand,
so these tests double as a check that the marker math itself is correct.
"""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication

from editor.code_editor import CodeEditor, CodeSnippet, PYTHON_SNIPPETS, _snippet


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def make_editor(qapp, snippets=None) -> CodeEditor:
    editor = CodeEditor(snippets)
    cursor = editor.textCursor()
    cursor.movePosition(QTextCursor.End)
    editor.setTextCursor(cursor)
    return editor


# --- Snippet construction (marker math) ---------------------------------------


def test_snippet_marker_is_stripped() -> None:
    snippet = _snippet("x", "abc\x00def")
    assert "\x00" not in snippet.template
    assert snippet.template == "abcdef"


def test_snippet_cursor_position_matches_marker_location() -> None:
    snippet = _snippet("x", "abc\x00def")
    assert snippet.cursor_position == 3


def test_print_snippet_cursor_is_between_the_quotes() -> None:
    snippet = next(s for s in PYTHON_SNIPPETS if s.trigger == "print")
    assert snippet.template == 'print("")'
    assert snippet.template[: snippet.cursor_position] == 'print("'
    assert snippet.template[snippet.cursor_position :] == '")'


def test_all_shipped_snippets_have_valid_cursor_positions() -> None:
    """Every cursor_position must land inside the template, not past it."""
    for snippet in PYTHON_SNIPPETS:
        assert 0 <= snippet.cursor_position <= len(snippet.template)


def test_no_duplicate_triggers() -> None:
    triggers = [s.trigger for s in PYTHON_SNIPPETS]
    assert len(triggers) == len(set(triggers))


# --- Insertion behavior --------------------------------------------------------


def test_print_completion_replaces_prefix_and_places_cursor(qapp) -> None:
    editor = make_editor(qapp)
    editor.setPlainText("p")
    cursor = editor.textCursor()
    cursor.movePosition(QTextCursor.End)
    editor.setTextCursor(cursor)

    editor._insert_completion("print")

    assert editor.toPlainText() == 'print("")'
    assert editor.textCursor().position() == 7  # between the quotes


def test_typing_after_completion_lands_in_the_right_place(qapp) -> None:
    """The concrete ask: type 'p', accept 'print', keep typing -> valid code."""
    editor = make_editor(qapp)
    editor.setPlainText("p")
    cursor = editor.textCursor()
    cursor.movePosition(QTextCursor.End)
    editor.setTextCursor(cursor)

    editor._insert_completion("print")
    editor.textCursor().insertText("hello")

    assert editor.toPlainText() == 'print("hello")'


def test_completion_replaces_only_the_typed_prefix_not_the_whole_line(qapp) -> None:
    editor = make_editor(qapp)
    editor.setPlainText("        p")  # indented, mid-line
    cursor = editor.textCursor()
    cursor.movePosition(QTextCursor.End)
    editor.setTextCursor(cursor)

    editor._insert_completion("print")

    assert editor.toPlainText() == '        print("")'


def test_method_skeleton_snippet_preserves_indentation_and_body_cursor(qapp) -> None:
    editor = make_editor(qapp)
    editor.setPlainText("upd")
    cursor = editor.textCursor()
    cursor.movePosition(QTextCursor.End)
    editor.setTextCursor(cursor)

    editor._insert_completion("update")

    text = editor.toPlainText()
    assert text == "def update(self, delta_time: float) -> None:\n        "
    assert editor.textCursor().position() == len(text)  # cursor at the body


def test_unknown_trigger_inserts_the_bare_word(qapp) -> None:
    """Defensive fallback: an id not in the snippet map still does something sane."""
    editor = make_editor(qapp)
    editor.setPlainText("xyz")
    cursor = editor.textCursor()
    cursor.movePosition(QTextCursor.End)
    editor.setTextCursor(cursor)

    editor._insert_completion("xyz")

    assert editor.toPlainText() == "xyz"


# --- Matching -------------------------------------------------------------------


def test_has_match_is_case_insensitive(qapp) -> None:
    editor = make_editor(qapp)
    assert editor._has_match("P") is True
    assert editor._has_match("pr") is True


def test_has_match_false_for_nonsense(qapp) -> None:
    editor = make_editor(qapp)
    assert editor._has_match("zzzzz") is False


def test_custom_snippet_list_is_respected(qapp) -> None:
    """A caller-supplied snippet list, not just the default curated one."""
    custom = [CodeSnippet("foo", "foo_expanded", 3)]
    editor = make_editor(qapp, snippets=custom)

    assert "print" not in editor.snippets
    assert "foo" in editor.snippets
    assert editor._has_match("f") is True
    assert editor._has_match("p") is False


# --- Real key events -------------------------------------------------------------


def test_typing_shows_the_completion_popup(qapp) -> None:
    from PySide6.QtTest import QTest

    editor = make_editor(qapp)
    editor.show()
    editor.setFocus()

    QTest.keyClicks(editor, "p")

    assert editor.completer.popup().isVisible() is True


def test_typing_nonmatching_text_hides_the_popup(qapp) -> None:
    from PySide6.QtTest import QTest

    editor = make_editor(qapp)
    editor.show()
    editor.setFocus()

    QTest.keyClicks(editor, "zzzzz")

    assert editor.completer.popup().isVisible() is False
