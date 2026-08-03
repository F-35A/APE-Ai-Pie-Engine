"""Transform component: position, rotation, and scale in 2D space.

Every `GameObject` has exactly one `Transform`, and it cannot be removed.

Local vs. world space
---------------------
`position`, `rotation`, and `scale` are always **local** -- relative to the
parent GameObject. `world_position`, `world_rotation`, and `world_scale` are
computed by walking up the parent chain and composing transforms in the
standard order: scale, then rotate, then translate.

    child.world_position =
        parent.world_position
        + (child.position * parent.world_scale).rotated(parent.world_rotation)

Architecture note -- where parenting lives
------------------------------------------
Unity stores the parent/child relationship on Transform itself
(`transform.parent`). AI Pie Engine stores it on `GameObject` instead, and
`Transform` reads `self.game_object.parent` to do its math.

Rationale: beginners consistently trip over "why do I re-parent a
*Transform* to move an *object*?" Keeping the hierarchy on GameObject means
one concept ("objects contain objects") instead of two. Experienced Unity
users lose nothing -- `transform.parent` is still exposed below as a
read-only convenience property that forwards to the GameObject, so muscle
memory still works. There is exactly one source of truth, so the two views
can never disagree.
"""

from __future__ import annotations

from typing import Any, Optional

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.math.vector2 import Vector2


@component_registry.register
class Transform(Component):
    """Position, rotation, and scale of a GameObject, relative to its parent.

    Attributes:
        position: Local position relative to the parent (or world position
            if the GameObject has no parent).
        rotation: Local rotation in degrees, counter-clockwise.
        scale: Local scale, per-axis. Defaults to (1, 1).
    """

    serialized_fields = ("position", "rotation", "scale")

    def __init__(
        self,
        position: Vector2 | None = None,
        rotation: float = 0.0,
        scale: Vector2 | None = None,
    ) -> None:
        super().__init__()
        self.position: Vector2 = position if position is not None else Vector2.zero()
        self.rotation: float = rotation
        self.scale: Vector2 = scale if scale is not None else Vector2.one()

    # --- Parent access (forwards to GameObject; see module docstring) ----

    @property
    def parent(self) -> Optional["Transform"]:
        """The parent GameObject's Transform, or None if this is a root object."""
        if self.game_object is None or self.game_object.parent is None:
            return None
        return self.game_object.parent.transform

    # --- World-space queries ---------------------------------------------

    @property
    def world_position(self) -> Vector2:
        """This Transform's position in world space."""
        parent = self.parent
        if parent is None:
            return self.position
        return parent.world_position + (self.position * parent.world_scale).rotated(
            parent.world_rotation
        )

    @property
    def world_rotation(self) -> float:
        """This Transform's rotation in world space, in degrees."""
        parent = self.parent
        if parent is None:
            return self.rotation
        return parent.world_rotation + self.rotation

    @property
    def world_scale(self) -> Vector2:
        """This Transform's scale in world space (component-wise product up the chain)."""
        parent = self.parent
        if parent is None:
            return self.scale
        return self.scale * parent.world_scale

    def set_world_position(self, world_position: Vector2) -> None:
        """Move this Transform so its world position equals `world_position`.

        Converts back into parent-local space, so calling this on a child
        object produces the expected on-screen result regardless of how the
        parent is positioned, rotated, or scaled.
        """
        parent = self.parent
        if parent is None:
            self.position = world_position
            return
        offset = world_position - parent.world_position
        unrotated = offset.rotated(-parent.world_rotation)
        parent_scale = parent.world_scale
        self.position = Vector2(
            unrotated.x / parent_scale.x if parent_scale.x != 0 else 0.0,
            unrotated.y / parent_scale.y if parent_scale.y != 0 else 0.0,
        )

    # --- Convenience helpers ---------------------------------------------

    def translate(self, offset: Vector2) -> None:
        """Move by `offset` in local space."""
        self.position = self.position + offset

    def rotate(self, degrees: float) -> None:
        """Rotate counter-clockwise by `degrees`."""
        self.rotation += degrees

    @property
    def right(self) -> Vector2:
        """This Transform's local +X axis, in world space."""
        return Vector2.right().rotated(self.world_rotation)

    @property
    def up(self) -> Vector2:
        """This Transform's local +Y axis, in world space."""
        return Vector2.up().rotated(self.world_rotation)

    def __repr__(self) -> str:
        owner = self.game_object.name if self.game_object else "<detached>"
        return (
            f"<Transform on '{owner}' pos=({self.position.x:.2f}, "
            f"{self.position.y:.2f}) rot={self.rotation:.1f}>"
        )
