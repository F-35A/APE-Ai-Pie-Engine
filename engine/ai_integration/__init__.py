"""AI Integration Layer.

Exposes safe, permissioned, undoable tools over the same
`SceneCommandExecutor` the editor uses.
"""

from engine.ai_integration.command_executor import CommandResult, SceneCommandExecutor
from engine.ai_integration.command_registry import CommandRegistry, Tool, ToolParameter
from engine.ai_integration.history import Actor, HistoryEntry, HistoryLog
from engine.ai_integration.permissions import (
    PermissionLevel,
    PermissionManager,
    PermissionMode,
    PermissionRequest,
)
from engine.ai_integration.project_context import ProjectContextProvider

__all__ = [
    "Actor",
    "CommandRegistry",
    "CommandResult",
    "HistoryEntry",
    "HistoryLog",
    "PermissionLevel",
    "PermissionManager",
    "PermissionMode",
    "PermissionRequest",
    "ProjectContextProvider",
    "SceneCommandExecutor",
    "Tool",
    "ToolParameter",
]
