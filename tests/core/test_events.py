from engine.core.events import EventBus


def test_subscribe_and_emit_calls_callback() -> None:
    bus = EventBus()
    received = []
    bus.subscribe("ping", lambda value: received.append(value))

    bus.emit("ping", 42)

    assert received == [42]


def test_emit_with_no_listeners_does_not_raise() -> None:
    bus = EventBus()
    bus.emit("nobody_listening")  # should not raise


def test_unsubscribe_stops_future_calls() -> None:
    bus = EventBus()
    received = []

    def handler(value: int) -> None:
        received.append(value)

    bus.subscribe("ping", handler)
    bus.emit("ping", 1)
    bus.unsubscribe("ping", handler)
    bus.emit("ping", 2)

    assert received == [1]


def test_unsubscribe_unknown_callback_does_not_raise() -> None:
    bus = EventBus()
    bus.unsubscribe("never_subscribed", lambda: None)  # should not raise


def test_multiple_listeners_called_in_subscription_order() -> None:
    bus = EventBus()
    order = []
    bus.subscribe("evt", lambda: order.append("first"))
    bus.subscribe("evt", lambda: order.append("second"))

    bus.emit("evt")

    assert order == ["first", "second"]


def test_clear_specific_event() -> None:
    bus = EventBus()
    received = []
    bus.subscribe("a", lambda: received.append("a"))
    bus.subscribe("b", lambda: received.append("b"))

    bus.clear("a")
    bus.emit("a")
    bus.emit("b")

    assert received == ["b"]


def test_clear_all_events() -> None:
    bus = EventBus()
    received = []
    bus.subscribe("a", lambda: received.append("a"))
    bus.subscribe("b", lambda: received.append("b"))

    bus.clear()
    bus.emit("a")
    bus.emit("b")

    assert received == []
