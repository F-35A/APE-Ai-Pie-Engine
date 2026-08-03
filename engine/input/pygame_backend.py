"""pygame event -> InputManager adapter.

The only input module that imports pygame. It translates SDL keycodes into
engine `Key` values and feeds them to an `InputManager`.

Modifier keys are collapsed deliberately: left and right Shift both map to
`Key.SHIFT`. Beginners overwhelmingly want "is shift held", not "is the
left shift key specifically held", and collapsing them removes a whole
category of "my code works on one side of the keyboard" confusion.
"""

from __future__ import annotations

from typing import Iterable

import pygame

from engine.input.input_manager import InputManager
from engine.input.keys import Key, MouseButton
from engine.math.vector2 import Vector2


def _build_key_map() -> dict[int, Key]:
    """Map SDL keycodes to engine Keys."""
    mapping: dict[int, Key] = {}

    for letter in "abcdefghijklmnopqrstuvwxyz":
        mapping[getattr(pygame, f"K_{letter}")] = Key(letter)

    for digit in range(10):
        mapping[getattr(pygame, f"K_{digit}")] = Key(str(digit))

    for index in range(1, 13):
        mapping[getattr(pygame, f"K_F{index}")] = Key(f"f{index}")

    mapping.update({
        pygame.K_LEFT: Key.LEFT,
        pygame.K_RIGHT: Key.RIGHT,
        pygame.K_UP: Key.UP,
        pygame.K_DOWN: Key.DOWN,
        pygame.K_SPACE: Key.SPACE,
        pygame.K_RETURN: Key.ENTER,
        pygame.K_KP_ENTER: Key.ENTER,
        pygame.K_ESCAPE: Key.ESCAPE,
        pygame.K_TAB: Key.TAB,
        pygame.K_BACKSPACE: Key.BACKSPACE,
        pygame.K_DELETE: Key.DELETE,
        # Left and right modifiers intentionally collapse to one Key.
        pygame.K_LSHIFT: Key.SHIFT,
        pygame.K_RSHIFT: Key.SHIFT,
        pygame.K_LCTRL: Key.CTRL,
        pygame.K_RCTRL: Key.CTRL,
        pygame.K_LALT: Key.ALT,
        pygame.K_RALT: Key.ALT,
    })
    return mapping


MOUSE_BUTTON_MAP: dict[int, MouseButton] = {
    1: MouseButton.LEFT,
    2: MouseButton.MIDDLE,
    3: MouseButton.RIGHT,
}


class PygameInputBackend:
    """Feeds pygame events into an InputManager.

    Args:
        input_manager: The manager to update.
    """

    def __init__(self, input_manager: InputManager) -> None:
        self.input = input_manager
        self._key_map = _build_key_map()

    def process_events(self, events: Iterable[pygame.event.Event]) -> bool:
        """Feed a batch of pygame events to the InputManager.

        Args:
            events: Events from `pygame.event.get()`. The caller passes them
                in rather than this method polling directly, because the
                Application also needs to inspect them for QUIT, and pygame
                events can only be consumed once.

        Returns:
            False if a quit was requested, True otherwise.
        """
        should_continue = True

        for event in events:
            if event.type == pygame.QUIT:
                should_continue = False

            elif event.type == pygame.KEYDOWN:
                key = self._key_map.get(event.key)
                if key is not None:
                    self.input.press_key(key)

            elif event.type == pygame.KEYUP:
                key = self._key_map.get(event.key)
                if key is not None:
                    self.input.release_key(key)

            elif event.type == pygame.MOUSEBUTTONDOWN:
                button = MOUSE_BUTTON_MAP.get(event.button)
                if button is not None:
                    self.input.press_mouse_button(button)

            elif event.type == pygame.MOUSEBUTTONUP:
                button = MOUSE_BUTTON_MAP.get(event.button)
                if button is not None:
                    self.input.release_mouse_button(button)

            elif event.type == pygame.MOUSEMOTION:
                self.input.set_mouse_position(Vector2(event.pos[0], event.pos[1]))

            elif event.type == pygame.MOUSEWHEEL:
                self.input.add_scroll(float(event.y))

            elif event.type == pygame.WINDOWFOCUSLOST:
                # Prevents keys held during focus loss from sticking down,
                # since their KEYUP is delivered to another window.
                self.input.reset()

        return should_continue
