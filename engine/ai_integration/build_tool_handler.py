"""BuildGame handler: wires `build_player` into the AI Integration Layer.

Kept in its own tiny module rather than inline in `command_registry.py`
because it needs the current `Application`'s project root and settings --
same reasoning as `_save_scene`/`_load_scene`, which live directly on
`CommandRegistry` since they need `self.application` too. This one is
split out purely because the docstring explaining the DESTRUCTIVE
classification and same-OS limitation is long enough to deserve its own
home rather than crowding the tool registration list.
"""

from __future__ import annotations

from engine.ai_integration.command_executor import CommandResult
from engine.packaging.build_player import build_player


def handle_build_game(application) -> CommandResult:
    """Export the current project as a standalone executable.

    Classified DESTRUCTIVE in `PermissionManager` (see
    `DEFAULT_TOOL_LEVELS`) -- not because it can damage the *project* (it
    only reads project files and writes to a separate `builds/` folder),
    but because a build takes real time and disk space, and an unattended
    agent looping on "build, tweak, build again" would be surprising
    without the user having asked for it each time.

    Same-OS limitation: like every packaging step in this engine, the
    output only runs on whatever OS the editor itself is currently running
    on -- an agent cannot produce a Windows .exe by running this tool from
    a Linux session, matching `packaging/README.md`.
    """
    if application is None:
        return CommandResult.fail("No application available")

    output_dir = application.project_root / "builds"
    result = build_player(application.project_root, output_dir)

    if not result.success:
        return CommandResult.fail(result.message)
    return CommandResult.ok(result.message, output_path=str(result.output_path))
