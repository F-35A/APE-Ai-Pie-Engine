import sys

import pytest

from engine.components.registry import ComponentRegistry
from engine.scripting.script_loader import SCRIPT_MODULE_PREFIX, ScriptLoader


@pytest.fixture
def scripts_dir(tmp_path):
    directory = tmp_path / "scripts"
    directory.mkdir()
    return directory


@pytest.fixture
def loader(scripts_dir):
    return ScriptLoader(scripts_dir, ComponentRegistry())


def write_script(directory, name: str, body: str):
    path = directory / name
    path.write_text(body, encoding="utf-8")
    return path


SIMPLE_SCRIPT = """
from engine.components.component import Component

class Health(Component):
    serialized_fields = ("current",)
    def __init__(self):
        super().__init__()
        self.current = 100
"""


# --- Discovery ---------------------------------------------------------------


def test_discovery_finds_python_files(loader, scripts_dir) -> None:
    write_script(scripts_dir, "a.py", "")
    write_script(scripts_dir, "b.py", "")
    write_script(scripts_dir, "notes.txt", "")

    found = [p.name for p in loader.discover()]
    assert found == ["a.py", "b.py"]


def test_discovery_skips_underscore_files(loader, scripts_dir) -> None:
    write_script(scripts_dir, "player.py", "")
    write_script(scripts_dir, "_helpers.py", "")

    assert [p.name for p in loader.discover()] == ["player.py"]


def test_discovery_is_recursive(loader, scripts_dir) -> None:
    nested = scripts_dir / "enemies"
    nested.mkdir()
    write_script(nested, "slime.py", "")

    assert len(loader.discover()) == 1


def test_discovery_on_missing_directory_is_safe(tmp_path) -> None:
    loader = ScriptLoader(tmp_path / "does_not_exist", ComponentRegistry())
    assert loader.discover() == []


def test_module_names_are_namespaced(loader, scripts_dir) -> None:
    """A user file named time.py must not shadow the stdlib."""
    path = write_script(scripts_dir, "time.py", "")
    name = loader.module_name_for(path)

    assert name.startswith(SCRIPT_MODULE_PREFIX)
    assert name != "time"


# --- Loading -----------------------------------------------------------------


def test_load_registers_component(loader, scripts_dir) -> None:
    write_script(scripts_dir, "health.py", SIMPLE_SCRIPT)
    result = loader.load_all()

    assert result.succeeded is True
    assert "Health" in result.registered_components
    assert loader.registry.is_registered("Health")


def test_loaded_component_is_instantiable(loader, scripts_dir) -> None:
    write_script(scripts_dir, "health.py", SIMPLE_SCRIPT)
    loader.load_all()

    instance = loader.registry.create("Health")
    assert instance.get_property("current") == 100


def test_multiple_components_in_one_file(loader, scripts_dir) -> None:
    write_script(scripts_dir, "many.py", """
from engine.components.component import Component

class A(Component): pass
class B(Component): pass
""")
    result = loader.load_all()

    assert set(result.registered_components) == {"A", "B"}


def test_imported_components_are_not_reregistered(loader, scripts_dir) -> None:
    """Importing SpriteRenderer into a script must not re-register it."""
    write_script(scripts_dir, "uses_import.py", """
from engine.components.component import Component
from engine.components.sprite_renderer import SpriteRenderer

class MyThing(Component): pass
""")
    result = loader.load_all()

    assert result.registered_components == ["MyThing"]
    assert result.succeeded is True


# --- Error containment -------------------------------------------------------


def test_syntax_error_is_captured_not_raised(loader, scripts_dir) -> None:
    write_script(scripts_dir, "broken.py", "def oops(:\n")
    result = loader.load_all()

    assert result.succeeded is False
    assert len(result.errors) == 1
    assert "broken.py" in str(result.errors[0])


def test_runtime_error_at_import_is_captured(loader, scripts_dir) -> None:
    write_script(scripts_dir, "explodes.py", "raise RuntimeError('boom')")
    result = loader.load_all()

    assert result.succeeded is False
    assert "boom" in result.errors[0].message
    assert result.errors[0].traceback_text != ""


def test_one_broken_script_does_not_block_others(loader, scripts_dir) -> None:
    """A beginner's broken file must not make the whole project unloadable."""
    write_script(scripts_dir, "aaa_broken.py", "this is not python")
    write_script(scripts_dir, "zzz_good.py", SIMPLE_SCRIPT)

    result = loader.load_all()

    assert len(result.errors) == 1
    assert "Health" in result.registered_components
    assert loader.registry.is_registered("Health")


def test_failed_module_is_removed_from_sys_modules(loader, scripts_dir) -> None:
    path = write_script(scripts_dir, "explodes.py", "raise RuntimeError('boom')")
    loader.load_all()

    assert loader.module_name_for(path) not in sys.modules


def test_missing_file_is_captured(loader, scripts_dir) -> None:
    result = loader.load_file(scripts_dir / "ghost.py")
    assert result.succeeded is False


def test_duplicate_component_name_is_reported(loader, scripts_dir) -> None:
    write_script(scripts_dir, "one.py", SIMPLE_SCRIPT)
    write_script(scripts_dir, "two.py", SIMPLE_SCRIPT)

    result = loader.load_all()

    # Same class name from a different file: a real conflict the user must fix.
    assert len(result.errors) == 1


# --- Unload / reload ---------------------------------------------------------


def test_unload_unregisters_components(loader, scripts_dir) -> None:
    path = write_script(scripts_dir, "health.py", SIMPLE_SCRIPT)
    loader.load_all()

    removed = loader.unload_file(path)

    assert removed == ["Health"]
    assert loader.registry.is_registered("Health") is False


def test_reload_picks_up_edits(loader, scripts_dir) -> None:
    path = write_script(scripts_dir, "health.py", SIMPLE_SCRIPT)
    loader.load_all()
    assert loader.registry.create("Health").get_property("current") == 100

    write_script(scripts_dir, "health.py", SIMPLE_SCRIPT.replace("100", "250"))
    loader.reload_file(path)

    assert loader.registry.create("Health").get_property("current") == 250


def test_reload_replaces_the_class_object(loader, scripts_dir) -> None:
    path = write_script(scripts_dir, "health.py", SIMPLE_SCRIPT)
    loader.load_all()
    before = loader.registry.get("Health")

    loader.reload_file(path)

    assert loader.registry.get("Health") is not before


def test_components_from_tracks_ownership(loader, scripts_dir) -> None:
    path = write_script(scripts_dir, "health.py", SIMPLE_SCRIPT)
    loader.load_all()

    assert loader.components_from(path) == ["Health"]
