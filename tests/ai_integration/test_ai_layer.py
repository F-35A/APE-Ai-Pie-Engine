"""Tests for the AI Integration Layer."""

import json
from pathlib import Path

import pytest

import engine.components  # noqa: F401 -- registers built-ins
from engine.ai_integration.command_executor import CommandResult, SceneCommandExecutor
from engine.ai_integration.command_registry import CommandRegistry
from engine.ai_integration.history import Actor
from engine.ai_integration.permissions import (
    PermissionLevel,
    PermissionManager,
    PermissionMode,
    PermissionRequest,
)
from engine.ai_integration.project_context import ProjectContextProvider
from engine.ai_integration.protocol import MCPAdapter
from engine.components.registry import component_registry
from engine.scene.scene import Scene


@pytest.fixture
def registry(tmp_path):
    for folder in ("scenes", "assets", "scripts"):
        (tmp_path / folder).mkdir()
    from engine.project.project_config import ProjectConfig

    ProjectConfig(project_name="TestGame").save(tmp_path)

    executor = SceneCommandExecutor(Scene("Level1"), registry=component_registry)
    context = ProjectContextProvider(tmp_path, registry=component_registry)
    permissions = PermissionManager(PermissionMode.TRUSTED, confirm_handler=lambda r: True)
    return CommandRegistry(executor, context, permissions)


# --- Permissions -------------------------------------------------------------


def test_destructive_actions_are_denied_without_a_handler() -> None:
    """An unattended agent must not be able to delete anything."""
    manager = PermissionManager(PermissionMode.ASK, confirm_handler=None)

    request = PermissionRequest("DeleteObject", PermissionLevel.DESTRUCTIVE)
    assert manager.check(request) is False


def test_safe_actions_need_no_handler() -> None:
    manager = PermissionManager(PermissionMode.ASK, confirm_handler=None)
    assert manager.check(PermissionRequest("CreateObject", PermissionLevel.SAFE)) is True


def test_trusted_mode_still_confirms_destructive_actions() -> None:
    """Trusting an agent to iterate is not trusting it to delete."""
    asked = []
    manager = PermissionManager(
        PermissionMode.TRUSTED, confirm_handler=lambda r: asked.append(r) or False
    )

    assert manager.check(PermissionRequest("SetProperty", PermissionLevel.CONFIRM)) is True
    assert asked == []

    assert manager.check(
        PermissionRequest("DeleteObject", PermissionLevel.DESTRUCTIVE)
    ) is False
    assert len(asked) == 1


def test_read_only_mode_blocks_all_writes() -> None:
    manager = PermissionManager(PermissionMode.READ_ONLY, confirm_handler=lambda r: True)

    assert manager.check(PermissionRequest("GetSceneTree", PermissionLevel.SAFE)) is True
    assert manager.check(PermissionRequest("CreateObject", PermissionLevel.SAFE)) is False
    assert manager.check(
        PermissionRequest("DeleteObject", PermissionLevel.DESTRUCTIVE)
    ) is False


def test_unknown_tools_default_to_confirm() -> None:
    """An unrecognized action is not assumed to be harmless."""
    manager = PermissionManager()
    assert manager.level_for("SomeFutureTool") is PermissionLevel.CONFIRM


def test_denied_call_makes_no_change(registry) -> None:
    registry.permissions.mode = PermissionMode.READ_ONLY

    result = registry.call("CreateObject", {"name": "Player"})

    assert result.success is False
    assert registry.executor.scene.find("Player") is None


def test_confirmation_summary_is_human_readable(registry) -> None:
    """The dialog is the last chance to catch a mistake, so it must read well."""
    seen = []
    registry.permissions.mode = PermissionMode.ASK
    registry.permissions.confirm_handler = lambda r: seen.append(r.summary) or True

    registry.call("DeleteObject", {"object": "Player"})

    assert "Delete 'Player'" in seen[0]
    assert "DeleteObject" not in seen[0]  # no raw tool names


# --- Tool dispatch -----------------------------------------------------------


def test_all_specified_tools_exist(registry) -> None:
    """The tool surface named in the design brief."""
    required = {
        "CreateObject", "DeleteObject", "AddComponent", "RemoveComponent",
        "SetProperty", "CreateScript", "ImportAsset", "SaveScene",
        "LoadScene", "RunProject",
    }
    assert required.issubset(set(registry.tool_names()))


def test_unknown_tool_lists_available_ones(registry) -> None:
    result = registry.call("Nonsense")

    assert result.success is False
    assert "CreateObject" in result.message


def test_missing_argument_is_reported_precisely(registry) -> None:
    """An agent needs an actionable message, not a TypeError."""
    result = registry.call("AddComponent", {"object": "Player"})

    assert result.success is False
    assert "component" in result.message


def test_unexpected_argument_is_rejected(registry) -> None:
    result = registry.call("CreateObject", {"name": "P", "colour": "red"})

    assert result.success is False
    assert "colour" in result.message


def test_create_and_configure_an_object(registry) -> None:
    assert registry.call("CreateObject", {"name": "Player"}).success
    assert registry.call(
        "AddComponent", {"object": "Player", "component": "Rigidbody2D"}
    ).success
    assert registry.call(
        "SetProperty",
        {"object": "Player", "component": "Rigidbody2D", "property": "mass", "value": "5"},
    ).success

    properties = registry.call(
        "GetProperties", {"object": "Player", "component": "Rigidbody2D"}
    )
    assert properties.data["properties"]["mass"] == "5.0"


def test_ai_changes_are_tagged_and_undoable(registry) -> None:
    registry.call("CreateObject", {"name": "Player"})

    ai_entries = registry.executor.history.entries_by(Actor.AI)
    assert len(ai_entries) == 1

    registry.executor.undo()
    assert registry.executor.scene.find("Player") is None


def test_handler_exceptions_become_results(registry) -> None:
    """A broken tool must not crash the editor hosting it."""

    def explode() -> None:
        raise RuntimeError("boom")

    registry.get("ListScenes").handler = explode
    result = registry.call("ListScenes")

    assert result.success is False
    assert "boom" in result.message


# --- Guarded file tools ------------------------------------------------------


def test_create_script_writes_into_scripts_folder(registry, tmp_path) -> None:
    result = registry.call("CreateScript", {
        "path": "Patrol.py",
        "content": "from engine.components.component import Component\n\nclass Patrol(Component):\n    pass\n",
    })

    assert result.success is True
    assert (tmp_path / "scripts" / "Patrol.py").is_file()


def test_create_script_cannot_escape_the_project(registry, tmp_path) -> None:
    """A crafted path must not let an agent write outside the project."""
    result = registry.call("CreateScript", {
        "path": "../../../evil.py", "content": "print('pwned')",
    })

    assert result.success is False
    assert not (tmp_path.parent.parent / "evil.py").exists()


def test_create_script_rejects_non_python(registry) -> None:
    assert registry.call(
        "CreateScript", {"path": "notes.txt", "content": "hi"}
    ).success is False


def test_import_asset_cannot_escape_the_project(registry, tmp_path) -> None:
    source = tmp_path / "source.png"
    source.write_bytes(b"fake")

    result = registry.call(
        "ImportAsset", {"source": str(source), "destination": "../../escaped.png"}
    )

    assert result.success is False


def test_import_asset_copies_into_assets(registry, tmp_path) -> None:
    source = tmp_path / "source.png"
    source.write_bytes(b"fake")

    result = registry.call(
        "ImportAsset", {"source": str(source), "destination": "sprites/hero.png"}
    )

    assert result.success is True
    assert (tmp_path / "assets" / "sprites" / "hero.png").is_file()
    assert result.data["path"] == "assets/sprites/hero.png"


def test_import_missing_source_fails_cleanly(registry) -> None:
    assert registry.call(
        "ImportAsset", {"source": "/nowhere/x.png", "destination": "x.png"}
    ).success is False


# --- Context -----------------------------------------------------------------


def test_context_reports_project_ape(registry, tmp_path) -> None:
    result = registry.call("GetProjectContext")

    assert result.success is True
    assert result.data["project"]["project_name"] == "TestGame"
    assert "physics" in result.data["project"]["systems"]


def test_component_catalogue_exposes_properties(registry) -> None:
    """An agent must learn property names rather than guessing them."""
    result = registry.call("ListComponents")

    catalogue = {entry["name"]: entry for entry in result.data["components"]}
    assert "mass" in catalogue["Rigidbody2D"]["properties"]


def test_scene_tree_includes_hierarchy(registry) -> None:
    registry.call("CreateObject", {"name": "Player"})
    registry.call("CreateObject", {"name": "Sword", "parent": "Player"})

    tree = registry.call("GetSceneTree").data

    assert tree["object_count"] == 2
    assert tree["objects"][0]["children"][0]["name"] == "Sword"


def test_missing_project_ape_does_not_crash(tmp_path) -> None:
    provider = ProjectContextProvider(tmp_path)
    assert "error" in provider.project_info()


# --- MCP adapter -------------------------------------------------------------


@pytest.fixture
def adapter(registry):
    return MCPAdapter(registry)


def test_initialize_handshake(adapter) -> None:
    response = adapter.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})

    assert response["result"]["serverInfo"]["name"] == "ai-pie-engine"
    assert "protocolVersion" in response["result"]


def test_tools_list_returns_schemas(adapter, registry) -> None:
    response = adapter.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})

    tools = response["result"]["tools"]
    assert len(tools) == len(registry.tool_names())
    assert all("inputSchema" in tool for tool in tools)


def test_tools_call_round_trip(adapter, registry) -> None:
    response = adapter.handle_message({
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "CreateObject", "arguments": {"name": "Player"}},
    })

    assert response["result"]["isError"] is False
    assert registry.executor.scene.find("Player") is not None


def test_failed_tool_is_not_a_protocol_error(adapter) -> None:
    """Tool failure is feedback for the agent, not a broken connection."""
    response = adapter.handle_message({
        "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": "DeleteObject", "arguments": {"object": "Ghost"}},
    })

    assert "error" not in response
    assert response["result"]["isError"] is True


def test_unknown_method(adapter) -> None:
    response = adapter.handle_message(
        {"jsonrpc": "2.0", "id": 5, "method": "resources/list"}
    )
    assert response["error"]["code"] == -32601


def test_notifications_get_no_response(adapter) -> None:
    assert adapter.handle_message(
        {"jsonrpc": "2.0", "method": "notifications/initialized"}
    ) is None


def test_malformed_json(adapter) -> None:
    response = json.loads(adapter.handle_raw("{not json"))
    assert response["error"]["code"] == -32700


def test_missing_method_field(adapter) -> None:
    response = adapter.handle_message({"jsonrpc": "2.0", "id": 6})
    assert response["error"]["code"] == -32600


# --- Stdio server ------------------------------------------------------------


def test_stdio_server_does_not_pollute_stdout(tmp_path) -> None:
    """Regression: stdout is the protocol stream on a stdio transport.

    pygame prints a support banner on import. Before this was suppressed,
    it became the client's first "message" and broke the session with a
    JSON parse error that pointed nowhere near the real cause.
    """
    import os
    import subprocess
    import sys

    from engine.project.project_config import ProjectConfig

    for folder in ("scenes", "assets", "scripts"):
        (tmp_path / folder).mkdir()
    ProjectConfig(project_name="StdioTest").save(tmp_path)

    environment = {
        **os.environ,
        "SDL_VIDEODRIVER": "dummy",
        "SDL_AUDIODRIVER": "dummy",
        "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
    }
    request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"})

    completed = subprocess.run(
        [sys.executable, "-m", "engine.ai_integration.protocol.stdio_server", str(tmp_path)],
        input=request + "\n",
        capture_output=True,
        text=True,
        env=environment,
        timeout=120,
    )

    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    assert lines, f"no response; stderr was: {completed.stderr[-400:]}"
    for line in lines:
        json.loads(line)  # every stdout line must be valid JSON-RPC

    assert json.loads(lines[0])["result"]["serverInfo"]["name"] == "ai-pie-engine"


def test_setproperty_schema_accepts_vectors() -> None:
    """The schema must not claim 'string' when it also takes [x, y]."""
    executor = SceneCommandExecutor(Scene("T"), registry=component_registry)
    registry = CommandRegistry(executor)

    value_schema = registry.get("SetProperty").to_schema()["inputSchema"]["properties"]["value"]

    assert "array" in value_schema["type"]
    assert "number" in value_schema["type"]


def test_vector_values_actually_apply(registry) -> None:
    registry.call("CreateObject", {"name": "Player"})
    result = registry.call("SetProperty", {
        "object": "Player", "component": "Transform",
        "property": "position", "value": [3, 4],
    })

    assert result.success is True
    assert registry.executor.scene.find("Player").transform.position.x == 3


# --- BuildGame ------------------------------------------------------------------


def test_build_game_tool_is_destructive_tier() -> None:
    from engine.ai_integration.permissions import PermissionLevel

    manager = PermissionManager()
    assert manager.level_for("BuildGame") is PermissionLevel.DESTRUCTIVE


def test_build_game_without_application_fails_cleanly() -> None:
    from engine.ai_integration.build_tool_handler import handle_build_game

    result = handle_build_game(None)
    assert result.success is False


def test_build_game_dispatches_to_handler(monkeypatch, registry) -> None:
    from engine.ai_integration import command_registry as module

    calls = []

    class FakeApp:
        project_root = "/fake/project"

    def fake_handler(application):
        calls.append(application)
        return CommandResult.ok("Built 'Fake'")

    monkeypatch.setattr(
        "engine.ai_integration.build_tool_handler.handle_build_game", fake_handler
    )
    registry.application = FakeApp()

    result = registry.call("BuildGame")

    assert result.success is True
    assert len(calls) == 1


# --- Prefabs (executor level) -------------------------------------------------


def test_create_prefab_writes_a_file(registry, tmp_path) -> None:
    executor = registry.executor
    executor.create_object("Enemy")
    result = executor.create_prefab("Enemy", tmp_path)

    assert result.success is True
    assert (tmp_path / "Enemy.prefab").is_file()


def test_create_prefab_missing_object_fails_cleanly(registry, tmp_path) -> None:
    result = registry.executor.create_prefab("Ghost", tmp_path)
    assert result.success is False


def test_create_prefab_custom_name(registry, tmp_path) -> None:
    executor = registry.executor
    executor.create_object("Enemy")
    result = executor.create_prefab("Enemy", tmp_path, name="BossVariant")

    assert (tmp_path / "BossVariant.prefab").is_file()


def test_create_prefab_records_no_undo_entry(registry, tmp_path) -> None:
    """Saving a prefab doesn't touch the scene, so there's nothing to undo."""
    executor = registry.executor
    executor.create_object("Enemy")
    before = len(executor.history.audit_trail)

    executor.create_prefab("Enemy", tmp_path)

    assert len(executor.history.audit_trail) == before


def test_instantiate_prefab_adds_to_scene(registry, tmp_path) -> None:
    executor = registry.executor
    executor.create_object("Enemy")
    executor.create_prefab("Enemy", tmp_path)

    result = executor.instantiate_prefab(tmp_path / "Enemy.prefab")

    assert result.success is True
    assert executor.scene.object_count == 2


def test_instantiate_prefab_missing_file_fails_cleanly(registry, tmp_path) -> None:
    result = registry.executor.instantiate_prefab(tmp_path / "ghost.prefab")
    assert result.success is False


def test_instantiate_prefab_is_undoable(registry, tmp_path) -> None:
    executor = registry.executor
    executor.create_object("Enemy")
    executor.create_prefab("Enemy", tmp_path)
    executor.instantiate_prefab(tmp_path / "Enemy.prefab")
    assert executor.scene.object_count == 2

    executor.undo()
    assert executor.scene.object_count == 1

    executor.redo()
    assert executor.scene.object_count == 2


def test_instantiate_prefab_under_parent(registry, tmp_path) -> None:
    executor = registry.executor
    executor.create_object("Parent")
    executor.create_object("Enemy")
    executor.create_prefab("Enemy", tmp_path)

    executor.instantiate_prefab(tmp_path / "Enemy.prefab", parent="Parent")

    parent = executor.scene.find("Parent")
    assert len(parent.children) == 1


# --- Prefabs (AI tool level) ---------------------------------------------------


def test_create_prefab_tool_is_confirm_tier() -> None:
    from engine.ai_integration.permissions import PermissionLevel

    manager = PermissionManager()
    assert manager.level_for("CreatePrefab") is PermissionLevel.CONFIRM


def test_instantiate_prefab_tool_is_safe_tier() -> None:
    """Additive and cleanly undoable -- same tier as CreateObject."""
    from engine.ai_integration.permissions import PermissionLevel

    manager = PermissionManager()
    assert manager.level_for("InstantiatePrefab") is PermissionLevel.SAFE


def test_prefab_tools_round_trip(registry, tmp_path) -> None:
    registry.call("CreateObject", {"name": "Enemy"})
    save_result = registry.call("CreatePrefab", {"object": "Enemy"})
    assert save_result.success is True

    instantiate_result = registry.call("InstantiatePrefab", {"name": "Enemy"})
    assert instantiate_result.success is True
    assert registry.executor.scene.object_count == 2


def test_instantiate_unknown_prefab_fails_cleanly(registry) -> None:
    result = registry.call("InstantiatePrefab", {"name": "NoSuchPrefab"})
    assert result.success is False


# --- Auto-refresh events (scripts/prefabs/assets) --------------------------------


def test_create_script_emits_scripts_reloaded_when_application_present(tmp_path) -> None:
    """CreateScript must notify an open editor the same way a human's New
    Script menu action does, so the Project panel doesn't go stale.
    """
    from engine.core.application import Application
    from engine.project.project_config import ProjectConfig

    for folder in ("scenes", "assets", "scripts"):
        (tmp_path / folder).mkdir()
    ProjectConfig(project_name="T").save(tmp_path)

    app = Application(tmp_path, headless=True)
    executor = SceneCommandExecutor(app.scenes.create_scene("T"), registry=component_registry)
    context = ProjectContextProvider(tmp_path, registry=component_registry)
    registry = CommandRegistry(
        executor, context, PermissionManager(PermissionMode.TRUSTED), app
    )

    received = []
    app.events.subscribe("scripts_reloaded", lambda report: received.append(report))

    result = registry.call("CreateScript", {
        "path": "Foo.py",
        "content": "from engine.components.component import Component\n\nclass Foo(Component):\n    pass\n",
    })

    assert result.success is True
    assert len(received) == 1
    app.shutdown()


def test_import_asset_emits_assets_changed_when_application_present(tmp_path) -> None:
    from engine.core.application import Application
    from engine.project.project_config import ProjectConfig

    for folder in ("scenes", "assets", "scripts"):
        (tmp_path / folder).mkdir()
    ProjectConfig(project_name="T").save(tmp_path)

    app = Application(tmp_path, headless=True)
    executor = SceneCommandExecutor(app.scenes.create_scene("T"), registry=component_registry)
    context = ProjectContextProvider(tmp_path, registry=component_registry)
    registry = CommandRegistry(
        executor, context,
        PermissionManager(PermissionMode.TRUSTED, confirm_handler=lambda r: True),
        app,
    )

    source = tmp_path / "source.png"
    source.write_bytes(b"fake")

    received = []
    app.events.subscribe("assets_changed", lambda path: received.append(path))

    result = registry.call("ImportAsset", {"source": str(source), "destination": "hero.png"})

    assert result.success is True
    assert received == ["assets/hero.png"]
    app.shutdown()
