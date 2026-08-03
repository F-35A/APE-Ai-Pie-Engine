"""Stdio MCP server: run the engine as an MCP tool provider.

    python -m engine.ai_integration.protocol.stdio_server ~/MyGame

Speaks newline-delimited JSON-RPC over stdin/stdout, the transport MCP
clients expect for local servers. This is the thing you point Claude
Desktop (or any MCP client) at.

Two details that matter for stdio transports:

- **Logs go to stderr, never stdout.** stdout is the protocol channel; a
  stray print there corrupts the stream and the client disconnects with a
  parse error that looks nothing like its actual cause.
- **Permissions default to ASK with no handler**, which fails closed. A
  server running headless has no user to prompt, so destructive tools are
  refused rather than silently allowed. `--trusted` relaxes this for
  CONFIRM-level actions only; nothing makes DeleteObject automatic.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

# Must be set before pygame is imported anywhere: pygame prints a support
# banner to stdout on import, and on a stdio transport stdout *is* the
# protocol stream. The client would receive that banner as its first
# message and disconnect with a JSON parse error that gives no hint of the
# real cause. This single line is load-bearing.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from engine.ai_integration.command_executor import SceneCommandExecutor
from engine.ai_integration.command_registry import CommandRegistry
from engine.ai_integration.permissions import PermissionManager, PermissionMode
from engine.ai_integration.project_context import ProjectContextProvider
from engine.ai_integration.protocol.mcp_adapter import MCPAdapter

logger = logging.getLogger("ape.ai")


def build_adapter(project_root: Path, mode: PermissionMode) -> MCPAdapter:
    """Wire up an engine instance and expose it over MCP."""
    import engine.components  # noqa: F401 -- registers built-in components
    from engine.core.application import Application

    application = Application(project_root, headless=True)
    application.scripts.load_all()

    scenes = application.scenes.list_available_scenes()
    if scenes:
        application.scenes.load_scene_by_name(scenes[0])
    else:
        application.scenes.create_scene("Untitled")

    executor = SceneCommandExecutor(
        scene=application.scenes.active_scene,
        registry=application.scripts.registry,
        events=application.events,
    )
    context = ProjectContextProvider(
        application.project_root, application.config, application.scripts.registry
    )
    registry = CommandRegistry(
        executor, context, PermissionManager(mode), application
    )
    return MCPAdapter(registry)


def serve(adapter: MCPAdapter) -> int:
    """Read JSON-RPC lines from stdin and write responses to stdout."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        response = adapter.handle_raw(line)
        if response is not None:
            sys.stdout.write(response + "\n")
            sys.stdout.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ape-mcp", description="Serve an AI Pie Engine project over MCP"
    )
    parser.add_argument("project", help="Path to the project folder")
    parser.add_argument(
        "--trusted",
        action="store_true",
        help="Auto-approve reversible edits. Destructive actions are still refused.",
    )
    args = parser.parse_args(argv)

    # stderr only: stdout belongs to the protocol.
    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="[%(name)s] %(message)s")

    mode = PermissionMode.TRUSTED if args.trusted else PermissionMode.ASK
    adapter = build_adapter(Path(args.project), mode)
    logger.info("Serving %d tools over stdio", len(adapter.registry.tool_names()))
    return serve(adapter)


if __name__ == "__main__":
    raise SystemExit(main())
