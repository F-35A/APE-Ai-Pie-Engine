"""Tests for ProjectPanel (scripts/prefabs/assets browser)."""

import pytest
from PySide6.QtWidgets import QApplication

import engine.components  # noqa: F401
from engine.ai_integration.command_executor import SceneCommandExecutor
from engine.scene.prefab import save_prefab
from engine.scene.scene import Scene
from editor.panels.project_panel import KIND_ASSET, KIND_PREFAB, KIND_SCRIPT, ProjectPanel


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def project(tmp_path):
    for folder in ("scripts", "prefabs", "assets"):
        (tmp_path / folder).mkdir()
    return tmp_path


@pytest.fixture
def panel(qapp, project):
    executor = SceneCommandExecutor(Scene("T"))
    p = ProjectPanel(executor)
    p.set_project_root(project)
    return p, executor, project


def test_empty_project_shows_three_empty_sections(panel) -> None:
    p, _, _ = panel
    assert p.tree.topLevelItemCount() == 3
    for i in range(3):
        assert p.tree.topLevelItem(i).childCount() == 0


def test_scripts_are_listed(panel) -> None:
    p, _, project = panel
    (project / "scripts" / "Player.py").write_text("# stub")

    p.refresh()

    section = p.tree.topLevelItem(0)
    assert section.childCount() == 1
    assert section.child(0).text(0) == "Player.py"


def test_underscore_prefixed_scripts_are_hidden(panel) -> None:
    p, _, project = panel
    (project / "scripts" / "_helpers.py").write_text("# helper")

    p.refresh()

    assert p.tree.topLevelItem(0).childCount() == 0


def test_prefabs_are_listed(panel) -> None:
    p, executor, project = panel
    obj = executor.scene.create_object("Enemy")
    save_prefab(obj, project / "prefabs")

    p.refresh()

    section = p.tree.topLevelItem(1)
    assert section.childCount() == 1
    assert section.child(0).text(0) == "Enemy.prefab"


def test_assets_are_listed(panel) -> None:
    p, _, project = panel
    (project / "assets" / "hero.png").write_bytes(b"fake")

    p.refresh()

    section = p.tree.topLevelItem(2)
    assert section.childCount() == 1


def test_double_clicking_a_script_emits_signal(panel) -> None:
    p, _, project = panel
    script = project / "scripts" / "Player.py"
    script.write_text("# stub")
    p.refresh()

    received = []
    p.edit_script_requested.connect(received.append)
    item = p.tree.topLevelItem(0).child(0)
    p._on_double_click(item, 0)

    assert received == [script]


def test_double_clicking_a_prefab_instantiates_it(panel) -> None:
    p, executor, project = panel
    obj = executor.scene.create_object("Enemy")
    save_prefab(obj, project / "prefabs")
    p.refresh()

    before = executor.scene.object_count
    item = p.tree.topLevelItem(1).child(0)
    p._on_double_click(item, 0)

    assert executor.scene.object_count == before + 1


def test_double_clicking_a_section_header_does_nothing(panel) -> None:
    """Section headers carry no KIND_ROLE/PATH_ROLE -- must not crash."""
    p, _, _ = panel
    header = p.tree.topLevelItem(0)
    p._on_double_click(header, 0)  # must not raise


def test_missing_project_root_is_safe(qapp) -> None:
    executor = SceneCommandExecutor(Scene("T"))
    panel = ProjectPanel(executor)
    panel.refresh()  # project_root is None; must not raise
    assert panel.tree.topLevelItemCount() == 0


def test_nonexistent_folders_are_safe(qapp, tmp_path) -> None:
    """A brand-new project might not have prefabs/ yet at all."""
    executor = SceneCommandExecutor(Scene("T"))
    panel = ProjectPanel(executor)
    panel.set_project_root(tmp_path)  # no scripts/prefabs/assets subfolders
    assert panel.tree.topLevelItemCount() == 3
