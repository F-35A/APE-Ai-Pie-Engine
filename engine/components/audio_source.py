"""AudioSource component: attaches a sound to a GameObject.

The component-shaped way to play audio, so a beginner can add sound in the
Inspector without writing code -- tick `play_on_start`, pick a clip, done.
Scripts can still call `play()` and `stop()` directly for timed effects.

Like `SpriteRenderer`, this holds *data* and delegates the actual work to a
system (`AudioSystem`). The clip **path** is what gets serialized, not the
loaded clip, so scene files stay portable and readable.

The AudioSystem is located through the scene rather than passed in, because
requiring constructor plumbing would break the "add a component in the
Inspector and it works" flow this component exists to provide.
"""

from __future__ import annotations

from typing import Any, Optional

from engine.audio.audio_backend import NO_CHANNEL
from engine.components.component import Component
from engine.components.registry import component_registry


@component_registry.register
class AudioSource(Component):
    """Plays a sound clip attached to a GameObject.

    Attributes:
        clip_path: Project-relative path to the sound, e.g. "assets/jump.wav".
        volume: Per-source volume 0.0-1.0, multiplied by the sfx and master
            buses.
        loop: Whether the sound repeats until stopped.
        play_on_start: Play automatically when the object first becomes
            active. The usual choice for ambient loops.
    """

    serialized_fields = ("clip_path", "volume", "loop", "play_on_start")

    def __init__(
        self,
        clip_path: str = "",
        volume: float = 1.0,
        loop: bool = False,
        play_on_start: bool = False,
    ) -> None:
        super().__init__()
        self.clip_path: str = clip_path
        self.volume: float = volume
        self.loop: bool = loop
        self.play_on_start: bool = play_on_start

        #: Channel currently playing this source, or NO_CHANNEL. Runtime
        #: state, deliberately not serialized.
        self._channel: int = NO_CHANNEL

    # --- Audio system lookup -------------------------------------------------

    @property
    def audio(self) -> Optional[Any]:
        """The AudioSystem for this scene, or None if unavailable."""
        if self.game_object is None or self.game_object.scene is None:
            return None
        return getattr(self.game_object.scene, "audio", None)

    # --- Lifecycle -----------------------------------------------------------

    def start(self) -> None:
        if self.play_on_start:
            self.play()

    def on_destroy(self) -> None:
        """Stop this source's sound when its GameObject goes away.

        Without this, destroying a looping ambient object would leave its
        sound playing forever.
        """
        self.stop()

    # --- Playback ------------------------------------------------------------

    def play(self) -> bool:
        """Play the clip. Returns True if playback started.

        Safe to call when audio is unavailable or the clip is missing; it
        returns False rather than raising.
        """
        audio = self.audio
        if audio is None or not self.clip_path:
            return False
        self._channel = audio.play_sound(self.clip_path, self.volume, self.loop)
        return self._channel != NO_CHANNEL

    def stop(self) -> None:
        """Stop this source if it is playing."""
        audio = self.audio
        if audio is not None and self._channel != NO_CHANNEL:
            audio.stop_channel(self._channel)
        self._channel = NO_CHANNEL

    @property
    def is_playing(self) -> bool:
        """Whether this source is currently producing sound."""
        audio = self.audio
        if audio is None:
            return False
        return audio.is_playing(self._channel)

    def __repr__(self) -> str:
        return f"<AudioSource '{self.clip_path or '<none>'}'>"
