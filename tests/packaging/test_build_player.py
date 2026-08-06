"""Tests for the Build Game export pipeline.

The one genuinely slow, real end-to-end PyInstaller build (proving the
whole pipeline actually produces a runnable executable) was done manually
during development, not in this suite -- a real build takes on the order
of a minute, which is not something every test run should pay for. These
tests instead cover the logic around that build: name sanitization, data
collection, and error handling for the ways it can fail before PyInstaller
is even invoked.
"""

import sys

import pytest

from engine.packaging.build_player import (
    _collect_data_args,
    build_player,
    sanitize_executable_name,
)
from engine.project.project_config import ProjectConfig


# --- Name sanitization --------------------------------------------------------


def test_sanitize_simple_name() -> None:
    assert sanitize_executable_name("Platformer_Demo") == "Platformer_Demo"


def test_sanitize_strips_punctuation() -> None:
    assert sanitize_executable_name("My Game!! 2") == "MyGame2"


def test_sanitize_collapses_whitespace() -> None:
    assert sanitize_executable_name("  My   Game  ") == "MyGame"


def test_sanitize_empty_falls_back_to_game() -> None:
    assert sanitize_executable_name("") == "Game"
    assert sanitize_executable_name("   ") == "Game"
    assert sanitize_executable_name("!!!") == "Game"


def test_sanitize_keeps_hyphens() -> None:
    assert sanitize_executable_name("Space-Shooter") == "Space-Shooter"


# --- Data collection -----------------------------------------------------------


def _make_project(tmp_path, with_subdirs=True):
    ProjectConfig(project_name="Test").save(tmp_path)
    if with_subdirs:
        for folder in ("scenes", "assets", "scripts"):
            (tmp_path / folder).mkdir()
    return tmp_path


def test_collect_data_args_includes_all_subdirs(tmp_path) -> None:
    _make_project(tmp_path)
    entries = _collect_data_args(tmp_path)

    joined = " ".join(entries)
    assert "project.ape" in joined
    assert "scenes" in joined
    assert "assets" in joined
    assert "scripts" in joined


def test_collect_data_args_uses_platform_separator(tmp_path) -> None:
    _make_project(tmp_path)
    entries = _collect_data_args(tmp_path)
    expected_sep = ";" if sys.platform.startswith("win") else ":"
    assert all(expected_sep in entry for entry in entries)


def test_collect_data_args_missing_subdir_raises(tmp_path) -> None:
    _make_project(tmp_path, with_subdirs=False)
    (tmp_path / "scenes").mkdir()
    (tmp_path / "assets").mkdir()
    # scripts/ deliberately missing

    with pytest.raises(FileNotFoundError, match="scripts"):
        _collect_data_args(tmp_path)


# --- build_player error handling (no real PyInstaller invocation) -------------


def test_missing_project_ape_fails_cleanly(tmp_path) -> None:
    result = build_player(tmp_path, tmp_path / "out")

    assert result.success is False
    assert "project.ape" in result.message


def test_missing_subdir_fails_before_building(tmp_path) -> None:
    _make_project(tmp_path, with_subdirs=False)
    (tmp_path / "scenes").mkdir()
    (tmp_path / "assets").mkdir()

    result = build_player(tmp_path, tmp_path / "out")

    assert result.success is False
    assert "scripts" in result.message


def test_log_callback_receives_progress_lines(tmp_path, monkeypatch) -> None:
    """Verifies the on_log wiring without running a real (slow) build."""
    _make_project(tmp_path)

    def fake_run(args):
        raise SystemExit(1)  # simulate a PyInstaller failure, cheaply

    monkeypatch.setattr("PyInstaller.__main__.run", fake_run)

    lines = []
    result = build_player(tmp_path, tmp_path / "out", on_log=lines.append)

    assert result.success is False
    assert any("Building" in line for line in lines)


def test_output_missing_after_build_is_reported(tmp_path, monkeypatch) -> None:
    """PyInstaller can exit 0 without producing the expected file name."""
    _make_project(tmp_path)

    def fake_run(args):
        return None  # "succeeds" but writes nothing

    monkeypatch.setattr("PyInstaller.__main__.run", fake_run)

    result = build_player(tmp_path, tmp_path / "out")

    assert result.success is False
    assert "not found" in result.message.lower()


def test_pyinstaller_not_installed_fails_cleanly(tmp_path, monkeypatch) -> None:
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "PyInstaller.__main__":
            raise ImportError("no module")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    result = build_player(tmp_path, tmp_path / "out")

    assert result.success is False
    assert "PyInstaller" in result.message
