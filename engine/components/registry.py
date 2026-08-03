"""Registry mapping component type names to their classes.

Needed by three systems:
  1. Scene loading -- a JSON file says `"type": "SpriteRenderer"`, and the
     loader must turn that string into a real class.
  2. The editor's "Add Component" menu -- needs the list of available types.
  3. The AI Integration Layer's `AddComponent` tool -- an AI agent sends a
     component name as a string and the engine must resolve it safely.

Point 3 is why this is a registry rather than, say, `eval()` or an
`importlib` lookup on an arbitrary path: only explicitly registered classes
can be instantiated, so a malformed or malicious type name in a scene file
or AI tool call fails cleanly instead of importing arbitrary code.
"""

from __future__ import annotations

from typing import Type, TypeVar

from engine.components.component import Component

T = TypeVar("T", bound=Component)


class ComponentRegistry:
    """A name -> Component subclass lookup table."""

    def __init__(self) -> None:
        self._types: dict[str, Type[Component]] = {}

    def register(self, component_type: Type[T]) -> Type[T]:
        """Register a component class under its own class name.

        Usable as a decorator:

            @component_registry.register
            class Health(Component):
                ...

        Raises:
            ValueError: If a *different* class is already registered under
                this name. Re-registering the same class is a no-op, so
                module reloads during script hot-reload don't fail.
        """
        name = component_type.__name__
        existing = self._types.get(name)
        if existing is not None and existing is not component_type:
            raise ValueError(f"A different component named '{name}' is already registered")
        self._types[name] = component_type
        return component_type

    def unregister(self, name: str) -> None:
        """Remove a registration. Silently ignores unknown names."""
        self._types.pop(name, None)

    def get(self, name: str) -> Type[Component]:
        """Look up a component class by name.

        Raises:
            KeyError: If no component is registered under that name.
        """
        if name not in self._types:
            raise KeyError(f"Unknown component type '{name}'")
        return self._types[name]

    def try_get(self, name: str) -> Type[Component] | None:
        """Look up a component class, returning None if unknown."""
        return self._types.get(name)

    def is_registered(self, name: str) -> bool:
        """Whether a component is registered under `name`."""
        return name in self._types

    def all_names(self) -> list[str]:
        """Sorted list of every registered component name."""
        return sorted(self._types)

    def create(self, name: str) -> Component:
        """Instantiate a registered component by name."""
        return self.get(name)()


#: The engine-wide default registry. Built-in components register into this
#: at import time; user scripts register into it via the scripting system.
component_registry = ComponentRegistry()
