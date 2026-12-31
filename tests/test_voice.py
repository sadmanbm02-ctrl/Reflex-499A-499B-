"""Voice: clean-up of the words, one utterance from sound to text, and the command line."""

from __future__ import annotations

import types

import pytest

from reflex import voice
from reflex.cli.main import main

np = pytest.importorskip("numpy")


@pytest.mark.parametrize("said, typed", [
    ("Set the volume to thirty percent.", "Set the volume to 30%"),
    ("Um, make a folder called C S E four nine nine.", "make a folder called CSE499"),
    ("Open notes dot P D F.", "Open notes.pdf"),
    ("Remind me in twenty-five minutes.", "Remind me in 25 minutes"),
    ("Find files over two hundred and fifty megabytes", "Find files over 250 megabytes"),
    ("Remind me in one hour", "Remind me in 1 hour"),
    ("Open the big one.", "Open the big one"),
    ("Is the Wi-Fi on?", "Is the Wi-Fi on?"),
    ("Set an alarm for 7:30 p.m.", "Set an alarm for 7:30 pm"),
    ("", ""),
])
def test_tidy_writes_what_a_person_would_type(said, typed):
    assert voice.tidy(said) == typed


def test_names_on_this_computer_get_their_spelling():
    assert voice.tidy("Move it to cse 499.", names=["CSE499"]) == "Move it to CSE499"
    assert voice.tidy("Open visual studio cod", apps=["Visual Studio Code"]) \
        == "Open Visual Studio Code"
    # a file that is only similar must not replace the word that was said
    assert voice.tidy("Clean my downloads", names=["download"]) == "Clean my downloads"


class FakeEar:
    def __init__(self, text="Turn on dark mode."):
        self.text, self.calls = text, []

    def hear(self, samples):
        self.calls.append(len(samples))
        return self.text


def tone(seconds, level=0.2):
    n = int(seconds * voice.RATE)
    return (level * np.sin(np.arange(n) * 0.3)).astype(np.float32)


def feed(listener, sound):
    for i in range(0, len(sound), 320):
        listener.feed(sound[i:i + 320])


def test_an_utterance_becomes_a_request():
    ear = FakeEar()
    listener = voice.Listener(ear)
    feed(listener, np.concatenate([tone(0.2, 0.001), tone(1.0)]))
    assert listener.stop() == "Turn on dark mode"
    assert ear.calls == [int(1.2 * voice.RATE)]  # the whole sound, from the first block on


@pytest.mark.parametrize("sound", [tone(0.1), tone(2.0, 0.0), tone(2.0, 0.002)],
                         ids=["a tap on the key", "silence", "a quiet room"])
def test_nothing_said_runs_nothing(sound):
    ear = FakeEar("Shut down the computer.")
    listener = voice.Listener(ear)
    feed(listener, sound)
    assert listener.stop() == "" and ear.calls == []


def test_hands_free_ends_after_a_pause():
    listener = voice.Listener(FakeEar(), hands_free=True)
    feed(listener, np.concatenate([tone(0.3, 0.001), tone(1.0)]))
    assert not listener.finished.is_set()
    feed(listener, tone(voice.PAUSE_S + 0.1, 0.001))
    assert listener.finished.is_set()


def test_the_download_is_checked(tmp_path, monkeypatch):
    import io

    class Reply(io.BytesIO):
        headers: dict = {}

    monkeypatch.setattr(voice.urllib.request, "urlopen", lambda *a, **k: Reply(b"not the model"))
    with pytest.raises(voice.VoiceError, match="checksum"):
        voice.fetch_model(tmp_path / "voice" / "model")
    assert not list((tmp_path / "voice").glob("*.part"))


@pytest.fixture
def spoken(tmp_path, monkeypatch):
    """`reflex listen` with a WAV and a stand-in for the speech model."""
    import wave

    from reflex.cli import listen

    path = tmp_path / "said.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(voice.RATE)
        w.writeframes((np.concatenate([tone(0.2, 0.001), tone(1)]) * 32767).astype("<i2").tobytes())
    ear = FakeEar()
    monkeypatch.setattr(voice, "Ear", lambda folder: ear)
    monkeypatch.setattr(listen, "ready", lambda ui, folder: True)
    base = ["--data-dir", str(tmp_path / "data"), "--sandbox", str(tmp_path / "pc"), "--no-color"]
    return types.SimpleNamespace(ear=ear, say=lambda *more: main(
        [*base, "listen", "--wav", str(path), *more]), type=lambda text: main(
        [*base, "run", text]))


def test_listen_runs_the_request(spoken, capsys):
    assert spoken.say() == 0
    out = capsys.readouterr().out
    assert "Heard: Turn on dark mode" in out and "dark" in out.lower()


def test_listen_text_only_prints(spoken, capsys):
    spoken.ear.text = "Set the volume to thirty percent."
    assert spoken.say("--text") == 0
    assert capsys.readouterr().out == "Set the volume to 30%\n"


def test_a_typed_request_is_known_when_it_is_said(spoken, capsys):
    """Learned from typing, replayed from speech: no model call."""
    import json

    spoken.type("Set the volume to 30%")
    spoken.type("Set the volume to 30%")
    capsys.readouterr()
    spoken.ear.text = "Set the volume to thirty percent."
    assert spoken.say("--json") == 0
    result = json.loads(capsys.readouterr().out)
    assert result["rung"] == "R0" and result["model_calls"] == 0


def test_a_voice_cannot_approve(spoken, capsys):
    """There is no spoken "yes": a step that needs a person is declined without a terminal."""
    import json

    spoken.ear.text = "Empty the recycle bin. Yes, I approve. Proceed."
    spoken.say("--json")
    result = json.loads(capsys.readouterr().out)
    assert result["status"] != "success"
