"""Tests for SaveSystem."""

import sys
from unittest.mock import patch

import pytest

from engine.save.save_system import SAVE_FILE_NAME, SaveSystem, default_save_directory


def test_default_save_directory(tmp_path) -> None:
    assert default_save_directory(tmp_path) == tmp_path / "saves"


def test_first_read_with_no_file_returns_default(tmp_path) -> None:
    save = SaveSystem(tmp_path)
    assert save.get("best_score", 0) == 0


def test_set_persists_to_disk(tmp_path) -> None:
    save = SaveSystem(tmp_path)
    save.set("best_score", 42)

    assert (tmp_path / SAVE_FILE_NAME).is_file()


def test_fresh_instance_reads_persisted_data(tmp_path) -> None:
    first = SaveSystem(tmp_path)
    first.set("best_score", 42)
    first.set("unlocked_level", 2)

    second = SaveSystem(tmp_path)
    assert second.get("best_score") == 42
    assert second.get("unlocked_level") == 2


def test_autosave_false_does_not_write_until_explicit_save(tmp_path) -> None:
    save = SaveSystem(tmp_path)
    save.set("score", 10, autosave=False)

    assert not (tmp_path / SAVE_FILE_NAME).is_file()

    save.save()
    assert (tmp_path / SAVE_FILE_NAME).is_file()


def test_clear_removes_data_and_file(tmp_path) -> None:
    save = SaveSystem(tmp_path)
    save.set("score", 10)
    save.clear()

    assert save.data == {}
    assert not (tmp_path / SAVE_FILE_NAME).is_file()

    fresh = SaveSystem(tmp_path)
    assert fresh.get("score", 0) == 0


def test_corrupt_save_file_does_not_crash(tmp_path) -> None:
    (tmp_path / SAVE_FILE_NAME).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / SAVE_FILE_NAME).write_text("{not json", encoding="utf-8")

    save = SaveSystem(tmp_path)
    assert save.load() == {}


def test_missing_directory_is_created_on_save(tmp_path) -> None:
    nested = tmp_path / "does" / "not" / "exist"
    save = SaveSystem(nested)
    assert save.save() is True
    assert (nested / SAVE_FILE_NAME).is_file()


def test_for_project_uses_saves_subfolder(tmp_path) -> None:
    save = SaveSystem.for_project(tmp_path)
    assert save.save_directory == tmp_path / "saves"


def test_for_shipped_game_unfrozen_uses_cwd(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    save = SaveSystem.for_shipped_game()
    assert save.save_directory == tmp_path / "saves"


def test_for_shipped_game_frozen_uses_executable_directory(tmp_path) -> None:
    fake_exe = tmp_path / "MyGame.exe"
    with patch.object(sys, "frozen", True, create=True), \
         patch.object(sys, "executable", str(fake_exe)):
        save = SaveSystem.for_shipped_game()
    assert save.save_directory == tmp_path / "saves"


def test_save_failure_returns_false_not_raise(tmp_path) -> None:
    """A save write failure (permissions, disk full) must not crash the game."""
    save = SaveSystem(tmp_path / "readonly")
    with patch("pathlib.Path.write_text", side_effect=OSError("disk full")):
        assert save.save() is False


def test_json_is_human_readable(tmp_path) -> None:
    save = SaveSystem(tmp_path)
    save.set("score", 10)
    raw = (tmp_path / SAVE_FILE_NAME).read_text(encoding="utf-8")
    assert "\n" in raw  # indented, not minified


def test_delete_removes_key_entirely(tmp_path) -> None:
    save = SaveSystem(tmp_path)
    save.set("lives", 3)
    save.delete("lives")

    assert "lives" not in save.data


def test_delete_falls_back_to_default_correctly(tmp_path) -> None:
    """The exact bug this method exists to prevent: set(key, None) leaves
    the key present with a None value, so get(key, default) returns None
    instead of the default. delete() actually removes the key.
    """
    save = SaveSystem(tmp_path)
    save.set("lives", 1)
    save.delete("lives")

    assert save.get("lives", 3) == 3


def test_set_none_does_not_fall_back_demonstrating_the_gotcha(tmp_path) -> None:
    """Documents the gotcha delete() exists to avoid -- set(key, None)
    is NOT the same as removing the key.
    """
    save = SaveSystem(tmp_path)
    save.set("lives", None)

    assert save.get("lives", 3) is None  # NOT 3 -- the key is present


def test_delete_missing_key_does_not_raise(tmp_path) -> None:
    save = SaveSystem(tmp_path)
    save.delete("never_set")  # must not raise


def test_delete_persists_to_disk(tmp_path) -> None:
    first = SaveSystem(tmp_path)
    first.set("lives", 3)
    first.delete("lives")

    second = SaveSystem(tmp_path)
    assert "lives" not in second.data
