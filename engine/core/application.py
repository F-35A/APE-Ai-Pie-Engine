"""Application: the top-level entry point for AI Pie Engine.

Phase 7 scope: audio is wired in, with volume buses and graceful
degradation when no sound device exists. The full beginner workflow:

    Create Project -> Open Scene -> Add Object -> Add Component -> Press Play

`Application` owns the top-level systems and wires them together; it
contains no gameplay or drawing logic of its own. Note that it imports the
concrete `PygameRenderer` in exactly one place (`_create_renderer`), which
is the single line that changes if the backend is ever swapped.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import engine.components  # noqa: F401 -- registers built-in components
from engine.audio.audio_backend import AudioBackend, NullAudioBackend
from engine.audio.audio_system import AudioSystem
from engine.core.events import EventBus
from engine.math.vector2 import Vector2
from engine.physics.physics_world import PhysicsWorld
from engine.core.game_loop import GameLoop
from engine.core.time import Time
from engine.input import input as input_facade
from engine.input.input_manager import InputManager
from engine.project.project_config import ProjectConfig
from engine.save import SaveSystem
from engine.rendering.render_system import RenderSystem
from engine.tilemap.tileset import TilesetLoader
from engine.animation import AnimationSystem
from engine.ui import UISystem
from engine.rendering.renderer import Renderer
from engine.resources.resource_manager import ResourceManager
from engine.scene.scene import Scene
from engine.scene.scene_manager import SceneManager
from engine.scripting.script_manager import ScriptManager

logger = logging.getLogger("ape.application")

#: How often to check for edited script files, in seconds.
HOT_RELOAD_POLL_SECONDS: float = 0.5


class Application:
    """Owns the window and top-level engine systems for one running project.

    Args:
        project_root: Path to a project directory containing `project.ape`.
        headless: If True, render to an off-screen surface with no window
            and no input polling. Used by automated tests and by any future
            CLI/CI invocation of the AI Integration Layer's `RunProject`.
        renderer: Inject a custom Renderer. Mainly for tests and for the
            editor, which supplies a renderer targeting its Game View panel
            instead of a standalone window.
    """

    def __init__(
        self,
        project_root: Path | str,
        headless: bool = False,
        renderer: Optional[Renderer] = None,
    ) -> None:
        self.project_root = Path(project_root)
        self.headless = headless

        self.config: ProjectConfig = ProjectConfig.load(self.project_root)
        self.time = Time(fixed_delta_time=1.0 / 60.0)
        self.events = EventBus()

        self.renderer: Renderer = renderer or self._create_renderer()
        self.audio_backend: AudioBackend = self._create_audio_backend()
        self.resources = ResourceManager(
            self.project_root, self.renderer, self.audio_backend
        )
        self.audio = AudioSystem(self.audio_backend, self.resources)
        self.tileset_loader = TilesetLoader(self.renderer, self.project_root)
        self.save = SaveSystem.for_project(self.project_root)
        self.render_system = RenderSystem(self.renderer, self.resources, self.tileset_loader)

        self.input = InputManager()
        self._input_backend = None if headless else self._create_input_backend()
        # Bound here, not in run(), for the same reason the scene_loaded
        # subscription moved to __init__ below: found via the exact same
        # symptom, in the exact same session -- a PlayerController script
        # reading `Input.get_axis("Horizontal")` (the facade) got 0.0
        # forever while stepping the engine headlessly, because nothing
        # had bound the facade to this Application's own InputManager
        # outside of the blocking run() loop.
        input_facade.bind(self.input)

        self.ui_system = UISystem()
        self.ui_system.enabled = self.config.systems.ui

        self.animation_system = AnimationSystem(self.tileset_loader)
        self.animation_system.enabled = self.config.systems.animation

        self.physics = PhysicsWorld(events=self.events)
        if not self.config.systems.physics:
            # Respect the project.ape toggle: a project created without
            # physics pays no simulation cost.
            self.physics.enabled = False

        self.scripts = ScriptManager(
            scripts_directory=self.project_root / "scripts",
            events=self.events,
        )

        self.scenes = SceneManager(
            events=self.events,
            scenes_directory=self.project_root / "scenes",
        )

        self.game_loop = GameLoop(
            time=self.time,
            update=self._update,
            fixed_update=self._fixed_update,
            render=self._render,
            target_fps=60,
        )

        self._quit_requested = False
        #: Whether edited scripts are picked up while the game runs. On by
        #: default in the editor; a shipped game would disable it.
        self.hot_reload_enabled = True
        self._reload_timer = 0.0

        # Subscribed here, not in run(), so scene.audio/scene.app wiring
        # works for anyone driving the engine headlessly (stepping physics
        # and rendering by hand, as this whole engine's test suite and
        # every dogfooding script in this repo does) -- not only when the
        # blocking run() event loop is actually entered. Discovered the
        # hard way: without this, a scene created and stepped manually
        # never got a working `scene.app`/`scene.audio`, silently forcing
        # every prior manual-loop script in this codebase to set those
        # attributes by hand as a workaround.
        self.events.subscribe("scene_loaded", self._on_scene_loaded)
        if self.scenes.active_scene is not None:
            self._on_scene_loaded(self.scenes.active_scene)

    def _on_scene_loaded(self, scene) -> None:
        """Give a newly-active scene access to shared systems.

        `scene.app` is what makes cross-scene game state possible without
        a dedicated "persistent GameObject" feature: every scene is fully
        destroyed and rebuilt on transition (see `SceneManager`), but the
        Application itself is not, so a script reaching `self.game_object
        .scene.app.save` gets the same `SaveSystem` instance -- and
        therefore the same in-memory data -- no matter which scene loaded
        it. Read/write current run state (lives, gem count) through it the
        same way a permanent best score is persisted, just with
        `autosave=False` for per-pickup updates and an explicit `save()`
        at meaningful checkpoints.
        """
        scene.audio = self.audio
        scene.app = self

    def _create_renderer(self) -> Renderer:
        """Construct the default backend renderer from project settings.

        This is the only place the engine names a concrete Renderer
        implementation; swapping backends means editing this method alone.
        """
        from engine.rendering.pygame_renderer import PygameRenderer

        width, height = self.config.settings.resolution
        return PygameRenderer(
            width=width,
            height=height,
            title=self.config.project_name,
            headless=self.headless,
            pixel_perfect=self.config.settings.pixel_perfect,
        )

    def _create_audio_backend(self) -> AudioBackend:
        """Construct the audio backend, honoring the project.ape toggle.

        Never raises: a project with audio disabled, or a machine with no
        sound device, both get a silent backend rather than an error.
        """
        if not self.config.systems.audio:
            return NullAudioBackend("disabled in project.ape")

        from engine.audio.pygame_audio import create_pygame_audio_backend

        return create_pygame_audio_backend()

    def _create_input_backend(self):
        """Construct the backend input adapter. Mirrors `_create_renderer`."""
        from engine.input.pygame_backend import PygameInputBackend

        return PygameInputBackend(self.input)

    # --- Lifecycle ----------------------------------------------------------

    def run(self) -> None:
        """Initialize, run the loop until quit, then clean up."""
        logger.info(
            "Starting '%s' (engine v%s, template=%s)",
            self.config.project_name,
            self.config.engine_version,
            self.config.template,
        )

        # Scripts load before any scene, so scene files can reference the
        # components those scripts define.
        self.scripts.load_all()

        if self.scenes.active_scene is None:
            self.scenes.create_scene("Untitled")

        self.events.emit("application_started")
        try:
            self.game_loop.run(should_continue=self._should_continue)
        finally:
            self.events.emit("application_stopping")
            self.shutdown()

    def shutdown(self) -> None:
        """Release scenes and backend resources."""
        input_facade.bind(None)
        self.audio.shutdown()
        self.physics.reset()
        self.scenes.unload_active_scene()
        self.resources.clear_cache()
        self.tileset_loader.clear_cache()
        self.renderer.shutdown()
        if not self.headless:
            import pygame

            pygame.quit()
        logger.info("Stopped after %d frames", self.time.frame_count)

    def request_quit(self) -> None:
        """Ask the loop to stop after the current frame."""
        self._quit_requested = True

    def _should_continue(self) -> bool:
        """Poll input and window events. Returns False when quitting.

        Input is drained here rather than in `_update` because pygame
        events can only be consumed once, and the window-close check and
        the input backend both need to see them.
        """
        self.input.begin_frame()

        if self._quit_requested:
            return False
        if self.headless or self._input_backend is None:
            return True

        import pygame

        events = pygame.event.get()
        if not self._input_backend.process_events(events):
            return False

        self.input.set_mouse_position(
            Vector2(*pygame.mouse.get_pos())
        )
        return True

    # --- Frame hooks --------------------------------------------------------

    def _update(self, delta_time: float) -> None:
        self.input.update(delta_time)
        if self.hot_reload_enabled:
            self._poll_script_changes()
        self.ui_system.update(self.scenes.active_scene, self.input, self.renderer.size)
        self.animation_system.update(self.scenes.active_scene, delta_time)
        self.scenes.update(delta_time)

    def _poll_script_changes(self) -> None:
        """Check for edited scripts a few times a second, not every frame.

        Stat-ing every script file at 60Hz is wasted work; a short delay
        before an edit takes effect is imperceptible.
        """
        self._reload_timer += self.time.delta_time
        if self._reload_timer < HOT_RELOAD_POLL_SECONDS:
            return
        self._reload_timer = 0.0
        self.scripts.reload_changed(self.scenes.active_scene)

    def _fixed_update(self, fixed_delta_time: float) -> None:
        # Physics steps before the scene's fixed_update so user scripts
        # observe post-collision positions and velocities, not stale ones.
        self.physics.step(self.scenes.active_scene, fixed_delta_time)
        self.scenes.fixed_update(fixed_delta_time)

    def _render(self) -> None:
        self.render_system.render(self.scenes.active_scene)
