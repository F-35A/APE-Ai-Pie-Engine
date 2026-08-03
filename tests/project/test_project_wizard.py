"""Tests for the Project Wizard dialog."""

import json
from pathlib import Path

import pytest

from PySide6.QtWidgets import QApplication

from editor.panels.project_wizard import ProjectWizard
from engine.project.templates import TEMPLATES, ProjectTemplate


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    return app


@pytest.fixture
def wizard(qapp, tmp_path):
    return ProjectWizard(tmp_path)


def test_advanced_section_starts_collapsed(wizard) -> None:
    """'Default users should not need advanced settings.'"""
    assert wizard.advanced_box.isChecked() is False


def test_all_templates_are_listed(wizard) -> None:
    assert wizard.template_list.count() == len(TEMPLATES)


def test_default_selection_is_empty2d(wizard) -> None:
    assert wizard.selected_template() is ProjectTemplate.EMPTY_2D


@pytest.mark.parametrize("row,template", list(enumerate(TEMPLATES)))
def test_selecting_a_template_updates_the_field(wizard, row, template) -> None:
    wizard.template_list.setCurrentRow(row)
    assert wizard.selected_template() is template


@pytest.mark.parametrize("row,template", list(enumerate(TEMPLATES)))
def test_selecting_a_template_fills_recommended_defaults(wizard, row, template) -> None:
    wizard.template_list.setCurrentRow(row)
    defaults = TEMPLATES[template].defaults
    assert wizard.physics_check.isChecked() == defaults.physics
    assert wizard.tilemap_check.isChecked() == defaults.tilemap


def test_user_override_survives_switching_templates(wizard) -> None:
    """Regression: applying a template's defaults must not itself count as
    a user edit, or a real override gets silently discarded on the next
    template switch.
    """
    templates = list(TEMPLATES)
    wizard.template_list.setCurrentRow(templates.index(ProjectTemplate.PLATFORMER))
    assert wizard.tilemap_check.isChecked() is True

    wizard.tilemap_check.setChecked(False)  # a real user click
    wizard.template_list.setCurrentRow(templates.index(ProjectTemplate.VISUAL_NOVEL))
    wizard.template_list.setCurrentRow(templates.index(ProjectTemplate.PLATFORMER))

    assert wizard.tilemap_check.isChecked() is False


def test_untouched_fields_still_update_across_switches(wizard) -> None:
    templates = list(TEMPLATES)
    wizard.template_list.setCurrentRow(templates.index(ProjectTemplate.PLATFORMER))
    wizard.tilemap_check.setChecked(False)  # touch only tilemap

    wizard.template_list.setCurrentRow(templates.index(ProjectTemplate.VISUAL_NOVEL))

    # physics was never touched by hand, so it must follow VisualNovel's default
    assert wizard.physics_check.isChecked() == TEMPLATES[ProjectTemplate.VISUAL_NOVEL].defaults.physics


def test_description_updates_with_selection(wizard) -> None:
    wizard.template_list.setCurrentRow(1)
    first = wizard.description_label.text()
    wizard.template_list.setCurrentRow(4)
    second = wizard.description_label.text()
    assert first != second
    assert first != ""


# --- Project creation ----------------------------------------------------------


def test_create_project_writes_project_ape(wizard, tmp_path) -> None:
    wizard.name_field.setText("TestGame")
    root = wizard.create_project(tmp_path / "TestGame")

    config = json.loads((root / "project.ape").read_text())
    assert config["project_name"] == "TestGame"
    assert config["template"] == "Empty2D"


def test_create_project_makes_all_folders(wizard, tmp_path) -> None:
    root = wizard.create_project(tmp_path / "Folders")
    for folder in ("scenes", "assets", "scripts", "settings"):
        assert (root / folder).is_dir()


def test_create_project_saves_a_starter_scene(wizard, tmp_path) -> None:
    wizard.template_list.setCurrentRow(1)  # Platformer
    root = wizard.create_project(tmp_path / "SceneTest")

    scene_files = list((root / "scenes").glob("*.scene"))
    assert len(scene_files) == 1

    from engine.scene.scene import Scene

    scene = Scene.load(scene_files[0])
    assert scene.find("Player") is not None


def test_create_project_respects_advanced_overrides(wizard, tmp_path) -> None:
    wizard.template_list.setCurrentRow(1)  # Platformer: physics/tilemap on by default
    wizard.tilemap_check.setChecked(False)
    wizard.width_field.setValue(1920)
    wizard.height_field.setValue(1080)

    root = wizard.create_project(tmp_path / "Overridden")
    config = json.loads((root / "project.ape").read_text())

    assert config["systems"]["tilemap"] is False
    assert config["settings"]["resolution"] == [1920, 1080]


def test_created_platformer_project_actually_runs_and_lands() -> None:
    """The full pipeline: wizard -> project.ape -> scene -> real physics."""
    import tempfile

    from engine.core.application import Application

    with tempfile.TemporaryDirectory() as tmp:
        wizard = ProjectWizard(tmp)
        wizard.name_field.setText("RunTest")
        wizard.template_list.setCurrentRow(1)  # Platformer
        root = wizard.create_project(Path(tmp) / "RunTest")

        app = Application(root, headless=True)
        app.scenes.load_scene_by_name("Main")
        scene = app.scenes.active_scene
        player = scene.find("Player")
        start_y = player.transform.position.y

        for _ in range(200):
            app.physics.step(scene, 1 / 60)

        assert player.transform.position.y < start_y  # fell
        assert player.transform.position.y > -10  # and landed, not free-falling
        app.shutdown()
