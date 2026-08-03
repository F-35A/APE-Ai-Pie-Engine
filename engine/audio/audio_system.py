"""AudioSystem: volume buses and the play API user scripts call.

Sits between gameplay code and the backend, and owns the one thing every
game needs and no backend provides: **volume buses**.

    final volume = clip volume x bus volume x master volume

Three buses -- master, sfx, music -- because that is exactly the set an
options menu needs ("Master / Sound / Music" sliders), and because muting
effects without muting music is a requirement every game hits eventually.
Doing this here rather than in each backend means bus behavior is identical
regardless of backend, and testable without any audio device.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from engine.audio.audio_backend import NO_CHANNEL, AudioBackend, AudioClip, NullAudioBackend
from engine.resources.resource_manager import ResourceManager

logger = logging.getLogger("ape.audio")


def _clamp01(value: float) -> float:
    """Clamp to the 0.0-1.0 range volumes must stay within."""
    return max(0.0, min(1.0, float(value)))


class AudioSystem:
    """Plays sounds and music through volume buses.

    Args:
        backend: The playback device. Defaults to silence.
        resources: Used to resolve project-relative paths and cache clips.
    """

    def __init__(
        self,
        backend: Optional[AudioBackend] = None,
        resources: Optional[ResourceManager] = None,
    ) -> None:
        self.backend: AudioBackend = backend or NullAudioBackend()
        self.resources = resources

        self._master_volume: float = 1.0
        self._sfx_volume: float = 1.0
        self._music_volume: float = 1.0
        self.muted: bool = False

        self.current_music: Optional[str] = None

    # --- Volume buses --------------------------------------------------------

    @property
    def master_volume(self) -> float:
        """Overall volume, applied to both effects and music."""
        return self._master_volume

    @master_volume.setter
    def master_volume(self, value: float) -> None:
        self._master_volume = _clamp01(value)
        self._push_music_volume()

    @property
    def sfx_volume(self) -> float:
        """Sound effect bus volume."""
        return self._sfx_volume

    @sfx_volume.setter
    def sfx_volume(self, value: float) -> None:
        self._sfx_volume = _clamp01(value)

    @property
    def music_volume(self) -> float:
        """Music bus volume."""
        return self._music_volume

    @music_volume.setter
    def music_volume(self, value: float) -> None:
        self._music_volume = _clamp01(value)
        self._push_music_volume()

    def effective_sfx_volume(self, clip_volume: float = 1.0) -> float:
        """Final volume for a sound effect after all buses and mute."""
        if self.muted:
            return 0.0
        return _clamp01(clip_volume) * self._sfx_volume * self._master_volume

    def effective_music_volume(self) -> float:
        """Final volume for music after all buses and mute."""
        if self.muted:
            return 0.0
        return self._music_volume * self._master_volume

    def set_muted(self, muted: bool) -> None:
        """Mute or unmute everything, preserving individual bus settings.

        Restoring exact slider positions after unmuting is why this is a
        separate flag rather than setting master volume to zero.
        """
        self.muted = muted
        self._push_music_volume()

    def _push_music_volume(self) -> None:
        """Re-apply music volume to the backend after any bus change."""
        self.backend.set_music_volume(self.effective_music_volume())

    # --- Sound effects -------------------------------------------------------

    def play_sound(
        self, clip_path: str, volume: float = 1.0, loop: bool = False
    ) -> int:
        """Play a sound effect by project-relative path.

        Returns a channel id, or `NO_CHANNEL` if the clip is missing or no
        channel was free. A missing sound file is never fatal: it logs and
        returns quietly, because a broken asset path should not stop a game.
        """
        clip = self._load(clip_path)
        if clip is None:
            return NO_CHANNEL
        return self.backend.play_clip(clip, self.effective_sfx_volume(volume), loop)

    def play_clip(self, clip: AudioClip, volume: float = 1.0, loop: bool = False) -> int:
        """Play an already-loaded clip."""
        return self.backend.play_clip(clip, self.effective_sfx_volume(volume), loop)

    def stop_channel(self, channel_id: int) -> None:
        """Stop a sound effect started by `play_sound`."""
        if channel_id != NO_CHANNEL:
            self.backend.stop_channel(channel_id)

    def is_playing(self, channel_id: int) -> bool:
        """Whether a channel is still producing sound."""
        if channel_id == NO_CHANNEL:
            return False
        return self.backend.is_channel_playing(channel_id)

    def _load(self, clip_path: str) -> Optional[AudioClip]:
        if not clip_path:
            return None
        if self.resources is not None:
            return self.resources.load_audio_clip(clip_path)
        try:
            return self.backend.load_clip(clip_path)
        except (FileNotFoundError, ValueError) as exc:
            logger.warning("Could not load sound '%s': %s", clip_path, exc)
            return None

    # --- Music ---------------------------------------------------------------

    def play_music(self, music_path: str, loop: bool = True) -> bool:
        """Stream a music track, replacing any current one.

        Returns True if playback started. Music is streamed rather than
        loaded into the clip cache, since tracks are large and only one
        plays at a time.
        """
        if not music_path:
            return False
        absolute = (
            self.resources.resolve(music_path) if self.resources else Path(music_path)
        )
        try:
            self.backend.play_music(absolute, self.effective_music_volume(), loop)
        except (FileNotFoundError, ValueError) as exc:
            logger.warning("Could not play music '%s': %s", music_path, exc)
            return False
        self.current_music = music_path
        return True

    def stop_music(self, fade_seconds: float = 0.0) -> None:
        """Stop the music, optionally fading out over `fade_seconds`."""
        self.backend.stop_music(fade_seconds)
        self.current_music = None

    def is_music_playing(self) -> bool:
        """Whether music is currently playing."""
        return self.backend.is_music_playing()

    # --- Lifecycle -----------------------------------------------------------

    def stop_all(self) -> None:
        """Stop every sound and the music. Called on scene change and quit."""
        self.backend.stop_all()
        self.current_music = None

    def shutdown(self) -> None:
        """Stop everything and release the backend."""
        self.stop_all()
        self.backend.shutdown()

    @property
    def available(self) -> bool:
        """Whether real audio hardware is present."""
        return self.backend.available

    def __repr__(self) -> str:
        return (
            f"<AudioSystem master={self._master_volume:.2f} "
            f"sfx={self._sfx_volume:.2f} music={self._music_volume:.2f}"
            f"{' MUTED' if self.muted else ''}>"
        )
