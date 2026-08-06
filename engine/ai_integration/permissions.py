"""Permission control for AI actions.

The approved requirement: *"AI actions that can damage projects should
require user confirmation."* This module decides which actions those are.

Three tiers
-----------
- **SAFE** — read-only queries and additive changes that undo cleanly.
  Auto-approved, because prompting for every `CreateObject` would train
  the user to click Approve without reading, which defeats the point.
- **CONFIRM** — changes to state the user may have hand-tuned: setting a
  property, removing a component, overwriting a script.
- **DESTRUCTIVE** — deleting objects, saving over a scene file, replacing
  an asset, running the project. Always confirmed, and never auto-approved
  even in permissive modes.

Why tiers rather than a single on/off switch: an agent that must ask before
reading the scene is useless, and one that can delete a scene silently is
dangerous. The interesting cases are all in between.

The gate is advisory to the *caller*, not enforced by hiding capability:
`SceneCommandExecutor` still validates everything itself. This layer decides
whether a human is asked first.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional

logger = logging.getLogger("ape.ai")


class PermissionLevel(str, Enum):
    """How much scrutiny an action needs."""

    SAFE = "safe"
    CONFIRM = "confirm"
    DESTRUCTIVE = "destructive"


class PermissionMode(str, Enum):
    """How the gate treats actions that need confirmation."""

    #: Ask the user for CONFIRM and DESTRUCTIVE actions. The default.
    ASK = "ask"
    #: Auto-approve CONFIRM, still ask for DESTRUCTIVE. For users who want
    #: an agent to iterate quickly without losing the last line of defence.
    TRUSTED = "trusted"
    #: Approve nothing that isn't SAFE. Lets a user hand an agent read
    #: access without granting any write access at all.
    READ_ONLY = "read_only"


#: Default classification for the exposed tools. Tools not listed here are
#: treated as CONFIRM: an unknown action is not assumed to be harmless.
DEFAULT_TOOL_LEVELS: dict[str, PermissionLevel] = {
    # Read-only
    "GetProjectContext": PermissionLevel.SAFE,
    "GetSceneTree": PermissionLevel.SAFE,
    "GetProperties": PermissionLevel.SAFE,
    "ListComponents": PermissionLevel.SAFE,
    "ListScenes": PermissionLevel.SAFE,
    # Additive and cleanly reversible
    "CreateObject": PermissionLevel.SAFE,
    "AddComponent": PermissionLevel.SAFE,
    "InstantiatePrefab": PermissionLevel.SAFE,
    # Alters existing, possibly hand-tuned state
    "SetProperty": PermissionLevel.CONFIRM,
    "RemoveComponent": PermissionLevel.CONFIRM,
    "RenameObject": PermissionLevel.CONFIRM,
    "SetParent": PermissionLevel.CONFIRM,
    "SetActive": PermissionLevel.CONFIRM,
    "CreateScript": PermissionLevel.CONFIRM,
    "CreatePrefab": PermissionLevel.CONFIRM,
    "LoadScene": PermissionLevel.CONFIRM,
    "Undo": PermissionLevel.CONFIRM,
    "Redo": PermissionLevel.CONFIRM,
    # Irreversible or executes code
    "DeleteObject": PermissionLevel.DESTRUCTIVE,
    "SaveScene": PermissionLevel.DESTRUCTIVE,
    "ImportAsset": PermissionLevel.DESTRUCTIVE,
    "RunProject": PermissionLevel.DESTRUCTIVE,
    "BuildGame": PermissionLevel.DESTRUCTIVE,
}


@dataclass
class PermissionRequest:
    """A pending action awaiting a decision.

    Attributes:
        tool: Tool name, e.g. "DeleteObject".
        level: How dangerous it is.
        arguments: The arguments the agent supplied.
        summary: One-line plain-language description shown to the user.
            Written for someone who does not know the tool names -- the
            confirmation dialog is the last point at which a mistake can
            be caught, so it has to be readable.
    """

    tool: str
    level: PermissionLevel
    arguments: dict[str, Any] = field(default_factory=dict)
    summary: str = ""

    def __str__(self) -> str:
        return self.summary or f"{self.tool}({self.arguments})"


#: Signature of a confirmation callback. Returns True to allow.
ConfirmHandler = Callable[[PermissionRequest], bool]


class PermissionManager:
    """Decides whether an AI action may proceed.

    Args:
        mode: How to treat non-SAFE actions.
        confirm_handler: Called for actions needing confirmation. The
            editor supplies one that opens a dialog. If None, such actions
            are **denied** rather than allowed -- failing closed, because
            an unattended agent must not be able to delete a scene simply
            because nobody was watching.
    """

    def __init__(
        self,
        mode: PermissionMode = PermissionMode.ASK,
        confirm_handler: Optional[ConfirmHandler] = None,
    ) -> None:
        self.mode = mode
        self.confirm_handler = confirm_handler
        self.levels = dict(DEFAULT_TOOL_LEVELS)
        #: Every decision made, for the Console and for review.
        self.decisions: list[tuple[PermissionRequest, bool]] = []

    def level_for(self, tool: str) -> PermissionLevel:
        """Classification for a tool, defaulting to CONFIRM if unknown."""
        return self.levels.get(tool, PermissionLevel.CONFIRM)

    def set_level(self, tool: str, level: PermissionLevel) -> None:
        """Override a tool's classification."""
        self.levels[tool] = level

    def check(self, request: PermissionRequest) -> bool:
        """Decide whether `request` may proceed, asking the user if needed."""
        allowed = self._decide(request)
        self.decisions.append((request, allowed))
        logger.info(
            "Permission %s for %s (%s)",
            "granted" if allowed else "denied",
            request.tool,
            request.level.value,
        )
        return allowed

    def _decide(self, request: PermissionRequest) -> bool:
        if request.level is PermissionLevel.SAFE:
            return self.mode is not PermissionMode.READ_ONLY or self._is_query(request)

        if self.mode is PermissionMode.READ_ONLY:
            return False

        if (
            self.mode is PermissionMode.TRUSTED
            and request.level is PermissionLevel.CONFIRM
        ):
            return True

        # DESTRUCTIVE always reaches here, and so does CONFIRM in ASK mode.
        if self.confirm_handler is None:
            return False  # fail closed
        return bool(self.confirm_handler(request))

    @staticmethod
    def _is_query(request: PermissionRequest) -> bool:
        """Whether a SAFE tool is purely a read, allowed in READ_ONLY mode."""
        return request.tool.startswith(("Get", "List"))

    def denied_count(self) -> int:
        """How many requests were refused."""
        return sum(1 for _, allowed in self.decisions if not allowed)

    def __repr__(self) -> str:
        return f"<PermissionManager mode={self.mode.value}>"
