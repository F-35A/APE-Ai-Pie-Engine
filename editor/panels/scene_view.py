"""Scene View / Game View: the engine's renderer embedded in the editor.

Center of the editor.

Rather than reimplementing drawing with Qt, this widget runs the real
`RenderSystem` into an offscreen pygame surface and blits the result into a
`QImage`. What the user sees in the editor is therefore produced by exactly
the same code path as the running game -- there is no separate "editor
renderer" that could drift out of sync with what the player will see.

Play mode is a mode of this one widget, not a separate window: pressing
Play starts advancing the scene's update and physics; pressing Stop halts
them and restores the scene as it was.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

from engine.components.camera import Camera
from engine.math.vector2 import Vector2

#: Editor viewport refresh rate. 60Hz keeps the view smooth without
#: starving the Qt event loop.
VIEW_FPS: int = 60


class SceneView(QWidget):
    """Renders the active scene into the editor."""

    #: Emitted with a GameObject id when the user clicks an object.
    object_picked = Signal(str)

    def __init__(self, application, executor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.application = application
        self.executor = executor
        self.playing = False

        self._label = QLabel()
        self._label.setAlignment(Qt.AlignCenter)
        self._label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._label.setMinimumSize(320, 180)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._label)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000 // VIEW_FPS)

        self._accumulator = 0.0

    # --- Play mode -------------------------------------------------------------

    def set_playing(self, playing: bool) -> None:
        """Start or stop advancing the simulation."""
        self.playing = playing
        if playing:
            scene = self.application.scenes.active_scene
            if scene is not None:
                scene.start()

    # --- Frame loop ------------------------------------------------------------

    def _tick(self) -> None:
        """Advance (if playing) and redraw once per timer tick."""
        delta_time = 1.0 / VIEW_FPS
        scene = self.application.scenes.active_scene

        if self.playing and scene is not None:
            self.application.time.delta_time = delta_time
            self.application.input.update(delta_time)
            scene.update(delta_time)

            # Physics still runs on its own fixed step, independent of how
            # fast the editor happens to be repainting.
            self._accumulator += delta_time
            step = self.application.time.fixed_delta_time
            while self._accumulator >= step:
                self.application.physics.step(scene, step)
                scene.fixed_update(step)
                self._accumulator -= step

        self._render()

    def _render(self) -> None:
        """Draw the scene and blit the result into the Qt label."""
        self.application.render_system.render(self.application.scenes.active_scene)

        surface = getattr(self.application.renderer, "surface", None)
        if surface is None:
            return

        width, height = surface.get_size()
        image = QImage(
            surface.get_buffer().raw, width, height, QImage.Format_RGB32
        ).copy()

        pixmap = QPixmap.fromImage(image).scaled(
            self._label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self._label.setPixmap(pixmap)

    # --- Picking ---------------------------------------------------------------

    def mousePressEvent(self, event) -> None:
        """Select the topmost object under the cursor."""
        scene = self.application.scenes.active_scene
        if scene is None:
            return

        world_point = self._widget_to_world(event.position().x(), event.position().y())
        if world_point is None:
            return

        hits = self.application.physics.overlap_point(scene, world_point)
        if hits:
            # Last hit is the topmost, matching draw order.
            picked = hits[-1].game_object
            if picked is not None:
                self.object_picked.emit(picked.object_id)

    def _widget_to_world(self, x: float, y: float) -> Optional[Vector2]:
        """Convert a click in widget coordinates to world space.

        The rendered image is letterboxed to preserve aspect ratio, so the
        click has to be mapped back through that scaling before the camera
        can interpret it.
        """
        pixmap = self._label.pixmap()
        scene = self.application.scenes.active_scene
        if pixmap is None or pixmap.isNull() or scene is None:
            return None

        offset_x = (self._label.width() - pixmap.width()) / 2
        offset_y = (self._label.height() - pixmap.height()) / 2
        local_x = x - offset_x
        local_y = y - offset_y
        if not (0 <= local_x <= pixmap.width() and 0 <= local_y <= pixmap.height()):
            return None

        render_width, render_height = self.application.renderer.size
        screen_point = Vector2(
            local_x / pixmap.width() * render_width,
            local_y / pixmap.height() * render_height,
        )

        camera = self.application.render_system.find_active_camera(scene)
        camera.set_viewport_size(render_width, render_height)
        return camera.screen_to_world(screen_point)
