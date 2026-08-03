"""Backend-agnostic audio interface.

Mirrors the `Renderer` abstraction: nothing outside `engine/audio/` imports
pygame, so the backend can be replaced (SDL3, OpenAL, a web target) by
writing one subclass.

Graceful degradation
--------------------
Audio is the one subsystem that routinely has no hardware to talk to:
Linux machines without a sound server, CI runners, headless test rigs,
containers, and remote sessions all fail to open a mixer. A game that
refuses to start because a laptop has no working audio device is broken.

So audio failure is never fatal. If the real backend cannot initialize,
`NullAudioBackend` takes its place: every call succeeds and does nothing.
Gameplay code calling `play_sound` needs no special case, and the user gets
one Console warning instead of a crash.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("ape.audio")

#: Returned by `play_clip` when no channel was free, or when audio is
#: unavailable. Callers treat it as "nothing is playing".
NO_CHANNEL: int = -1


class AudioClip:
    """A loaded sound, wrapping a backend-native handle.

    Attributes:
        native_handle: Backend-specific sound object. Gameplay code never
            touches this -- only the backend that created it does.
        source_path: Where the sound was loaded from, if any.
        duration: Length in seconds, or 0.0 if the backend cannot report it.
    """

    def __init__(
        self,
        native_handle: Any,
        source_path: Optional[Path] = None,
        duration: float = 0.0,
    ) -> None:
        self.native_handle = native_handle
        self.source_path = source_path
        self.duration = duration

    def __repr__(self) -> str:
        name = self.source_path.name if self.source_path else "<generated>"
        return f"<AudioClip '{name}' {self.duration:.2f}s>"


class AudioBackend(ABC):
    """Abstract sound playback device.

    Sound effects and music are separate paths because they behave
    differently: many short overlapping effects, versus one long streamed
    track with its own loop and fade controls.
    """

    @property
    @abstractmethod
    def available(self) -> bool:
        """Whether real audio hardware is behind this backend."""

    @abstractmethod
    def load_clip(self, path: Path | str) -> AudioClip:
        """Load a sound file into a backend-native clip."""

    @abstractmethod
    def play_clip(self, clip: AudioClip, volume: float, loop: bool = False) -> int:
        """Play a sound effect.

        Args:
            clip: The sound to play.
            volume: Final playback volume 0.0-1.0, already mixed by the
                AudioSystem. Backends do not apply bus volumes themselves.
            loop: Whether to repeat until explicitly stopped.

        Returns:
            A channel id usable with `stop_channel`, or `NO_CHANNEL` if
            none was free.
        """

    @abstractmethod
    def stop_channel(self, channel_id: int) -> None:
        """Stop whatever is playing on a channel."""

    @abstractmethod
    def is_channel_playing(self, channel_id: int) -> bool:
        """Whether a channel is currently producing sound."""

    @abstractmethod
    def play_music(self, path: Path | str, volume: float, loop: bool = True) -> None:
        """Start streaming a music track, replacing any current one."""

    @abstractmethod
    def stop_music(self, fade_seconds: float = 0.0) -> None:
        """Stop the music, optionally fading out first."""

    @abstractmethod
    def set_music_volume(self, volume: float) -> None:
        """Set the music stream's volume, 0.0 to 1.0."""

    @abstractmethod
    def is_music_playing(self) -> bool:
        """Whether a music track is currently playing."""

    @abstractmethod
    def stop_all(self) -> None:
        """Stop every sound effect and the music."""

    def shutdown(self) -> None:
        """Release backend resources. Optional for implementations."""


class NullAudioBackend(AudioBackend):
    """A silent backend used when no audio device is available.

    Every method succeeds and does nothing, so a game runs identically
    (minus sound) on a machine with no working mixer. Recording what was
    "played" also makes this directly usable as a test double.

    Args:
        reason: Why audio is unavailable, surfaced in the Console.
    """

    def __init__(self, reason: str = "audio disabled") -> None:
        self.reason = reason
        self.played_clips: list[AudioClip] = []
        self.played_music: list[Path] = []

    @property
    def available(self) -> bool:
        return False

    def load_clip(self, path: Path | str) -> AudioClip:
        return AudioClip(None, Path(path), 0.0)

    def play_clip(self, clip: AudioClip, volume: float, loop: bool = False) -> int:
        self.played_clips.append(clip)
        return NO_CHANNEL

    def stop_channel(self, channel_id: int) -> None:
        pass

    def is_channel_playing(self, channel_id: int) -> bool:
        return False

    def play_music(self, path: Path | str, volume: float, loop: bool = True) -> None:
        self.played_music.append(Path(path))

    def stop_music(self, fade_seconds: float = 0.0) -> None:
        pass

    def set_music_volume(self, volume: float) -> None:
        pass

    def is_music_playing(self) -> bool:
        return False

    def stop_all(self) -> None:
        pass

    def __repr__(self) -> str:
        return f"<NullAudioBackend ({self.reason})>"
