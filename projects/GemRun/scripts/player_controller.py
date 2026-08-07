"""PlayerController: horizontal movement, jumping, and ground detection.

Ground detection without a raycast system
--------------------------------------------
This engine has no raycast/spatial-query API beyond `PhysicsWorld
.overlap_point`, so the standard "cast a short ray downward" ground check
isn't available. The alternative used here reads directly off the
collision events physics already provides: `Collision.normal` points
from this object toward whatever it hit, so a contact with a strongly
downward normal (pointing away from the player, toward the ground below)
means "something solid is under me." Set `grounded = True` on
`on_collision_stay` when that's true, and `False` on `on_collision_exit`.

This works correctly for Gem Run's flat/stepped platforms. It's not as
robust as a real ground-check raycast for edge cases (a player half off a
ledge can flicker between grounded states across a few physics steps) --
a genuine ground-check API would be a reasonable, cheap engine addition
if a second project also needed it.

Reaching GameManager from another script -- a real limitation found
while building this game
--------------------------------------------------------------------------
`from game_manager import find_manager` does **not** work: `ScriptLoader`
imports every project script under a synthetic namespaced module name
(`ape_user_scripts.game_manager`, not bare `game_manager`), so ordinary
Python `import` statements between two user scripts fail with
`ModuleNotFoundError` at the moment that line actually runs -- confirmed
the hard way, mid-build, when a player falling into a pit crashed the
game. The pattern that *does* work, used in `_find_game_manager` below and
copied into every other script in this project that needs it: look the
class up by name through the registry (`component_registry.get("GameManager")`,
real importable engine code, not another user script) and find the live
instance through the scene (`scene.find_component(cls)`). No engine change
was needed to make this work -- both pieces already existed -- but nothing
made the *broken* path (a plain import) obviously wrong before it
crashed a running game, which is worth fixing properly later.
"""

from __future__ import annotations

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.components.rigidbody2d import Rigidbody2D
from engine.components.sprite_renderer import SpriteRenderer
from engine.input import Input, Key
from engine.math.vector2 import Vector2

MOVE_SPEED = 4.5
JUMP_IMPULSE = 8.0
#: How far from "straight down" a contact normal can be and still count
#: as standing on something, in normalized y. -1 is straight down.
GROUND_NORMAL_THRESHOLD = -0.5


def _find_game_manager(scene):
    """The working pattern for reaching another script's component: look
    the class up by name in the registry, then find its live instance
    through the scene. Copied into every script in this project that
    needs GameManager -- see the module docstring for why a plain
    cross-script `import` doesn't work here.
    """
    manager_cls = component_registry.try_get("GameManager")
    if manager_cls is None:
        return None
    return scene.find_component(manager_cls)


class PlayerController(Component):
    serialized_fields = ("move_speed", "jump_impulse")

    def __init__(self) -> None:
        super().__init__()
        self.move_speed = MOVE_SPEED
        self.jump_impulse = JUMP_IMPULSE
        self.grounded = False
        self._body: Rigidbody2D | None = None
        self._sprite: SpriteRenderer | None = None
        self._ground_contacts = 0

    def start(self) -> None:
        self._body = self.get_component(Rigidbody2D)
        self._sprite = self.get_component(SpriteRenderer)

    def update(self, delta_time: float) -> None:
        if self._body is None:
            return

        move = Input.get_axis("Horizontal")
        self._body.velocity = Vector2(move * self.move_speed, self._body.velocity.y)

        if self._sprite is not None and abs(move) > 0.01:
            self._sprite.flip_x = move < 0

        if self.grounded and Input.get_key_down(Key.SPACE):
            self._body.add_impulse(Vector2(0, self.jump_impulse))
            self.grounded = False
            self._ground_contacts = 0

        # A fall off the bottom of the level is an instant respawn-at-damage
        # rather than a special "pit" object -- keeps level design simple.
        if self.transform.position.y < -10:
            manager = _find_game_manager(self.game_object.scene)
            if manager is not None:
                self._respawn()
                manager.take_damage(1)

    def _respawn(self) -> None:
        spawn = getattr(self.game_object, "_spawn_point", Vector2(0, 3))
        self.transform.position = spawn
        if self._body is not None:
            self._body.velocity = Vector2.zero()

    def on_collision_stay(self, collision) -> None:
        if collision.normal.y <= GROUND_NORMAL_THRESHOLD:
            if not self.grounded:
                self._ground_contacts += 1
            self.grounded = True

    def on_collision_exit(self, collision) -> None:
        self._ground_contacts = max(0, self._ground_contacts - 1)
        if self._ground_contacts == 0:
            self.grounded = False
