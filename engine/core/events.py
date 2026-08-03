"""Engine-wide publish/subscribe event system.

`EventBus` decouples systems from each other: physics can emit
`"collision_enter"` without knowing who (if anyone) is listening, and the
future `ai_integration` layer can subscribe to `"scene_loaded"`,
`"object_created"`, etc. without either side importing the other.

Event names are plain strings by convention (e.g. "scene_loaded",
"collision_enter") rather than an enum, so third-party components and the
AI Integration Layer can define their own events without modifying engine
code.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable

EventCallback = Callable[..., None]


class EventBus:
    """A simple synchronous publish/subscribe event dispatcher.

    Callbacks are invoked synchronously, in subscription order, on the
    same thread that calls `emit`. AI Pie Engine is single-threaded by
    design (see architecture roadmap), so no locking is required for v1.
    """

    def __init__(self) -> None:
        self._listeners: dict[str, list[EventCallback]] = defaultdict(list)

    def subscribe(self, event_name: str, callback: EventCallback) -> None:
        """Register `callback` to be invoked whenever `event_name` fires.

        Args:
            event_name: The event identifier, e.g. "collision_enter".
            callback: A callable invoked with whatever positional/keyword
                arguments `emit` is called with for this event.
        """
        self._listeners[event_name].append(callback)

    def unsubscribe(self, event_name: str, callback: EventCallback) -> None:
        """Remove a previously registered callback.

        Silently does nothing if the callback was never subscribed, so
        callers don't need to guard every teardown path with a check.
        """
        callbacks = self._listeners.get(event_name)
        if not callbacks:
            return
        if callback in callbacks:
            callbacks.remove(callback)

    def emit(self, event_name: str, *args: Any, **kwargs: Any) -> None:
        """Invoke every callback registered for `event_name`, in order.

        A copy of the listener list is iterated so a callback that
        subscribes/unsubscribes during dispatch doesn't mutate the list
        being iterated.
        """
        for callback in list(self._listeners.get(event_name, [])):
            callback(*args, **kwargs)

    def clear(self, event_name: str | None = None) -> None:
        """Remove all listeners for `event_name`, or every listener if None."""
        if event_name is None:
            self._listeners.clear()
        else:
            self._listeners.pop(event_name, None)
