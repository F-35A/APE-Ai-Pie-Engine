import json

import pytest

from engine.project.project_config import ProjectConfig, PROJECT_FILE_NAME


def test_round_trip_save_and_load(tmp_path) -> None:
    config = ProjectConfig(
        project_name="MyGame",
        language="ko-KR",
        template="Platformer",
    )
    config.systems.tilemap = True
    config.settings.resolution = (1920, 1080)
    config.settings.pixel_perfect = True

    config.save(tmp_path)
    loaded = ProjectConfig.load(tmp_path)

    assert loaded.project_name == "MyGame"
    assert loaded.language == "ko-KR"
    assert loaded.template == "Platformer"
    assert loaded.systems.tilemap is True
    assert loaded.settings.resolution == (1920, 1080)
    assert loaded.settings.pixel_perfect is True


def test_load_missing_file_raises(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        ProjectConfig.load(tmp_path)


def test_load_invalid_json_raises(tmp_path) -> None:
    (tmp_path / PROJECT_FILE_NAME).write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError):
        ProjectConfig.load(tmp_path)


def test_missing_keys_fall_back_to_defaults(tmp_path) -> None:
    (tmp_path / PROJECT_FILE_NAME).write_text(json.dumps({"project_name": "Bare"}), encoding="utf-8")
    loaded = ProjectConfig.load(tmp_path)

    assert loaded.project_name == "Bare"
    assert loaded.language == "en-US"
    assert loaded.systems.physics is True
    assert loaded.settings.resolution == (1280, 720)


def test_save_creates_project_root_if_missing(tmp_path) -> None:
    new_root = tmp_path / "nested" / "MyGame"
    config = ProjectConfig(project_name="Nested")

    path = config.save(new_root)

    assert path.exists()
    assert path.name == PROJECT_FILE_NAME


def test_file_is_human_readable_json(tmp_path) -> None:
    config = ProjectConfig(project_name="Readable")
    path = config.save(tmp_path)

    raw = path.read_text(encoding="utf-8")
    parsed = json.loads(raw)  # must be valid JSON
    assert parsed["project_name"] == "Readable"
    assert "\n" in raw  # indented, not minified -- human/AI readability requirement
