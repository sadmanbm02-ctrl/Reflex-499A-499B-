"""
``reflex listen`` - say one request, stop talking, and it runs. ``reflex shell`` uses the
same function when Enter is pressed on an empty line.

A terminal does not report when a key is let go, so there is no hold-to-talk here:
listening ends after a short silence, or with Enter.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

from reflex import voice
from reflex.cli.display import Display

SENTENCES = (  # `reflex listen --check`: read these aloud and see how well you are heard
    "Set the volume to 35 percent", "Turn on dark mode", "Open Google Chrome",
    "Create a folder called projects on the desktop", "My internet is not working",
    "Move every PDF from Downloads to Documents", "Why is my laptop so slow",
    "Take a screenshot", "Remind me to call home in 20 minutes", "Mute the sound",
    "Find files larger than 500 megabytes", "Close Notepad", "What is my IP address",
    "Rename notes dot txt to meeting dot txt", "Lock the screen", "Undo that",
    "Zip the folder called reports", "Set the brightness to 80 percent",
    "Show me the five biggest files", "Turn off the Wi-Fi")


def _enter_pressed() -> bool:
    if not sys.stdin or not sys.stdin.isatty():
        return False
    try:
        import msvcrt

        return msvcrt.kbhit() and msvcrt.getwch() in "\r\n"
    except ImportError:
        import select

        return bool(select.select([sys.stdin], [], [], 0)[0]) and bool(sys.stdin.readline())


class Voice:
    """The recogniser loads in the background while the first words are spoken."""

    def __init__(self, folder: Path):
        self._folder, self._ear, self._error = folder, None, None
        self._thread = threading.Thread(target=self._load, daemon=True)
        self._thread.start()

    def _load(self) -> None:
        try:
            self._ear = voice.Ear(self._folder)
        except Exception as exc:
            self._error = exc

    def ear(self):
        self._thread.join()
        if self._error:
            raise self._error
        return self._ear


def listen_once(ui: Display, speech: Voice, names=(), apps=(), wav: str | None = None) -> str:
    """One spoken request as text; "" when nothing was said."""
    live = ui.stream.isatty() if hasattr(ui.stream, "isatty") else False

    def show(words: str) -> None:
        if live:
            ui.stream.write("\r\x1b[2K  " + ui.c(words[-100:], "dim"))
            ui.stream.flush()

    listener = voice.Listener(speech.ear, on_text=show, hands_free=True)
    if wav:
        for block in _blocks(wav):
            listener.feed(block)
    else:
        microphone = voice.Microphone(listener)
        try:
            listener.started.wait(5)
            ui.print(ui.c("  Listening. Stop talking, or press Enter, when you are done.", "dim"))
            while not listener.finished.wait(0.03) and not _enter_pressed():
                pass
        finally:
            microphone.stop()
    text = listener.stop(names, apps)
    if live:
        ui.stream.write("\r\x1b[2K")
    ui.print(f"  Heard: {ui.c(text, 'bold')}  {ui.c(f'{listener.ms:.0f} ms', 'dim')}" if text
             else "  Nothing was said.")
    return text


def _blocks(path: str):
    """A 16 kHz mono 16-bit WAV in the same small blocks a microphone gives."""
    import wave

    import numpy as np

    with wave.open(path) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (voice.RATE, 1, 2):
            raise voice.VoiceError("The WAV must be 16 kHz, mono, 16 bit.")
        while frames := w.readframes(voice.RATE // 50):
            yield np.frombuffer(frames, np.int16).astype(np.float32) / 32768


def ready(ui: Display, folder: Path) -> bool:
    """Is the speech model here? If not, say what it is and ask before downloading it."""
    if (folder / "tokens.txt").exists():
        return True
    ui.print(f"The speech model is not on this computer yet: {voice.MODEL['title']},\n"
             f"{voice.MODEL['mb']} MB, from github.com/k2-fsa/sherpa-onnx. It then works offline.")
    if not sys.stdin or not sys.stdin.isatty():
        ui.print("Run `reflex listen --setup` in a terminal to download it.")
        return False
    if input("Download it now? [y/N] ").strip().lower() not in ("y", "yes"):
        return False
    voice.fetch_model(folder, lambda part: (ui.stream.write(f"\r  {part:5.0%}"),
                                            ui.stream.flush()))
    ui.print("\n  Ready.")
    return True


def check(ui: Display, speech: Voice, as_json: bool) -> int:
    """Read the sentences aloud: how many arrive exactly?"""
    rows = []
    for i, sentence in enumerate(SENTENCES, 1):
        ui.print(f"\n{i}/{len(SENTENCES)}  " + ui.c(sentence, "bold"))
        heard = listen_once(ui, speech)
        rows.append({"sentence": sentence, "heard": heard,
                     "exact": voice.tidy(sentence).lower() == heard.lower().rstrip("?")})
        time.sleep(0.3)
    right = sum(row["exact"] for row in rows)
    if as_json:
        print(json.dumps(rows, indent=2))
    ui.print(f"\n{right} of {len(rows)} sentences exactly right.")
    return 0


def run_listen(ui: Display, args, folder: Path, build) -> int:
    """``build`` makes the agent; it is not needed for --text, --setup and --check."""
    from reflex.cli.main import _run

    try:
        if not (args.wav or args.setup):
            voice.sound_library()  # before 488 MB are downloaded for nothing
        if not ready(ui, folder):
            return 1
        if args.setup:
            return 0
        speech = Voice(folder)
        if args.check:
            return check(ui, speech, args.json)
        if args.text:
            text = listen_once(Display(stream=sys.stderr), speech, wav=args.wav)
            print(text)
            return 0 if text else 1
        agent = build()
        try:
            names = voice.names_here(agent.ctx, [s.name for s in agent.skills.all()])
            text = listen_once(ui, speech, *names, wav=args.wav)
            return _run(ui, agent, text, args.json) if text else 1
        finally:
            agent.close()
    except voice.VoiceError as exc:
        ui.print(ui.c(str(exc), "red"))
        return 1
