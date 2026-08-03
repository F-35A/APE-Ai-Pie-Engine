"""PhysicsWorld: the fixed-timestep 2D physics simulation.

One `step()` per fixed update (60Hz, per the approved settings):

    1. Integrate  -- apply gravity and velocity to every dynamic body.
    2. Broad phase -- cheaply reject pairs that cannot possibly touch.
    3. Narrow phase -- exact overlap tests on surviving pairs.
    4. Resolve    -- impulses to stop interpenetration, then positional
                     correction to fix what's left.
    5. Dispatch   -- enter/stay/exit callbacks to components.

Why impulses plus positional correction
---------------------------------------
Impulses alone fix *velocity* but leave bodies slightly sunk into each
other, because floating-point error accumulates and gravity re-inserts them
every step. Correcting position alone, meanwhile, causes visible jitter as
bodies are teleported apart and immediately fall back.

Doing both -- with a small allowed overlap (`PENETRATION_SLOP`) and only
partial correction per step (`CORRECTION_PERCENT`) -- gives objects that
rest quietly on the ground instead of buzzing. Those two constants are the
difference between "physics feels solid" and "everything vibrates," so they
are named and documented rather than left as magic numbers.
"""

from __future__ import annotations

import logging
from typing import Iterable, Optional

from engine.components.collider2d import Collider2D
from engine.components.rigidbody2d import DEFAULT_GRAVITY, BodyType, Rigidbody2D
from engine.core.events import EventBus
from engine.math.vector2 import Vector2
from engine.physics.collision import Collision, Contact, detect
from engine.scene.scene import Scene

logger = logging.getLogger("ape.physics")

#: Overlap (in world units) left uncorrected. Without a small tolerance,
#: resting bodies oscillate between "touching" and "separated" every step.
PENETRATION_SLOP: float = 0.01

#: Fraction of remaining penetration corrected per step. Correcting 100%
#: at once causes visible popping; ~40% converges smoothly over a few steps.
CORRECTION_PERCENT: float = 0.4

#: Below this closing speed, restitution is ignored so bodies come to rest
#: instead of bouncing forever with ever-smaller hops.
RESTITUTION_THRESHOLD: float = 1.0

#: How many times per step every contact's velocity is re-solved. Contacts
#: are coupled -- fixing the top of a stack disturbs the bottom -- so one
#: pass is not enough. Ten is the sweet spot measured against a five-box
#: stack: enough to converge, cheap enough at the scene sizes this targets.
SOLVER_ITERATIONS: int = 10

#: Baumgarte stabilization factor. Penetration is fed back into the
#: velocity solve as a small separating bias, rather than being fixed only
#: by teleporting bodies afterwards. This is what real engines do, and it
#: is what makes stacks hold: pure positional correction leaves residual
#: closing velocity that no number of iterations fully removes, so a tall
#: stack settles several percent into itself. Too high a value and the
#: bias injects energy, making bodies visibly pop apart.
BAUMGARTE_FACTOR: float = 0.2


class PhysicsWorld:
    """Simulates colliders and rigidbodies in a Scene.

    Args:
        gravity: World gravity. Set to zero for top-down games.
        events: EventBus for engine-wide collision notifications, used by
            the editor and (from Phase 9) the AI Integration Layer.
    """

    def __init__(
        self,
        gravity: Vector2 | None = None,
        events: Optional[EventBus] = None,
    ) -> None:
        self.gravity: Vector2 = gravity if gravity is not None else DEFAULT_GRAVITY
        self.events = events or EventBus()
        self.enabled: bool = True

        #: Collider pairs touching as of the previous step, for enter/exit
        #: edge detection.
        self._previous_contacts: set[tuple[int, int]] = set()
        self._contact_lookup: dict[tuple[int, int], tuple[Collider2D, Collider2D]] = {}

        self.last_contact_count: int = 0
        self.last_pair_checks: int = 0

    # --- Main step -----------------------------------------------------------

    def step(self, scene: Optional[Scene], fixed_delta_time: float) -> None:
        """Advance the simulation by one fixed timestep."""
        if not self.enabled or scene is None:
            return

        colliders = self._collect_colliders(scene)

        self._integrate(colliders, fixed_delta_time)
        contacts = self._find_contacts(colliders)

        solid = [
            contact
            for contact in contacts
            if not (contact.collider_a.is_trigger or contact.collider_b.is_trigger)
        ]

        # Velocity is solved iteratively. A single pass is enough for one
        # body hitting one surface, but not for stacks or chains: resolving
        # the top box against the middle one invalidates the middle-vs-bottom
        # solution, so each contact must be revisited. Without this a stack
        # of crates collapses into itself within a second.
        for _ in range(SOLVER_ITERATIONS):
            for contact in solid:
                self._resolve_velocity(contact, fixed_delta_time)

        # A light positional pass mops up whatever penetration the bias
        # did not remove, mainly from bodies that arrived fast this step.
        for contact in solid:
            self._correct_position(contact)

        self._dispatch_events(contacts)
        self.last_contact_count = len(contacts)

    def _collect_colliders(self, scene: Scene) -> list[Collider2D]:
        """Gather every active collider in the scene."""
        return [
            collider
            for collider in scene.find_components(Collider2D)
            if collider.enabled
            and collider.game_object is not None
            and collider.game_object.active_in_hierarchy
        ]

    def _integrate(self, colliders: Iterable[Collider2D], fixed_delta_time: float) -> None:
        """Advance every rigidbody's velocity and position.

        Iterates bodies via their colliders, then de-duplicates, so a
        GameObject with several colliders is integrated only once.
        """
        seen: set[int] = set()
        for collider in colliders:
            body = collider.rigidbody
            if body is None or id(body) in seen:
                continue
            seen.add(id(body))
            body.integrate(self.gravity, fixed_delta_time)

    # --- Collision detection --------------------------------------------------

    def _find_contacts(self, colliders: list[Collider2D]) -> list[Contact]:
        """Broad phase, then narrow phase, over all collider pairs.

        The broad phase is an O(n²) AABB check. For the scene sizes this
        engine targets (tens to low hundreds of colliders) that is entirely
        adequate, and it has no tuning parameters to get wrong. A spatial
        hash can replace this method later if profiling shows it matters --
        the interface would not change.
        """
        contacts: list[Contact] = []
        checks = 0

        for index, first in enumerate(colliders):
            for second in colliders[index + 1:]:
                if self._both_immovable(first, second):
                    continue
                checks += 1
                if not first.bounds.overlaps(second.bounds):
                    continue
                contact = detect(first, second)
                if contact is not None:
                    contacts.append(contact)

        self.last_pair_checks = checks
        return contacts

    @staticmethod
    def _both_immovable(a: Collider2D, b: Collider2D) -> bool:
        """Whether neither collider can move, making the pair irrelevant.

        Skipping these early is what keeps large static levels cheap: a
        tilemap's worth of wall-vs-wall pairs never reaches narrow phase.
        """
        body_a = a.rigidbody
        body_b = b.rigidbody
        a_moves = body_a is not None and body_a.body_type is not BodyType.STATIC
        b_moves = body_b is not None and body_b.body_type is not BodyType.STATIC
        return not a_moves and not b_moves

    # --- Resolution ------------------------------------------------------------

    def _resolve_velocity(self, contact: Contact, fixed_delta_time: float) -> None:
        """Apply the collision impulse and friction for one contact.

        Velocity only -- positional correction is a separate pass, run
        after all velocity iterations have converged.
        """
        body_a = contact.collider_a.rigidbody
        body_b = contact.collider_b.rigidbody

        inverse_mass_a = body_a.inverse_mass if body_a else 0.0
        inverse_mass_b = body_b.inverse_mass if body_b else 0.0
        total_inverse_mass = inverse_mass_a + inverse_mass_b

        if total_inverse_mass == 0.0:
            return  # both immovable; nothing to do

        velocity_a = body_a.velocity if body_a else Vector2.zero()
        velocity_b = body_b.velocity if body_b else Vector2.zero()
        relative_velocity = velocity_b - velocity_a
        separating_speed = relative_velocity.dot(contact.normal)

        # Penetration is fed back as a separating bias velocity. Without
        # this, a resting stack keeps a small residual closing speed that
        # the iterations never fully cancel, and it slowly sinks.
        excess_penetration = max(contact.penetration - PENETRATION_SLOP, 0.0)
        bias = (BAUMGARTE_FACTOR / fixed_delta_time) * excess_penetration

        if separating_speed > 0 and bias == 0.0:
            return  # already moving apart and not overlapping

        restitution = min(
            contact.collider_a.restitution, contact.collider_b.restitution
        )
        if abs(separating_speed) < RESTITUTION_THRESHOLD:
            restitution = 0.0

        impulse_magnitude = (
            -(1.0 + restitution) * separating_speed + bias
        ) / total_inverse_mass
        if impulse_magnitude <= 0.0:
            return
        impulse = contact.normal * impulse_magnitude

        if body_a and body_a.is_dynamic:
            body_a.velocity = body_a.velocity - impulse * inverse_mass_a
        if body_b and body_b.is_dynamic:
            body_b.velocity = body_b.velocity + impulse * inverse_mass_b

        self._apply_friction(
            contact, impulse_magnitude, inverse_mass_a, inverse_mass_b, total_inverse_mass
        )

    def _apply_friction(
        self,
        contact: Contact,
        normal_impulse: float,
        inverse_mass_a: float,
        inverse_mass_b: float,
        total_inverse_mass: float,
    ) -> None:
        """Apply Coulomb friction along the contact tangent.

        Without friction, a box resting on a slope slides forever and a
        player landing on a platform keeps their full horizontal speed --
        both read as bugs to a beginner.
        """
        body_a = contact.collider_a.rigidbody
        body_b = contact.collider_b.rigidbody

        velocity_a = body_a.velocity if body_a else Vector2.zero()
        velocity_b = body_b.velocity if body_b else Vector2.zero()
        relative_velocity = velocity_b - velocity_a

        tangent = relative_velocity - contact.normal * relative_velocity.dot(contact.normal)
        if tangent.sqr_magnitude < 1e-12:
            return
        tangent = tangent.normalized()

        friction_coefficient = (
            contact.collider_a.friction + contact.collider_b.friction
        ) * 0.5
        tangent_speed = relative_velocity.dot(tangent)
        friction_magnitude = -tangent_speed / total_inverse_mass

        # Clamp to the Coulomb limit, so friction can never add energy.
        limit = abs(normal_impulse) * friction_coefficient
        friction_magnitude = max(-limit, min(friction_magnitude, limit))
        friction_impulse = tangent * friction_magnitude

        if body_a and body_a.is_dynamic:
            body_a.velocity = body_a.velocity - friction_impulse * inverse_mass_a
        if body_b and body_b.is_dynamic:
            body_b.velocity = body_b.velocity + friction_impulse * inverse_mass_b

    def _correct_position(self, contact: Contact) -> None:
        """Nudge bodies apart to remove leftover penetration."""
        body_a = contact.collider_a.rigidbody
        body_b = contact.collider_b.rigidbody
        inverse_mass_a = body_a.inverse_mass if body_a else 0.0
        inverse_mass_b = body_b.inverse_mass if body_b else 0.0
        total_inverse_mass = inverse_mass_a + inverse_mass_b
        if total_inverse_mass == 0.0:
            return

        excess = max(contact.penetration - PENETRATION_SLOP, 0.0)
        if excess == 0.0:
            return

        correction = contact.normal * (excess / total_inverse_mass * CORRECTION_PERCENT)

        transform_a = contact.collider_a.transform
        transform_b = contact.collider_b.transform
        if transform_a is not None and inverse_mass_a > 0:
            transform_a.set_world_position(
                transform_a.world_position - correction * inverse_mass_a
            )
        if transform_b is not None and inverse_mass_b > 0:
            transform_b.set_world_position(
                transform_b.world_position + correction * inverse_mass_b
            )

    # --- Event dispatch --------------------------------------------------------

    def _dispatch_events(self, contacts: list[Contact]) -> None:
        """Fire enter/stay/exit callbacks based on this step's contacts."""
        current: set[tuple[int, int]] = set()
        lookup: dict[tuple[int, int], tuple[Collider2D, Collider2D]] = {}

        for contact in contacts:
            key = contact.pair_key
            current.add(key)
            lookup[key] = (contact.collider_a, contact.collider_b)

            is_trigger = contact.collider_a.is_trigger or contact.collider_b.is_trigger
            entering = key not in self._previous_contacts

            if is_trigger:
                self._notify_trigger(contact, "enter" if entering else "stay")
            else:
                self._notify_collision(contact, "enter" if entering else "stay")

        for key in self._previous_contacts - current:
            pair = self._contact_lookup.get(key)
            if pair is None:
                continue
            first, second = pair
            if first.game_object is None or second.game_object is None:
                continue  # destroyed since last step
            if first.is_trigger or second.is_trigger:
                self._notify_exit_trigger(first, second)
            else:
                self._notify_exit_collision(first, second)

        self._previous_contacts = current
        self._contact_lookup = lookup

    def _notify_collision(self, contact: Contact, phase: str) -> None:
        body_a = contact.collider_a.rigidbody
        body_b = contact.collider_b.rigidbody
        velocity_a = body_a.velocity if body_a else Vector2.zero()
        velocity_b = body_b.velocity if body_b else Vector2.zero()
        relative = velocity_b - velocity_a

        self._call_on_object(
            contact.collider_a,
            f"on_collision_{phase}",
            Collision(contact.collider_b, contact.normal, contact.point, relative),
        )
        self._call_on_object(
            contact.collider_b,
            f"on_collision_{phase}",
            Collision(contact.collider_a, -contact.normal, contact.point, -relative),
        )
        if phase == "enter":
            self.events.emit("collision_enter", contact)

    def _notify_trigger(self, contact: Contact, phase: str) -> None:
        self._call_on_object(contact.collider_a, f"on_trigger_{phase}", contact.collider_b)
        self._call_on_object(contact.collider_b, f"on_trigger_{phase}", contact.collider_a)
        if phase == "enter":
            self.events.emit("trigger_enter", contact)

    def _notify_exit_collision(self, a: Collider2D, b: Collider2D) -> None:
        zero = Vector2.zero()
        self._call_on_object(a, "on_collision_exit", Collision(b, zero, zero, zero))
        self._call_on_object(b, "on_collision_exit", Collision(a, zero, zero, zero))

    def _notify_exit_trigger(self, a: Collider2D, b: Collider2D) -> None:
        self._call_on_object(a, "on_trigger_exit", b)
        self._call_on_object(b, "on_trigger_exit", a)

    @staticmethod
    def _call_on_object(collider: Collider2D, method_name: str, argument) -> None:
        """Invoke a physics callback on every component of a GameObject.

        A user script that raises inside a collision callback must not take
        down the physics step -- one broken enemy would otherwise freeze the
        whole game. The error is logged and the simulation continues.
        """
        game_object = collider.game_object
        if game_object is None:
            return
        for component in list(game_object.components):
            if not component.enabled:
                continue
            handler = getattr(component, method_name, None)
            if handler is None:
                continue
            try:
                handler(argument)
            except Exception as exc:  # noqa: BLE001 -- user code
                logger.warning(
                    "Error in %s.%s: %s", type(component).__name__, method_name, exc
                )

    # --- Queries ---------------------------------------------------------------

    def overlap_point(self, scene: Scene, point: Vector2) -> list[Collider2D]:
        """Every collider whose bounds contain a world-space point.

        Used for mouse picking in the editor's Scene View, and available to
        gameplay code for click-to-select behavior.
        """
        return [
            collider
            for collider in self._collect_colliders(scene)
            if collider.bounds.contains(point)
        ]

    def reset(self) -> None:
        """Clear tracked contacts. Called when a scene is unloaded."""
        self._previous_contacts.clear()
        self._contact_lookup.clear()

    def __repr__(self) -> str:
        return f"<PhysicsWorld gravity=({self.gravity.x}, {self.gravity.y})>"
