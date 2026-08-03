"""2D vector math.

Architecture note: this lives in its own top-level `engine/math/` package
rather than inside `core/` or `components/` because `Transform`, `physics`,
`rendering`, and `ui` all need it. Putting it in any one of those packages
would force the others to import from a sibling they otherwise have no
relationship with, violating the "keep systems independent" rule.

`Vector2` is immutable (frozen dataclass). This is a deliberate choice:
mutable vectors are a classic source of aliasing bugs for beginners
(`a.position = b.position` silently sharing one object, then mutating both).
Operations return new vectors instead.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterator


@dataclass(frozen=True)
class Vector2:
    """An immutable 2D vector / point.

    Attributes:
        x: Horizontal component.
        y: Vertical component.
    """

    x: float = 0.0
    y: float = 0.0

    # --- Construction helpers -------------------------------------------

    @staticmethod
    def zero() -> "Vector2":
        """Returns (0, 0)."""
        return Vector2(0.0, 0.0)

    @staticmethod
    def one() -> "Vector2":
        """Returns (1, 1). Useful as a default scale."""
        return Vector2(1.0, 1.0)

    @staticmethod
    def up() -> "Vector2":
        """Returns (0, 1)."""
        return Vector2(0.0, 1.0)

    @staticmethod
    def right() -> "Vector2":
        """Returns (1, 0)."""
        return Vector2(1.0, 0.0)

    # --- Operators -------------------------------------------------------

    def __add__(self, other: "Vector2") -> "Vector2":
        return Vector2(self.x + other.x, self.y + other.y)

    def __sub__(self, other: "Vector2") -> "Vector2":
        return Vector2(self.x - other.x, self.y - other.y)

    def __mul__(self, other: "Vector2 | float | int") -> "Vector2":
        """Scalar multiply, or component-wise multiply by another Vector2."""
        if isinstance(other, Vector2):
            return Vector2(self.x * other.x, self.y * other.y)
        return Vector2(self.x * other, self.y * other)

    __rmul__ = __mul__

    def __truediv__(self, other: "Vector2 | float | int") -> "Vector2":
        if isinstance(other, Vector2):
            return Vector2(self.x / other.x, self.y / other.y)
        return Vector2(self.x / other, self.y / other)

    def __neg__(self) -> "Vector2":
        return Vector2(-self.x, -self.y)

    def __iter__(self) -> Iterator[float]:
        """Allows `x, y = vector` and `tuple(vector)`."""
        yield self.x
        yield self.y

    # --- Queries ---------------------------------------------------------

    @property
    def magnitude(self) -> float:
        """Length of the vector."""
        return math.sqrt(self.x * self.x + self.y * self.y)

    @property
    def sqr_magnitude(self) -> float:
        """Squared length. Cheaper than `magnitude`; use for comparisons."""
        return self.x * self.x + self.y * self.y

    def normalized(self) -> "Vector2":
        """Returns a unit-length copy, or (0, 0) if this vector is zero-length."""
        length = self.magnitude
        if length == 0.0:
            return Vector2.zero()
        return Vector2(self.x / length, self.y / length)

    def dot(self, other: "Vector2") -> float:
        """Dot product with `other`."""
        return self.x * other.x + self.y * other.y

    def distance_to(self, other: "Vector2") -> float:
        """Euclidean distance between this point and `other`."""
        return (self - other).magnitude

    def rotated(self, degrees: float) -> "Vector2":
        """Returns this vector rotated counter-clockwise by `degrees`."""
        radians = math.radians(degrees)
        cos_r = math.cos(radians)
        sin_r = math.sin(radians)
        return Vector2(
            self.x * cos_r - self.y * sin_r,
            self.x * sin_r + self.y * cos_r,
        )

    def approximately(self, other: "Vector2", tolerance: float = 1e-6) -> bool:
        """Float-tolerant equality check, for tests and physics comparisons."""
        return abs(self.x - other.x) <= tolerance and abs(self.y - other.y) <= tolerance

    # --- Serialization ---------------------------------------------------

    def to_list(self) -> list[float]:
        """Serialize to `[x, y]` for JSON scene files."""
        return [self.x, self.y]

    @staticmethod
    def from_any(value: Any) -> "Vector2":
        """Build a Vector2 from a list, tuple, dict, or existing Vector2.

        Accepts several shapes because scene JSON may be hand-edited by a
        user or written by an AI agent, and both `[0, 5]` and
        `{"x": 0, "y": 5}` are reasonable things for them to produce.
        """
        if isinstance(value, Vector2):
            return value
        if isinstance(value, dict):
            return Vector2(float(value.get("x", 0.0)), float(value.get("y", 0.0)))
        if isinstance(value, (list, tuple)) and len(value) >= 2:
            return Vector2(float(value[0]), float(value[1]))
        raise ValueError(f"Cannot interpret {value!r} as a Vector2")
