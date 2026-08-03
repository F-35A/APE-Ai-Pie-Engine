"""Loading user-authored scripts from a project's `scripts/` folder.

A "script" is an ordinary Python file defining one or more `Component`
subclasses. The loader imports it, finds those subclasses, and registers
them in the `ComponentRegistry` so they can be attached to GameObjects,
saved into scenes, and (from Phase 9) created by an AI agent.

Isolation seam
--------------
Per the approved decision -- full Python for v1, no restrictive sandbox,
but "keep script loading isolated so sandboxing can be added later" -- every
piece of user code passes through exactly one method: `_execute_module`.
Adding a sandbox later means changing that one method (restricted globals,
an import allow-list, a subprocess, RestrictedPython, etc.) and nothing
else. No other part of the engine executes user code.

Error containment
-----------------
A script with a syntax error or a crash at import time must not take down
the editor. Failures are captured as `ScriptError` records and reported to
the Console; every other script still loads. This matters more than usual
here, because the target user is a beginner whose scripts *will* be broken
much of the time.
"""

from __future__ import annotations

import importlib.util
import inspect
import logging
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Optional, Type

from engine.components.component import Component
from engine.components.registry import ComponentRegistry, component_registry

logger = logging.getLogger("ape.scripting")

#: Prefix for the synthetic module names user scripts are imported under.
#: Namespacing them keeps a user file called `time.py` or `random.py` from
#: shadowing a stdlib module for the rest of the engine -- a genuinely
#: nasty failure mode for beginners who name files after what they do.
SCRIPT_MODULE_PREFIX = "ape_user_scripts"


@dataclass
class ScriptError:
    """A failure that occurred while loading one script file.

    Attributes:
        path: The script file that failed.
        message: Short one-line description, suitable for the Console.
        traceback_text: Full traceback, shown when the user expands the error.
    """

    path: Path
    message: str
    traceback_text: str = ""

    def __str__(self) -> str:
        return f"{self.path.name}: {self.message}"


@dataclass
class ScriptLoadResult:
    """Outcome of a load or reload pass.

    Attributes:
        loaded_files: Script files that imported successfully.
        registered_components: Names of Component subclasses registered.
        errors: Failures, one per script file that could not be loaded.
    """

    loaded_files: list[Path] = field(default_factory=list)
    registered_components: list[str] = field(default_factory=list)
    errors: list[ScriptError] = field(default_factory=list)

    @property
    def succeeded(self) -> bool:
        """True if no script failed to load."""
        return not self.errors

    def __str__(self) -> str:
        return (
            f"{len(self.loaded_files)} script(s), "
            f"{len(self.registered_components)} component(s), "
            f"{len(self.errors)} error(s)"
        )


class ScriptLoader:
    """Imports user scripts and registers the Components they define.

    Args:
        scripts_directory: Folder to scan, normally `<project>/scripts`.
        registry: Where discovered Component subclasses are registered.
    """

    def __init__(
        self,
        scripts_directory: Path | str,
        registry: Optional[ComponentRegistry] = None,
    ) -> None:
        self.scripts_directory = Path(scripts_directory)
        self.registry = registry or component_registry
        #: module name -> imported module, for reloading.
        self._modules: dict[str, ModuleType] = {}
        #: script path -> component names it defined, so a reload can
        #: unregister components deleted from the file.
        self._components_by_file: dict[Path, list[str]] = {}

    # --- Discovery ----------------------------------------------------------

    def discover(self) -> list[Path]:
        """Find every loadable script file, recursively and sorted.

        Files starting with `_` are skipped by convention, so a user can
        keep helper modules that should not be auto-imported.
        """
        if not self.scripts_directory.is_dir():
            return []
        return sorted(
            path
            for path in self.scripts_directory.rglob("*.py")
            if not path.name.startswith("_")
        )

    def module_name_for(self, path: Path) -> str:
        """Build the synthetic module name a script is imported under."""
        try:
            relative = path.relative_to(self.scripts_directory)
        except ValueError:
            relative = Path(path.name)
        parts = list(relative.with_suffix("").parts)
        return ".".join([SCRIPT_MODULE_PREFIX, *parts])

    # --- Loading ------------------------------------------------------------

    def load_all(self) -> ScriptLoadResult:
        """Load every script in the directory, collecting errors per file."""
        result = ScriptLoadResult()
        for path in self.discover():
            self.load_file(path, result)
        logger.info("Loaded scripts: %s", result)
        return result

    def load_file(
        self, path: Path, result: Optional[ScriptLoadResult] = None
    ) -> ScriptLoadResult:
        """Load one script file and register the Components it defines.

        Never raises on user error -- failures land in `result.errors`.
        """
        result = result if result is not None else ScriptLoadResult()
        path = Path(path)
        module_name = self.module_name_for(path)

        try:
            module = self._execute_module(path, module_name)
        except Exception as exc:  # noqa: BLE001 -- user code, anything can happen
            result.errors.append(
                ScriptError(
                    path=path,
                    message=f"{type(exc).__name__}: {exc}",
                    traceback_text=traceback.format_exc(),
                )
            )
            logger.warning("Failed to load script '%s': %s", path.name, exc)
            return result

        self._modules[module_name] = module
        result.loaded_files.append(path)

        registered = self._register_components(module, module_name, path, result)
        self._components_by_file[path] = registered
        return result

    def _execute_module(self, path: Path, module_name: str) -> ModuleType:
        """Import a script file as a module and execute it.

        **This is the single point where user code runs.** Any future
        sandboxing (restricted globals, import allow-lists, subprocess
        isolation) is implemented here and nowhere else. The module's
        globals dict is built explicitly below, which is exactly the hook a
        restricted-globals sandbox would need.

        Source is read and compiled directly rather than going through
        `SourceFileLoader`, which deliberately avoids Python's `.pyc`
        cache. That cache decides staleness from (mtime, size), so an edit
        that keeps a file the same size and lands within the same second as
        the previous load is silently ignored -- and "change 100 to 250 and
        save" is precisely that edit. Hot reload has to be trustworthy, so
        the bytecode cache is bypassed for user scripts.

        Raises:
            FileNotFoundError: If the script does not exist.
            SyntaxError: If the script does not parse.
            Exception: Anything the user's own module-level code raises.
        """
        if not path.is_file():
            raise FileNotFoundError(f"No script file at {path}")

        source = path.read_text(encoding="utf-8")
        code = compile(source, str(path), "exec")

        module = ModuleType(module_name)
        module.__file__ = str(path)
        module.__spec__ = importlib.util.spec_from_file_location(module_name, path)

        # Registered before execution so a script that imports itself, or
        # uses dataclasses/pickle (which look the module up by name),
        # resolves correctly.
        sys.modules[module_name] = module
        try:
            exec(code, module.__dict__)  # noqa: S102 -- running user scripts is the feature
        except Exception:
            sys.modules.pop(module_name, None)
            raise
        return module

    def _register_components(
        self,
        module: ModuleType,
        module_name: str,
        path: Path,
        result: ScriptLoadResult,
    ) -> list[str]:
        """Register every Component subclass *defined in* this module.

        Classes merely imported into the script (e.g. `from engine.components
        import SpriteRenderer`) are skipped by checking `__module__`, so a
        user's import statements do not cause spurious re-registration
        conflicts.
        """
        registered: list[str] = []
        for name, member in inspect.getmembers(module, inspect.isclass):
            if not issubclass(member, Component) or member is Component:
                continue
            if getattr(member, "__module__", None) != module_name:
                continue
            try:
                self.registry.register(member)
            except ValueError as exc:
                result.errors.append(ScriptError(path=path, message=str(exc)))
                continue
            registered.append(name)
            result.registered_components.append(name)
        return registered

    # --- Reloading ----------------------------------------------------------

    def unload_file(self, path: Path) -> list[str]:
        """Unregister the components a script defined and drop its module.

        Returns the names of the components that were unregistered.
        """
        path = Path(path)
        names = self._components_by_file.pop(path, [])
        for name in names:
            self.registry.unregister(name)
        module_name = self.module_name_for(path)
        self._modules.pop(module_name, None)
        sys.modules.pop(module_name, None)
        return names

    def reload_file(self, path: Path) -> ScriptLoadResult:
        """Unload then re-load a single script, picking up edits."""
        self.unload_file(path)
        return self.load_file(path)

    def components_from(self, path: Path) -> list[str]:
        """Names of the components a given script file defined."""
        return list(self._components_by_file.get(Path(path), []))

    @property
    def loaded_files(self) -> list[Path]:
        """Every script file currently loaded."""
        return list(self._components_by_file)

    def __repr__(self) -> str:
        return (
            f"<ScriptLoader dir='{self.scripts_directory}' "
            f"files={len(self._components_by_file)}>"
        )
