"""pygame-ce mixer implementation of `AudioBackend`.

The only audio module that imports pygame.

Initialization is allowed to fail. `create_pygame_audio_backend` returns a
`NullAudioBackend` instead of raising when no device can be opened, which
is the common case on CI runners, containers, and machines with no sound
server. Callers get a working object either way.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pygame

from engine.audio.audio_backend import (
    NO_CHANNEL,
    AudioBackend,
    AudioClip,
    NullAudioBackend,
)

logger = logging.getLogger("ape.audio")

#: Number of simultaneous sound effects. 16 is generous for a 2D game and
#: keeps memory modest; when all are busy the quietest is not stolen --
#: `play_clip` simply reports NO_CHANNEL rather than cutting off a sound
#: the player is already hearing.
DEFAULT_CHANNEL_COUNT: int = 16


class PygameAudioBackend(AudioBackend):
    """Plays audio through pygame-ce's mixer.

    Args:
        channel_count: How many sound effects may overlap.

    Raises:
        RuntimeError: If the mixer cannot be initialized. Prefer
            `create_pygame_audio_backend`, which handles this for you.
    """

    def __init__(self, channel_count: int = DEFAULT_CHANNEL_COUNT) -> None:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
        except pygame.error as exc:
            raise RuntimeError(f"Could not initialize the audio mixer: {exc}") from exc

        pygame.mixer.set_num_channels(channel_count)
        self.channel_count = channel_count

    @property
    def available(self) -> bool:
        return pygame.mixer.get_init() is not None

    def load_clip(self, path: Path | str) -> AudioClip:
        """Load a sound file.

        Raises:
            FileNotFoundError: If the file does not exist.
            ValueError: If the file exists but cannot be decoded.
        """
        file_path = Path(path)
        if not file_path.is_file():
            raise FileNotFoundError(f"No audio file at {file_path}")
        try:
            sound = pygame.mixer.Sound(str(file_path))
        except pygame.error as exc:
            raise ValueError(f"Could not load audio {file_path}: {exc}") from exc
        return AudioClip(sound, file_path, sound.get_length())

    def play_clip(self, clip: AudioClip, volume: float, loop: bool = False) -> int:
        """Play on the first idle channel, returning its index.

        Channels are claimed by index rather than via
        `pygame.mixer.find_channel()`, because that returns a Channel
        object with no reliable way back to its index -- so the caller
        would get a sound they could never stop. Scanning for the first
        idle index gives an id that `stop_channel` can actually use.
        """
        if clip.native_handle is None:
            return NO_CHANNEL

        channel_id = self._find_idle_channel()
        if channel_id == NO_CHANNEL:
            return NO_CHANNEL

        clip.native_handle.set_volume(max(0.0, min(1.0, volume)))
        pygame.mixer.Channel(channel_id).play(clip.native_handle, loops=-1 if loop else 0)
        return channel_id

    def _find_idle_channel(self) -> int:
        """Index of the first channel not currently playing, or NO_CHANNEL.

        When every channel is busy, nothing is stolen: cutting off a sound
        the player is already hearing is more noticeable than dropping a
        new one.
        """
        for index in range(self.channel_count):
            if not pygame.mixer.Channel(index).get_busy():
                return index
        return NO_CHANNEL

    def stop_channel(self, channel_id: int) -> None:
        channel = self._channel_by_id(channel_id)
        if channel is not None:
            channel.stop()

    def is_channel_playing(self, channel_id: int) -> bool:
        channel = self._channel_by_id(channel_id)
        return bool(channel and channel.get_busy())

    def play_music(self, path: Path | str, volume: float, loop: bool = True) -> None:
        file_path = Path(path)
        if not file_path.is_file():
            raise FileNotFoundError(f"No music file at {file_path}")
        try:
            pygame.mixer.music.load(str(file_path))
            pygame.mixer.music.set_volume(max(0.0, min(1.0, volume)))
            pygame.mixer.music.play(loops=-1 if loop else 0)
        except pygame.error as exc:
            raise ValueError(f"Could not play music {file_path}: {exc}") from exc

    def stop_music(self, fade_seconds: float = 0.0) -> None:
        if fade_seconds > 0:
            pygame.mixer.music.fadeout(int(fade_seconds * 1000))
        else:
            pygame.mixer.music.stop()

    def set_music_volume(self, volume: float) -> None:
        pygame.mixer.music.set_volume(max(0.0, min(1.0, volume)))

    def is_music_playing(self) -> bool:
        return bool(pygame.mixer.music.get_busy())

    def stop_all(self) -> None:
        pygame.mixer.stop()
        pygame.mixer.music.stop()

    def shutdown(self) -> None:
        if pygame.mixer.get_init():
            pygame.mixer.quit()

    # --- Channel id mapping -------------------------------------------------
    #
    # The AudioBackend interface deals in plain integer ids so it stays
    # backend-neutral; pygame works in Channel objects. Since channels are
    # claimed by index in `play_clip`, converting back is a bounds check.

    def _channel_by_id(self, channel_id: int):
        if channel_id < 0 or channel_id >= self.channel_count:
            return None
        return pygame.mixer.Channel(channel_id)


def create_pygame_audio_backend(
    channel_count: int = DEFAULT_CHANNEL_COUNT,
) -> AudioBackend:
    """Build a pygame audio backend, falling back to silence on failure.

    Never raises: a machine with no sound device gets a `NullAudioBackend`
    and one warning, not a crash.
    """
    try:
        backend = PygameAudioBackend(channel_count)
    except RuntimeError as exc:
        logger.warning("Audio unavailable, running silently: %s", exc)
        return NullAudioBackend(str(exc))
    if not backend.available:
        return NullAudioBackend("mixer reported no device")
    return backend
