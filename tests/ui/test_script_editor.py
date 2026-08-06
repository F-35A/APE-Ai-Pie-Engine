"""Tests for ScriptEditorDialog."""

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

import engine.components  # noqa: F401
from editor.panels.script_editor_dialog import ScriptEditorDialog
from engine.scripting.script_manager import ScriptManager


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def script_file(tmp_path):
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    path = scripts_dir / "Foo.py"
    path.write_text(
        "from engine.components.component import Component\n\n\nclass Foo(Component):\n    pass\n"
    )
    return path


@pytest.fixture
def manager(script_file):
    from engine.components.registry import ComponentRegistry

    # An isolated registry, not the shared global singleton -- otherwise
    # this test's "Foo" collides with every other test file's "Foo" (the
    # scripts/ example used throughout this suite), producing a real
    # "different class already registered" error and, in turn, a real
    # (blocking) QMessageBox.warning() the test never expected to appear.
    sm = ScriptManager(script_file.parent, registry=ComponentRegistry())
    sm.load_all()
    return sm


def test_loads_file_content(qapp, script_file, manager) -> None:
    dialog = ScriptEditorDialog(script_file, manager)
    assert dialog.editor.toPlainText() == script_file.read_text()


def test_no_unsaved_changes_initially(qapp, script_file, manager) -> None:
    dialog = ScriptEditorDialog(script_file, manager)
    assert dialog.has_unsaved_changes is False


def test_editing_marks_unsaved(qapp, script_file, manager) -> None:
    dialog = ScriptEditorDialog(script_file, manager)
    dialog.editor.setPlainText(dialog.editor.toPlainText() + "\n# edit")
    assert dialog.has_unsaved_changes is True


def test_save_writes_file_and_clears_unsaved_flag(qapp, script_file, manager) -> None:
    dialog = ScriptEditorDialog(script_file, manager)
    dialog.editor.setPlainText(dialog.editor.toPlainText().replace("pass", "x = 1"))

    result = dialog.save()

    assert result is True
    assert dialog.has_unsaved_changes is False
    assert "x = 1" in script_file.read_text()


def test_save_hot_reloads_the_component(qapp, script_file, manager) -> None:
    dialog = ScriptEditorDialog(script_file, manager)
    new_text = dialog.editor.toPlainText().replace(
        "class Foo(Component):\n    pass",
        "class Foo(Component):\n    serialized_fields = ('speed',)\n    def __init__(self):\n        super().__init__()\n        self.speed = 9\n",
    )
    dialog.editor.setPlainText(new_text)

    dialog.save()

    instance = manager.registry.create("Foo")
    assert instance.get_property("speed") == 9


def test_save_with_syntax_error_reports_but_keeps_file(qapp, script_file, manager, monkeypatch) -> None:
    dialog = ScriptEditorDialog(script_file, manager)
    dialog.editor.setPlainText("def broken(:")

    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    result = dialog.save()

    assert result is True  # the write itself succeeded
    assert script_file.read_text() == "def broken(:"


def test_close_without_changes_needs_no_confirmation(qapp, script_file, manager, monkeypatch) -> None:
    dialog = ScriptEditorDialog(script_file, manager)
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: asked.append(1))

    dialog._on_close_requested()

    assert asked == []


def test_close_with_changes_prompts_and_respects_no(qapp, script_file, manager, monkeypatch) -> None:
    dialog = ScriptEditorDialog(script_file, manager)
    dialog.editor.setPlainText("# changed")

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)
    dialog._on_close_requested()

    # Declining discard must not close the dialog or touch the file.
    assert dialog.isVisible() or not dialog.result()
    assert script_file.read_text() != "# changed"


def test_close_with_changes_prompts_and_respects_yes(qapp, script_file, manager, monkeypatch) -> None:
    dialog = ScriptEditorDialog(script_file, manager)
    dialog.editor.setPlainText("# changed")

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    dialog._on_close_requested()

    # Discarding must not write the unsaved change to disk.
    assert script_file.read_text() != "# changed"
