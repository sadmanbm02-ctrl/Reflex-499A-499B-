"""Voice: clean-up of the words, one utterance from sound to text, and the command line."""

from __future__ import annotations

import sys
import types
import urllib.request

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
    ("Wake me at three thirty PM", "Wake me at 3:30 pm"),
    ("Remind me at 1130 a.m.", "Remind me at 11:30 am"),
    ("Open CSE four ninety nine", "Open CSE 499"),
    ("Show files from twenty twenty seven", "Show files from 2027"),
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


def test_somebody_who_speaks_before_the_microphone_is_open_is_heard():
    listener = voice.Listener(FakeEar())
    feed(listener, tone(1))  # loud from the first block on
    assert listener.stop() == "Turn on dark mode"


def test_hands_free_ends_after_a_pause():
    listener = voice.Listener(FakeEar(), hands_free=True)
    feed(listener, np.concatenate([tone(0.3, 0.001), tone(1.0)]))
    assert not listener.finished.is_set()
    feed(listener, tone(voice.PAUSE_S + 0.1, 0.001))
    assert listener.finished.is_set()


@pytest.fixture
def download(tmp_path, monkeypatch):
    """A small archive in place of the real one."""
    import hashlib
    import io
    import tarfile

    class Reply(io.BytesIO):
        headers: dict = {}

    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:bz2") as tar:
        for name in ("m/encoder.int8.onnx", "m/tokens.txt", "m/README.md", "../../tokens.exe"):
            info = tarfile.TarInfo(name)
            info.size = 4
            tar.addfile(info, io.BytesIO(b"data"))
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: Reply(packed.getvalue()))
    monkeypatch.setitem(voice.MODEL, "sha256", hashlib.sha256(packed.getvalue()).hexdigest())
    return tmp_path / "voice" / "model"


def test_the_download_is_unpacked_by_plain_name(download):
    voice.fetch_model(download)
    assert [p.name for p in download.parent.iterdir()] == ["model"]  # nothing left over
    assert sorted(p.name for p in download.iterdir()) == ["encoder.int8.onnx", "tokens.exe",
                                                          "tokens.txt"]
    assert not list(download.parent.parent.glob("tokens*"))  # "../.." was not followed


def test_a_download_with_another_checksum_is_thrown_away(download, monkeypatch):
    monkeypatch.setitem(voice.MODEL, "sha256", "0" * 64)
    with pytest.raises(voice.VoiceError, match="checksum"):
        voice.fetch_model(download)
    assert list(download.parent.iterdir()) == []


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


@pytest.mark.parametrize("error, advice", [
    ('ImportError("No module named sounddevice")', 'pip install -e ".[voice]"'),
    ('OSError("PortAudio library not found")', "sudo apt install libportaudio2")])
def test_a_missing_sound_library_is_named_before_any_download(error, advice, tmp_path,
                                                              monkeypatch, capsys):
    (tmp_path / "sounddevice.py").write_text(f"raise {error}", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "sounddevice", raising=False)
    assert main(["--sandbox", str(tmp_path / "box"), "listen"]) == 1
    shown = capsys.readouterr().out
    assert advice in shown and "MB" not in shown
