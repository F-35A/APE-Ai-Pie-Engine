"""Undo/redo stack and audit log shared by the editor and the AI layer.

Every mutation that goes through `SceneCommandExecutor` lands here as a
`HistoryEntry` carrying an *actor* tag. That tag is what makes "what did
the AI just do to my project?" an answerable question, and it means an AI
action can be undone exactly like a manual edit -- no separate mechanism,
no special case.

Undo works by storing a closure that reverses the change, rather than
snapshotting the whole scene. Snapshots are simpler but cost memory
proportional to scene size on every keystroke in the Inspector, which is
exactly the operation that must stay cheap.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional

#: Undo depth. Deep enough to feel unlimited in practice, bounded so a long
#: editing session cannot grow without limit.
MAX_HISTORY_ENTRIES: int = 200


class Actor(str, Enum):
    """Who performed a change."""

    HUMAN = "human"
    AI = "ai"
    SYSTEM = "system"


@dataclass
class HistoryEntry:
    """One reversible change.

    Attributes:
        description: Human-readable summary shown in the Console and in
            the Edit > Undo menu item, e.g. "Add Rigidbody2D to Player".
        undo: Callable that reverses the change.
        redo: Callable that re-applies it.
        actor: Who made the change.
        timestamp: Unix time the change was recorded.
    """

    description: str
    undo: Callable[[], None]
    redo: Callable[[], None]
    actor: Actor = Actor.HUMAN
    timestamp: float = field(default_factory=time.time)

    def __str__(self) -> str:
        return f"[{self.actor.value}] {self.description}"


class HistoryLog:
    """An undo/redo stack that also serves as an audit trail."""

    def __init__(self, max_entries: int = MAX_HISTORY_ENTRIES) -> None:
        self.max_entries = max_entries
        self._undo_stack: list[HistoryEntry] = []
        self._redo_stack: list[HistoryEntry] = []
        #: Everything ever recorded, including entries dropped from the
        #: undo stack. This is the audit trail, kept separate so trimming
        #: undo depth never erases the record of what happened.
        self._audit: list[HistoryEntry] = []

    def record(self, entry: HistoryEntry) -> HistoryEntry:
        """Add a change to the stack.

        Recording a new change clears the redo stack, matching how every
        editor behaves: branching off an undone state discards the branch.
        """
        self._undo_stack.append(entry)
        self._audit.append(entry)
        self._redo_stack.clear()
        while len(self._undo_stack) > self.max_entries:
            self._undo_stack.pop(0)
        return entry

    def undo(self) -> Optional[HistoryEntry]:
        """Reverse the most recent change. Returns it, or None if empty."""
        if not self._undo_stack:
            return None
        entry = self._undo_stack.pop()
        entry.undo()
        self._redo_stack.append(entry)
        return entry

    def redo(self) -> Optional[HistoryEntry]:
        """Re-apply the most recently undone change."""
        if not self._redo_stack:
            return None
        entry = self._redo_stack.pop()
        entry.redo()
        self._undo_stack.append(entry)
        return entry

    @property
    def can_undo(self) -> bool:
        """Whether there is anything to undo."""
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        """Whether there is anything to redo."""
        return bool(self._redo_stack)

    def peek_undo(self) -> Optional[HistoryEntry]:
        """The change that would be undone next, without undoing it."""
        return self._undo_stack[-1] if self._undo_stack else None

    def peek_redo(self) -> Optional[HistoryEntry]:
        """The change that would be redone next."""
        return self._redo_stack[-1] if self._redo_stack else None

    def entries_by(self, actor: Actor) -> list[HistoryEntry]:
        """Every recorded change made by a given actor.

        This is what answers "show me everything the AI changed".
        """
        return [entry for entry in self._audit if entry.actor is actor]

    @property
    def audit_trail(self) -> list[HistoryEntry]:
        """Every change ever recorded, oldest first."""
        return list(self._audit)

    def clear(self) -> None:
        """Drop undo/redo state, e.g. when a different scene is loaded.

        The audit trail is deliberately preserved: what the AI did to the
        previous scene is still worth being able to review.
        """
        self._undo_stack.clear()
        self._redo_stack.clear()

    def __repr__(self) -> str:
        return (
            f"<HistoryLog undo={len(self._undo_stack)} "
            f"redo={len(self._redo_stack)} audited={len(self._audit)}>"
        )
