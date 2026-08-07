"""CommandRegistry: the tool surface AI agents call.

Maps tool names to handlers plus JSON schemas. Deliberately transport
agnostic -- it knows nothing about MCP, HTTP, or stdio -- so a second
protocol adapter can be added later without touching engine logic. That
separation is the reason `protocol/` is its own package.

Every tool follows the same path:

    tool call -> schema validation -> permission check -> SceneCommandExecutor

The executor is the same object the editor's Inspector and Hierarchy use.
An AI cannot reach a mutation the editor cannot, cannot bypass validation,
and every change it makes lands in the same undo stack tagged as `ai`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from engine.ai_integration.command_executor import CommandResult, SceneCommandExecutor
from engine.ai_integration.history import Actor
from engine.ai_integration.permissions import (
    PermissionManager,
    PermissionRequest,
)
from engine.ai_integration.project_context import ProjectContextProvider

logger = logging.getLogger("ape.ai")


@dataclass
class ToolParameter:
    """One argument of a tool.

    `type` may be a single JSON Schema type or a list of them. Unions are
    needed because some arguments genuinely accept several shapes -- a
    property value can be a number, a string, a bool, or a `[x, y]` array.
    Declaring such a parameter as plain "string" would be a lie the agent
    acts on, and it would never think to send a vector.
    """

    name: str
    type: str | list[str]
    description: str
    required: bool = True
    default: Any = None

    def to_schema(self) -> dict[str, Any]:
        schema: dict[str, Any] = {"type": self.type, "description": self.description}
        if self.default is not None:
            schema["default"] = self.default
        return schema


@dataclass
class Tool:
    """A callable tool exposed to AI agents."""

    name: str
    description: str
    parameters: list[ToolParameter] = field(default_factory=list)
    handler: Optional[Callable[..., CommandResult]] = None

    def to_schema(self) -> dict[str, Any]:
        """JSON Schema form, as MCP and most tool-calling APIs expect."""
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": {
                "type": "object",
                "properties": {p.name: p.to_schema() for p in self.parameters},
                "required": [p.name for p in self.parameters if p.required],
            },
        }

    def validate(self, arguments: dict[str, Any]) -> Optional[str]:
        """Return an error message if `arguments` are invalid, else None.

        Validating here rather than letting the handler fail means an agent
        gets a precise, actionable message ("missing required argument
        'name'") instead of a Python TypeError it cannot interpret.
        """
        for parameter in self.parameters:
            if parameter.required and parameter.name not in arguments:
                return f"Missing required argument '{parameter.name}'"

        known = {parameter.name for parameter in self.parameters}
        unexpected = set(arguments) - known
        if unexpected:
            return (
                f"Unexpected argument(s): {', '.join(sorted(unexpected))}. "
                f"Expected: {', '.join(sorted(known)) or 'none'}"
            )
        return None


class CommandRegistry:
    """Registers, validates, permissions, and dispatches AI tool calls.

    Args:
        executor: The shared mutation gateway.
        context: Supplies project/scene information for read-only tools.
        permissions: Decides which actions need user confirmation.
        application: Optional Application, needed by scene and run tools.
    """

    def __init__(
        self,
        executor: SceneCommandExecutor,
        context: Optional[ProjectContextProvider] = None,
        permissions: Optional[PermissionManager] = None,
        application: Any = None,
    ) -> None:
        self.executor = executor
        self.context = context
        self.permissions = permissions or PermissionManager()
        self.application = application
        self._tools: dict[str, Tool] = {}
        self._register_default_tools()

    # --- Registration ------------------------------------------------------------

    def register(self, tool: Tool) -> Tool:
        """Add a tool to the surface."""
        self._tools[tool.name] = tool
        return tool

    def get(self, name: str) -> Optional[Tool]:
        """Look up a tool by name."""
        return self._tools.get(name)

    def tool_names(self) -> list[str]:
        """Every registered tool name, sorted."""
        return sorted(self._tools)

    def schemas(self) -> list[dict[str, Any]]:
        """JSON schemas for every tool, for advertising to an agent."""
        return [self._tools[name].to_schema() for name in self.tool_names()]

    # --- Dispatch ----------------------------------------------------------------

    def call(self, name: str, arguments: dict[str, Any] | None = None) -> CommandResult:
        """Validate, permission-check, and run a tool call.

        Never raises. An agent gets a structured failure it can read and
        recover from, and a malformed call cannot crash the editor.
        """
        arguments = dict(arguments or {})
        tool = self._tools.get(name)
        if tool is None:
            return CommandResult.fail(
                f"Unknown tool '{name}'. Available: {', '.join(self.tool_names())}"
            )

        error = tool.validate(arguments)
        if error is not None:
            return CommandResult.fail(error)

        request = PermissionRequest(
            tool=name,
            level=self.permissions.level_for(name),
            arguments=arguments,
            summary=self._summarize(name, arguments),
        )
        if not self.permissions.check(request):
            return CommandResult.fail(f"Denied by user: {request.summary}")

        if tool.handler is None:
            return CommandResult.fail(f"Tool '{name}' has no handler")

        try:
            return tool.handler(**arguments)
        except Exception as exc:  # noqa: BLE001 -- handlers touch user code
            logger.exception("Tool '%s' failed", name)
            return CommandResult.fail(f"{type(exc).__name__}: {exc}")

    @staticmethod
    def _summarize(name: str, arguments: dict[str, Any]) -> str:
        """Plain-language description for the confirmation dialog.

        Written for a user who does not know the tool names, since this is
        the last chance to catch a mistake before it happens.
        """
        target = arguments.get("object") or arguments.get("name") or ""
        summaries = {
            "CreateObject": f"Create a new object '{target}'",
            "DeleteObject": f"Delete '{target}' and everything inside it",
            "AddComponent": f"Add {arguments.get('component')} to '{target}'",
            "RemoveComponent": f"Remove {arguments.get('component')} from '{target}'",
            "SetProperty": (
                f"Change {arguments.get('component')}.{arguments.get('property')} "
                f"on '{target}' to {arguments.get('value')}"
            ),
            "RenameObject": f"Rename '{target}' to '{arguments.get('new_name')}'",
            "SetParent": f"Move '{target}' under '{arguments.get('parent') or 'the scene root'}'",
            "SetActive": f"{'Enable' if arguments.get('active') else 'Disable'} '{target}'",
            "CreateScript": f"Create the script file '{arguments.get('path')}'",
            "SaveScene": "Save the scene, overwriting the file on disk",
            "LoadScene": f"Load scene '{arguments.get('name')}', discarding unsaved changes",
            "ImportAsset": f"Import an asset to '{arguments.get('destination')}'",
            "RunProject": "Run the project",
        }
        return summaries.get(name, f"{name}({arguments})")

    # --- Default tool set ----------------------------------------------------------

    def _register_default_tools(self) -> None:
        """Register the tool surface specified in the design brief."""
        param = ToolParameter

        # --- Read-only ---------------------------------------------------------
        self.register(Tool(
            "GetProjectContext",
            "Get project metadata, scenes, assets, scripts, and available components.",
            [],
            lambda: CommandResult.ok(
                "Project context",
                **(self.context.full_context(self.executor.scene) if self.context else {}),
            ),
        ))
        self.register(Tool(
            "GetSceneTree",
            "Get the active scene's object hierarchy with component names.",
            [param("include_properties", "boolean",
                   "Include every component's property values.", False, False)],
            lambda include_properties=False: CommandResult.ok(
                "Scene tree",
                **(self.context.scene_tree(self.executor.scene, include_properties)
                   if self.context else self.executor.describe_scene()),
            ),
        ))
        self.register(Tool(
            "ListComponents",
            "List every component type that can be added, with its properties.",
            [],
            lambda: CommandResult.ok(
                "Available components",
                components=(self.context.available_components() if self.context else []),
            ),
        ))
        self.register(Tool(
            "ListScenes",
            "List the project's scene files.",
            [],
            lambda: CommandResult.ok(
                "Scenes", scenes=(self.context.scenes() if self.context else [])
            ),
        ))
        self.register(Tool(
            "GetProperties",
            "Read every property of one component on one object.",
            [param("object", "string", "Object name or id."),
             param("component", "string", "Component type name.")],
            lambda object, component: self.executor.get_properties(object, component),
        ))

        # --- Object mutation ----------------------------------------------------
        self.register(Tool(
            "CreateObject",
            "Create a GameObject, optionally as a child of another.",
            [param("name", "string", "Name for the new object."),
             param("parent", "string", "Parent object name or id.", False)],
            lambda name, parent=None: self.executor.create_object(name, parent, Actor.AI),
        ))
        self.register(Tool(
            "DeleteObject",
            "Delete a GameObject and all of its children.",
            [param("object", "string", "Object name or id.")],
            lambda object: self.executor.delete_object(object, Actor.AI),
        ))
        self.register(Tool(
            "RenameObject",
            "Rename a GameObject.",
            [param("object", "string", "Object name or id."),
             param("new_name", "string", "The new name.")],
            lambda object, new_name: self.executor.rename_object(object, new_name, Actor.AI),
        ))
        self.register(Tool(
            "SetParent",
            "Re-parent a GameObject, or move it to the scene root.",
            [param("object", "string", "Object name or id."),
             param("parent", "string", "New parent, or omit for the root.", False)],
            lambda object, parent=None: self.executor.set_parent(object, parent, Actor.AI),
        ))
        self.register(Tool(
            "SetActive",
            "Enable or disable a GameObject.",
            [param("object", "string", "Object name or id."),
             param("active", "boolean", "True to enable, False to disable.")],
            lambda object, active: self.executor.set_active(object, bool(active), Actor.AI),
        ))
        self.register(Tool(
            "CreatePrefab",
            "Save a GameObject (with its children and components) as a reusable prefab.",
            [param("object", "string", "Object name or id to save."),
             param("name", "string", "Prefab file name, without extension.", False)],
            self._create_prefab,
        ))
        self.register(Tool(
            "InstantiatePrefab",
            "Create a new GameObject in the scene from a saved prefab.",
            [param("name", "string", "Prefab name, without extension."),
             param("parent", "string", "Parent object name or id.", False)],
            self._instantiate_prefab,
        ))

        # --- Component mutation --------------------------------------------------
        self.register(Tool(
            "AddComponent",
            "Attach a component to a GameObject. Use ListComponents for valid names.",
            [param("object", "string", "Object name or id."),
             param("component", "string", "Component type name, e.g. 'Rigidbody2D'.")],
            lambda object, component: self.executor.add_component(object, component, Actor.AI),
        ))
        self.register(Tool(
            "RemoveComponent",
            "Remove a component from a GameObject. Transform cannot be removed.",
            [param("object", "string", "Object name or id."),
             param("component", "string", "Component type name.")],
            lambda object, component: self.executor.remove_component(
                object, component, Actor.AI
            ),
        ))
        self.register(Tool(
            "SetProperty",
            "Set one property on one component. Vectors take [x, y]; colors take '#RRGGBB'.",
            [param("object", "string", "Object name or id."),
             param("component", "string", "Component type name."),
             param("property", "string", "Property name."),
             param("value", ["string", "number", "boolean", "array"],
                   "New value. Vectors are [x, y]; colors are '#RRGGBB' strings.")],
            lambda object, component, property, value: self.executor.set_property(
                object, component, property, value, Actor.AI
            ),
        ))

        # --- Project-level --------------------------------------------------------
        self.register(Tool(
            "CreateScript",
            "Create a Python component script in the project's scripts folder.",
            [param("path", "string", "Path relative to scripts/, e.g. 'PlayerController.py'."),
             param("content", "string", "The full file contents.")],
            self._create_script,
        ))
        self.register(Tool(
            "ImportAsset",
            "Copy a file into the project's assets folder.",
            [param("source", "string", "Absolute path to the source file."),
             param("destination", "string", "Path relative to assets/.")],
            self._import_asset,
        ))
        self.register(Tool(
            "SaveScene",
            "Save the active scene to disk, overwriting the existing file.",
            [],
            self._save_scene,
        ))
        self.register(Tool(
            "LoadScene",
            "Load a scene by name, discarding unsaved changes.",
            [param("name", "string", "Scene name, without the .scene extension.")],
            self._load_scene,
        ))
        self.register(Tool(
            "RunProject",
            "Start play mode.",
            [],
            self._run_project,
        ))
        self.register(Tool(
            "BuildGame",
            "Export the project as a standalone executable a player can run "
            "without the editor. Only produces an executable for the OS the "
            "editor is currently running on -- it cannot cross-build.",
            [],
            self._build_game,
        ))
        self.register(Tool(
            "Undo", "Undo the most recent change.", [],
            lambda: self.executor.undo(),
        ))
        self.register(Tool(
            "Redo", "Redo the most recently undone change.", [],
            lambda: self.executor.redo(),
        ))

    # --- Handlers needing the Application ----------------------------------------

    def _create_script(self, path: str, content: str) -> CommandResult:
        """Write a script file into the project's scripts folder.

        The path is confined to `scripts/`: an agent must not be able to
        write outside the project, whether by accident or via a crafted
        `../../` path.
        """
        if self.context is None:
            return CommandResult.fail("No project context available")

        scripts_root = (self.context.project_root / "scripts").resolve()
        target = (scripts_root / path).resolve()
        if not target.is_relative_to(scripts_root):
            return CommandResult.fail("Script path must stay inside the scripts folder")
        if target.suffix != ".py":
            return CommandResult.fail("Scripts must be .py files")

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

        # Load it immediately so the new component is usable right away,
        # and so a syntax error is reported now rather than silently later.
        #
        # Routed through ScriptManager.reload_changed() rather than
        # self.application.scripts.loader.load_file() directly: the
        # loader has no event bus, so calling it directly would leave an
        # open editor's Project panel showing a stale file list until
        # something else happened to trigger a refresh. reload_changed()
        # picks up this new file (never-tracked modification time reads
        # as "changed") and emits "scripts_reloaded" -- the same event
        # the editor's own New Script menu action now relies on for the
        # same reason, so an agent's CreateScript call and a human's New
        # Script both refresh the same way.
        if self.application is not None:
            scene = self.executor.scene
            report = self.application.scripts.reload_changed(scene)
            if report.load_result.errors:
                return CommandResult.ok(
                    f"Wrote '{path}' but it failed to load",
                    path=path,
                    errors=[str(error) for error in report.load_result.errors],
                )
            return CommandResult.ok(
                f"Created and loaded '{path}'",
                path=path,
                components=report.load_result.registered_components,
            )
        return CommandResult.ok(f"Created '{path}'", path=path)

    def _import_asset(self, source: str, destination: str) -> CommandResult:
        import shutil

        if self.context is None:
            return CommandResult.fail("No project context available")

        source_path = Path(source).expanduser()
        if not source_path.is_file():
            return CommandResult.fail(f"No file at '{source}'")

        assets_root = (self.context.project_root / "assets").resolve()
        target = (assets_root / destination).resolve()
        if not target.is_relative_to(assets_root):
            return CommandResult.fail("Destination must stay inside the assets folder")

        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, target)
        relative = str(target.relative_to(self.context.project_root)).replace("\\", "/")

        if self.application is not None:
            # Lets an open editor's Project panel pick up the new asset
            # the same way it picks up new scripts and prefabs -- see the
            # matching comment in _create_script.
            self.application.events.emit("assets_changed", relative)
        return CommandResult.ok(f"Imported to '{relative}'", path=relative)

    def _save_scene(self) -> CommandResult:
        if self.application is None:
            return CommandResult.fail("No application available")
        try:
            saved = self.application.scenes.save_active_scene()
        except ValueError as exc:
            return CommandResult.fail(str(exc))
        return CommandResult.ok(f"Saved '{saved.name}'", path=str(saved))

    def _load_scene(self, name: str) -> CommandResult:
        if self.application is None:
            return CommandResult.fail("No application available")
        try:
            scene = self.application.scenes.load_scene_by_name(name)
        except (FileNotFoundError, ValueError) as exc:
            return CommandResult.fail(str(exc))
        self.executor.set_scene(scene)
        return CommandResult.ok(f"Loaded '{name}'", object_count=scene.object_count)

    def _run_project(self) -> CommandResult:
        if self.application is None:
            return CommandResult.fail("No application available")
        self.application.events.emit("ai_run_requested")
        return CommandResult.ok("Play mode requested")

    def _build_game(self) -> CommandResult:
        from engine.ai_integration.build_tool_handler import handle_build_game

        return handle_build_game(self.application)

    def _prefabs_directory(self) -> Path:
        root = self.context.project_root if self.context else Path(".")
        return Path(root) / "prefabs"

    def _create_prefab(self, object: str, name: Optional[str] = None) -> CommandResult:
        return self.executor.create_prefab(
            object, self._prefabs_directory(), name, Actor.AI
        )

    def _instantiate_prefab(self, name: str, parent: Optional[str] = None) -> CommandResult:
        prefab_path = self._prefabs_directory() / f"{name}.prefab"
        return self.executor.instantiate_prefab(prefab_path, parent, Actor.AI)

    def __repr__(self) -> str:
        return f"<CommandRegistry {len(self._tools)} tools>"
