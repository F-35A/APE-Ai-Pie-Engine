"""Tests for the real pygame audio backend.

These run against SDL's dummy audio driver, so they exercise the actual
decoder and mixer without needing a sound device.
"""

import math
import struct
import wave

import pytest

from engine.audio.audio_backend import NO_CHANNEL

pygame = pytest.importorskip("pygame")


@pytest.fixture(scope="module")
def backend():
    import os

    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    from engine.audio.pygame_audio import create_pygame_audio_backend

    device = create_pygame_audio_backend()
    if not device.available:
        pytest.skip("no audio device available")
    yield device
    device.shutdown()


@pytest.fixture
def wav_file(tmp_path):
    path = tmp_path / "tone.wav"
    rate = 22050
    frames = bytearray()
    for index in range(rate // 4):
        frames += struct.pack("<h", int(16000 * math.sin(2 * math.pi * 440 * index / rate)))
    with wave.open(str(path), "w") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(bytes(frames))
    return path


def test_load_real_wav(backend, wav_file) -> None:
    clip = backend.load_clip(wav_file)
    assert clip.duration > 0
    assert clip.source_path == wav_file


def test_missing_file_raises(backend, tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        backend.load_clip(tmp_path / "ghost.wav")


def test_undecodable_file_raises(backend, tmp_path) -> None:
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"not audio data")
    with pytest.raises(ValueError):
        backend.load_clip(bad)


def test_play_returns_a_usable_channel_id(backend, wav_file) -> None:
    """Regression: a returned id must actually be stoppable.

    An earlier version returned NO_CHANNEL for every successful play, so
    sounds started but could never be stopped -- looping audio would run
    forever.
    """
    backend.stop_all()
    clip = backend.load_clip(wav_file)

    channel = backend.play_clip(clip, 1.0, loop=True)

    assert channel != NO_CHANNEL
    assert backend.is_channel_playing(channel) is True

    backend.stop_channel(channel)
    assert backend.is_channel_playing(channel) is False


def test_overlapping_sounds_get_distinct_channels(backend, wav_file) -> None:
    backend.stop_all()
    clip = backend.load_clip(wav_file)

    channels = [backend.play_clip(clip, 1.0, loop=True) for _ in range(4)]

    assert len(set(channels)) == 4
    backend.stop_all()


def test_exhausting_channels_returns_no_channel(backend, wav_file) -> None:
    """When every channel is busy, nothing already playing is cut off."""
    backend.stop_all()
    clip = backend.load_clip(wav_file)

    for _ in range(backend.channel_count):
        backend.play_clip(clip, 1.0, loop=True)

    assert backend.play_clip(clip, 1.0) == NO_CHANNEL
    backend.stop_all()


def test_stop_all_clears_channels(backend, wav_file) -> None:
    clip = backend.load_clip(wav_file)
    channel = backend.play_clip(clip, 1.0, loop=True)

    backend.stop_all()

    assert backend.is_channel_playing(channel) is False


def test_out_of_range_channel_is_safe(backend) -> None:
    backend.stop_channel(999)  # must not raise
    assert backend.is_channel_playing(999) is False
    assert backend.is_channel_playing(NO_CHANNEL) is False
