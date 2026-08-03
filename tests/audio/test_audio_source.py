import pytest

from engine.audio.audio_backend import NO_CHANNEL
from engine.audio.audio_system import AudioSystem
from engine.components.audio_source import AudioSource
from engine.scene.scene import Scene
from tests.audio.test_audio_system import RecordingBackend


@pytest.fixture
def scene_with_audio():
    backend = RecordingBackend()
    audio = AudioSystem(backend)
    scene = Scene("Test")
    scene.audio = audio
    return scene, audio, backend


def test_defaults() -> None:
    source = AudioSource()
    assert source.clip_path == ""
    assert source.volume == 1.0
    assert source.loop is False
    assert source.play_on_start is False


def test_play_on_start_fires_automatically(scene_with_audio) -> None:
    scene, _, backend = scene_with_audio
    obj = scene.create_object("Ambience")
    obj.add_component(AudioSource(clip_path="hum.wav", play_on_start=True))

    scene.update(0.016)

    assert len(backend.play_calls) == 1


def test_no_play_on_start_stays_silent(scene_with_audio) -> None:
    scene, _, backend = scene_with_audio
    obj = scene.create_object("Jump")
    obj.add_component(AudioSource(clip_path="jump.wav"))

    scene.update(0.016)

    assert backend.play_calls == []


def test_manual_play_and_stop(scene_with_audio) -> None:
    scene, _, backend = scene_with_audio
    obj = scene.create_object("Jump")
    source = AudioSource(clip_path="jump.wav")
    obj.add_component(source)

    assert source.play() is True
    assert source.is_playing is True

    source.stop()
    assert source.is_playing is False


def test_source_volume_is_applied(scene_with_audio) -> None:
    scene, audio, backend = scene_with_audio
    audio.master_volume = 0.5
    obj = scene.create_object("Quiet")
    obj.add_component(AudioSource(clip_path="jump.wav", volume=0.4)).play()

    _, volume, _ = backend.play_calls[0]
    assert volume == pytest.approx(0.2)


def test_destroying_object_stops_looping_sound(scene_with_audio) -> None:
    """A destroyed ambient object must not keep playing forever."""
    scene, _, backend = scene_with_audio
    obj = scene.create_object("Ambience")
    source = AudioSource(clip_path="hum.wav", loop=True, play_on_start=True)
    obj.add_component(source)
    scene.update(0.016)

    channel = source._channel
    obj.destroy()

    assert channel in backend.stopped_channels


def test_source_without_audio_system_is_safe() -> None:
    """A scene used standalone (e.g. in tests) has no AudioSystem."""
    scene = Scene("NoAudio")
    obj = scene.create_object("Jump")
    source = AudioSource(clip_path="jump.wav", play_on_start=True)
    obj.add_component(source)

    scene.update(0.016)  # must not raise

    assert source.play() is False
    assert source.is_playing is False


def test_empty_clip_path_does_nothing(scene_with_audio) -> None:
    scene, _, backend = scene_with_audio
    obj = scene.create_object("Empty")
    source = AudioSource(play_on_start=True)
    obj.add_component(source)

    scene.update(0.016)

    assert backend.play_calls == []
    assert source._channel == NO_CHANNEL


def test_serialization_round_trip() -> None:
    source = AudioSource(clip_path="assets/jump.wav", volume=0.6, loop=True,
                         play_on_start=True)
    data = source.to_dict()

    assert data["type"] == "AudioSource"
    assert "_channel" not in data["properties"]  # runtime state is not saved

    restored = AudioSource()
    restored.apply_dict(data)

    assert restored.clip_path == "assets/jump.wav"
    assert restored.volume == 0.6
    assert restored.loop is True
    assert restored.play_on_start is True
