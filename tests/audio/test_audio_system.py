from pathlib import Path

import pytest

from engine.audio.audio_backend import NO_CHANNEL, AudioBackend, AudioClip, NullAudioBackend
from engine.audio.audio_system import AudioSystem
from engine.resources.resource_manager import ResourceManager


class RecordingBackend(AudioBackend):
    """Records calls and the exact volumes it was asked for."""

    def __init__(self, available: bool = True) -> None:
        self._available = available
        self.play_calls: list[tuple[AudioClip, float, bool]] = []
        self.music_calls: list[tuple[Path, float, bool]] = []
        self.music_volumes: list[float] = []
        self.stopped_channels: list[int] = []
        self.stop_all_count = 0
        self.playing_music = False
        self._next_channel = 0
        self.missing: set[str] = set()

    @property
    def available(self) -> bool:
        return self._available

    def load_clip(self, path):
        if Path(path).name in self.missing:
            raise FileNotFoundError(path)
        return AudioClip(object(), Path(path), 1.5)

    def play_clip(self, clip, volume, loop=False):
        self.play_calls.append((clip, volume, loop))
        self._next_channel += 1
        return self._next_channel

    def stop_channel(self, channel_id):
        self.stopped_channels.append(channel_id)

    def is_channel_playing(self, channel_id):
        return channel_id in [c for c in range(1, self._next_channel + 1)] and \
            channel_id not in self.stopped_channels

    def play_music(self, path, volume, loop=True):
        if Path(path).name in self.missing:
            raise FileNotFoundError(path)
        self.music_calls.append((Path(path), volume, loop))
        self.playing_music = True

    def stop_music(self, fade_seconds=0.0):
        self.playing_music = False

    def set_music_volume(self, volume):
        self.music_volumes.append(volume)

    def is_music_playing(self):
        return self.playing_music

    def stop_all(self):
        self.stop_all_count += 1
        self.playing_music = False


@pytest.fixture
def system():
    backend = RecordingBackend()
    return AudioSystem(backend), backend


# --- Volume buses ------------------------------------------------------------


def test_default_volumes_are_full(system) -> None:
    audio, _ = system
    assert audio.effective_sfx_volume() == 1.0
    assert audio.effective_music_volume() == 1.0


def test_buses_multiply(system) -> None:
    audio, _ = system
    audio.master_volume = 0.5
    audio.sfx_volume = 0.5

    # clip 0.5 x sfx 0.5 x master 0.5
    assert audio.effective_sfx_volume(0.5) == pytest.approx(0.125)


def test_sfx_bus_does_not_affect_music(system) -> None:
    """Muting effects must leave music alone -- a real options-menu need."""
    audio, _ = system
    audio.sfx_volume = 0.0

    assert audio.effective_sfx_volume() == 0.0
    assert audio.effective_music_volume() == 1.0


def test_volumes_are_clamped(system) -> None:
    audio, _ = system
    audio.master_volume = 5.0
    audio.sfx_volume = -3.0

    assert audio.master_volume == 1.0
    assert audio.sfx_volume == 0.0


def test_mute_silences_everything(system) -> None:
    audio, _ = system
    audio.set_muted(True)

    assert audio.effective_sfx_volume() == 0.0
    assert audio.effective_music_volume() == 0.0


def test_unmute_restores_previous_sliders(system) -> None:
    """Mute must not destroy the user's volume settings."""
    audio, _ = system
    audio.master_volume = 0.7
    audio.sfx_volume = 0.3

    audio.set_muted(True)
    audio.set_muted(False)

    assert audio.master_volume == 0.7
    assert audio.sfx_volume == 0.3
    assert audio.effective_sfx_volume() == pytest.approx(0.21)


def test_music_volume_is_pushed_to_backend_on_change(system) -> None:
    audio, backend = system
    audio.music_volume = 0.25

    assert backend.music_volumes[-1] == pytest.approx(0.25)


# --- Sound effects -----------------------------------------------------------


def test_play_sound_applies_mixed_volume(system) -> None:
    audio, backend = system
    audio.master_volume = 0.5

    audio.play_sound("jump.wav", volume=0.4)

    _, volume, _ = backend.play_calls[0]
    assert volume == pytest.approx(0.2)


def test_play_sound_returns_channel(system) -> None:
    audio, _ = system
    channel = audio.play_sound("jump.wav")

    assert channel != NO_CHANNEL
    assert audio.is_playing(channel) is True


def test_stop_channel(system) -> None:
    audio, backend = system
    channel = audio.play_sound("jump.wav")
    audio.stop_channel(channel)

    assert channel in backend.stopped_channels
    assert audio.is_playing(channel) is False


def test_missing_sound_is_not_fatal(system) -> None:
    """A typo in an asset path must not crash the game."""
    audio, backend = system
    backend.missing.add("ghost.wav")

    assert audio.play_sound("ghost.wav") == NO_CHANNEL


def test_empty_path_plays_nothing(system) -> None:
    audio, backend = system
    assert audio.play_sound("") == NO_CHANNEL
    assert backend.play_calls == []


def test_loop_flag_is_forwarded(system) -> None:
    audio, backend = system
    audio.play_sound("ambience.wav", loop=True)

    assert backend.play_calls[0][2] is True


# --- Music -------------------------------------------------------------------


def test_play_music_tracks_current(system) -> None:
    audio, backend = system
    assert audio.play_music("theme.ogg") is True
    assert audio.current_music == "theme.ogg"
    assert audio.is_music_playing() is True


def test_stop_music_clears_current(system) -> None:
    audio, _ = system
    audio.play_music("theme.ogg")
    audio.stop_music()

    assert audio.current_music is None
    assert audio.is_music_playing() is False


def test_missing_music_is_not_fatal(system) -> None:
    audio, backend = system
    backend.missing.add("ghost.ogg")

    assert audio.play_music("ghost.ogg") is False
    assert audio.current_music is None


def test_music_uses_music_bus(system) -> None:
    audio, backend = system
    audio.music_volume = 0.5
    audio.master_volume = 0.5
    audio.play_music("theme.ogg")

    assert backend.music_calls[0][1] == pytest.approx(0.25)


# --- Graceful degradation ----------------------------------------------------


def test_null_backend_never_raises() -> None:
    """A machine with no sound device must run the game normally."""
    audio = AudioSystem(NullAudioBackend("no device"))

    assert audio.available is False
    assert audio.play_sound("jump.wav") == NO_CHANNEL
    assert audio.play_music("theme.ogg") is True
    audio.stop_music()
    audio.stop_all()
    audio.shutdown()


def test_default_system_is_silent_but_functional() -> None:
    audio = AudioSystem()
    assert audio.available is False
    assert audio.play_sound("anything.wav") == NO_CHANNEL


def test_stop_all(system) -> None:
    audio, backend = system
    audio.play_music("theme.ogg")
    audio.stop_all()

    assert backend.stop_all_count == 1
    assert audio.current_music is None


# --- ResourceManager integration ---------------------------------------------


def test_clips_are_cached(tmp_path) -> None:
    class CountingBackend(RecordingBackend):
        def __init__(self):
            super().__init__()
            self.loads = 0

        def load_clip(self, path):
            self.loads += 1
            return super().load_clip(path)

    backend = CountingBackend()
    resources = ResourceManager(tmp_path, None, backend)
    audio = AudioSystem(backend, resources)

    audio.play_sound("jump.wav")
    audio.play_sound("jump.wav")

    assert backend.loads == 1  # the same effect plays hundreds of times


def test_failed_clip_is_not_retried_every_frame(tmp_path) -> None:
    class CountingBackend(RecordingBackend):
        def __init__(self):
            super().__init__()
            self.attempts = 0

        def load_clip(self, path):
            self.attempts += 1
            raise FileNotFoundError(path)

    backend = CountingBackend()
    resources = ResourceManager(tmp_path, None, backend)
    audio = AudioSystem(backend, resources)

    for _ in range(10):
        audio.play_sound("missing.wav")

    assert backend.attempts == 1


def test_clear_cache_drops_audio(tmp_path) -> None:
    backend = RecordingBackend()
    resources = ResourceManager(tmp_path, None, backend)

    resources.load_audio_clip("jump.wav")
    assert resources.is_cached("jump.wav") is True

    resources.clear_cache()
    assert resources.is_cached("jump.wav") is False


def test_manager_without_audio_backend_is_safe(tmp_path) -> None:
    resources = ResourceManager(tmp_path, None, None)
    assert resources.load_audio_clip("jump.wav") is None
