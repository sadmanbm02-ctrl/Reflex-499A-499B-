"""
Speech to text on this computer: hold a key (or press the microphone), talk, let go.

The sound stays in memory: it is never written to disk and never sent anywhere. The
model runs on the processor, so the graphics card stays free for the planner. One
model does both jobs: while you talk it reads the growing sound again and again for
the words on the screen, and when you stop it reads the whole once more.

A voice can only ask. Approving a step needs a key or a click (see gui.py and
cli/main.py), so a video playing in the room can never say "yes" for you.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import threading
import time
from pathlib import Path

RATE = 16000
LIVE_EVERY_S = 0.25   # how often the words on the screen are refreshed
SHORTEST_S = 0.30     # a tap on the key is not speech
LONGEST_S = 60.0      # nobody dictates a request for longer; protects the memory
PAUSE_S = 0.9         # hands-free listening ends after this much silence

EXTENSIONS = ("pdf|csv|txt|docx?|xlsx?|pptx?|jpe?g|png|gif|zip|py|ipynb|md|json|html?|exe|"
              "mp3|mp4|wav|com|org|net|edu|gov|bd|io")
SMALL = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * i for i, w in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
NUMBER = "|".join([*SMALL, *TENS])
UNITS = ("percent|per cent|%|minutes?|mins?|hours?|seconds?|days?|weeks?|files?|folders?|"
         "copies|times|dollars|taka|megabytes?|gigabytes?|mb|gb|pm|am|p\\.m\\.|a\\.m\\.")


def _value(words: list[str]) -> str:
    """"two hundred and fifty" -> 250, "four nine nine" -> 499, "four ninety nine" -> 499."""
    if "hundred" in words or "thousand" in words:
        total = part = 0
        for word in words:
            if word == "hundred":
                part = max(part, 1) * 100
            elif word == "thousand":
                total, part = total + max(part, 1) * 1000, 0
            elif word != "and":
                part += SMALL.get(word, TENS.get(word, 0))
        return str(total + part)
    groups: list[int] = []  # said one after the other, written one after the other
    last = ""
    for word in words:
        if last in TENS and 0 < SMALL.get(word, 10) < 10:  # "ninety nine"
            groups[-1] += SMALL[word]
        elif word != "and":
            groups.append(SMALL.get(word, TENS.get(word, 0)))
        last = word
    return "".join(str(g) for g in groups)


def _numbers(match: re.Match) -> str:
    words = re.findall(r"[a-z]+", match.group(0).lower())
    if words == ["one"] and not re.match(rf"\s*(?:{UNITS})\b", match.string[match.end():], re.I):
        return match.group(0)  # "this one", "the big one"
    return _value(words)


def tidy(text: str, names=(), apps=()) -> str:
    """What was said, written the way a person would type it.

    ``names``: files, folders and skills on this computer; the same letters get their
    spelling ("cse 499" -> "CSE499"). ``apps``: the same, and near misses too ("visual
    studio cod"), because only a few long names are possible there.
    """
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\b(?:um+|uh+|erm|hmm+|mm+)\b[,.]?\s*", "", text, flags=re.I)
    text = re.sub(rf"\b(?:(?:{NUMBER})(?:[ -](?:and )?(?:{NUMBER}|hundred|thousand))*)\b",
                  _numbers, text, flags=re.I)
    text = re.sub(r"\b[A-Za-z]\b(?:[ .-]+[A-Za-z]\b){2,}\.?(?: (?=\d))?",  # C S E 499, P.D.F.
                  lambda m: re.sub(r"[^A-Za-z]", "", m.group(0)).upper(), text)
    text = re.sub(r"(\d)\s*(?:percent|per cent)\b", r"\1%", text, flags=re.I)
    text = re.sub(rf"\s*\b(?:dot|point)\s+({EXTENSIONS})\b",
                  lambda m: "." + m.group(1).lower(), text, flags=re.I)
    text = re.sub(rf"\.({EXTENSIONS})\b", lambda m: "." + m.group(1).lower(), text, flags=re.I)
    text = re.sub(r"\b([ap])\.?\s?m\b\.?", lambda m: m.group(1).lower() + "m", text, flags=re.I)
    text = re.sub(r"\b(1[0-2]|[1-9])([0-5]\d) ?([ap]m)\b", r"\1:\2 \3", text)  # 330 pm
    text = re.sub(r"[\s,.!;:]+$", "", text)
    return _known_names(text, names, apps) if names or apps else text


def _known_names(text: str, names, apps) -> str:
    from rapidfuzz import fuzz, process

    def flat(s: str) -> str:
        return re.sub(r"[^a-z0-9]", "", s.lower())

    fuzzy = {flat(n): n for n in apps if len(flat(n)) >= 4}
    known = {flat(n): n for n in names if len(flat(n)) >= 4} | fuzzy
    words, out, i = text.split(" "), [], 0
    while i < len(words):
        for size in range(min(5, len(words) - i), 0, -1):
            piece = flat(" ".join(words[i:i + size]))
            hit = piece if piece in known else None
            if hit is None and len(piece) >= 6 and fuzzy:  # short words are easy to mix up
                best = process.extractOne(piece, fuzzy.keys(), scorer=fuzz.ratio, score_cutoff=90)
                hit = best[0] if best else None
            if hit:
                tail = re.search(r"[,?!]*$", words[i + size - 1]).group(0)
                out.append(known[hit] + tail)
                i += size
                break
        else:
            out.append(words[i])
            i += 1
    return " ".join(out)


# --------------------------------------------------------------------------- #
# The model
# --------------------------------------------------------------------------- #
INSTALL = 'In the Reflex folder: pip install -e ".[voice]"'


class VoiceError(RuntimeError):
    """Something a person can fix; the message says how."""


MODEL = {
    "name": "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8",
    "title": "Parakeet TDT 0.6B v3 (NVIDIA, licence CC BY 4.0)",
    "url": "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/",
    "sha256": "45894326b0394a80b928be7f80dad937e94275acd0ebbd8de356c95f4d539f9d",
    "mb": 488,
}


# The first word of a request decides everything and is the one most often misheard ("Set" ->
# "Said"). The recogniser is told the verbs Reflex knows and hears a short silence around the
# speech. Measured on 300 recorded commands (SLURP): wrong words 12.8% -> 9.7%, exact 58% -> 62%.
VERBS = ("Set Turn Open Close Find Create Make Move Copy Rename Delete Download Take Mute Unmute "
         "Show Zip Unzip Lock Undo Remind Search Play Stop Start Train Split List Put Switch Write "
         "Type Read Save Send Check Clean Empty Sort Organize Count Tell Give What Why How").split()
EDGE_S = 0.25


def model_folder(data_dir: Path) -> Path:
    return Path(data_dir) / "voice" / MODEL["name"]


def fetch_model(folder: Path, on_progress=None) -> None:
    """Download the model once. The caller has asked the user first. The folder appears only
    when everything is in it, so a broken download is never taken for a model."""
    import tarfile
    import urllib.request

    part, new = folder.parent / "download.part", folder.parent / "unpacking"
    shutil.rmtree(new, ignore_errors=True)
    digest = hashlib.sha256()
    try:
        new.mkdir(parents=True)
        with urllib.request.urlopen(MODEL["url"] + MODEL["name"] + ".tar.bz2", timeout=60) as src, \
                part.open("wb") as out:
            size = int(src.headers.get("Content-Length") or MODEL["mb"] * 1_000_000)
            while chunk := src.read(1 << 20):
                digest.update(chunk)
                out.write(chunk)
                if on_progress:
                    on_progress(out.tell() / size)
        if digest.hexdigest() != MODEL["sha256"]:
            raise VoiceError("The download is not the file Reflex expects (its checksum is "
                             "different), so it was thrown away. Try again later.")
        with tarfile.open(part) as tar:  # only the files we use, by their plain name
            for member in tar:
                name = Path(member.name).name
                if member.isfile() and re.match(r"(?:encoder|decoder|joiner|tokens|bpe)\.", name):
                    with tar.extractfile(member) as src, (new / name).open("wb") as out:
                        shutil.copyfileobj(src, out, 1 << 20)
        shutil.rmtree(folder, ignore_errors=True)
        new.rename(folder)
    except OSError as exc:
        raise VoiceError(f"The speech model could not be downloaded ({exc}).") from exc
    finally:
        part.unlink(missing_ok=True)
        shutil.rmtree(new, ignore_errors=True)


def names_here(ctx, skills=()) -> tuple[list[str], list[str]]:
    """What can be called by name on this computer: (files, folders, skills), apps."""
    names = list(skills)
    for folder in ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"):
        try:
            names += [p.name for p in ctx.folders.get(folder, ctx.home / folder).iterdir()]
        except OSError:
            continue
    try:
        apps = ctx.adapter.app_names()
    except Exception:
        apps = []
    return names[:5000], apps


class Ear:
    """The recogniser, loaded once. ``hear`` is what every path uses: live words,
    the final text, a WAV in a test."""

    def __init__(self, folder: Path, threads: int = 8):
        try:
            import sherpa_onnx
        except ImportError as exc:
            raise VoiceError(f"Voice needs a package ({exc}). {INSTALL}") from exc

        def part(name: str) -> str:
            return str(next(Path(folder).glob(name)))

        try:
            words = Path(folder) / "verbs.txt"
            words.write_text("\n".join(VERBS) + "\n", encoding="utf-8")
            self._model = sherpa_onnx.OfflineRecognizer.from_transducer(
                encoder=part("encoder*.onnx"), decoder=part("decoder*.onnx"),
                joiner=part("joiner*.onnx"), tokens=part("tokens.txt"), num_threads=threads,
                model_type="nemo_transducer", decoding_method="modified_beam_search",
                hotwords_file=str(words), hotwords_score=2.0, modeling_unit="bpe",
                bpe_vocab=part("bpe.vocab"))
        except (StopIteration, FileNotFoundError):
            raise VoiceError(f"The speech model is not in {folder}. "
                             "Get it with: reflex listen --setup") from None
        self._lock = threading.Lock()
        self.hear([0.0] * RATE)  # the first run is slow; do it before anybody waits for it

    def hear(self, samples) -> str:
        import numpy as np

        edge = np.zeros(int(EDGE_S * RATE), np.float32)
        with self._lock:
            stream = self._model.create_stream()
            stream.accept_waveform(RATE, np.concatenate([edge, samples, edge]))
            self._model.decode_stream(stream)
            return stream.result.text.strip()


# --------------------------------------------------------------------------- #
# One utterance
# --------------------------------------------------------------------------- #
class Listener:
    """From the first sound to the finished text.

    The microphone and the tests both call ``feed`` with blocks of 16 kHz mono sound.
    ``on_text`` gets the words so far, ``on_level`` the loudness (0..1) of each block;
    both are called from background threads.
    """

    def __init__(self, ear, on_text=None, on_level=None, hands_free: bool = False):
        self._ear = ear if callable(ear) else (lambda: ear)  # may still be loading
        self.on_text, self.on_level = on_text, on_level
        self.hands_free = hands_free
        self.started = threading.Event()  # set by the first block, so no word is cut off
        self.finished = threading.Event()  # hands-free: the person stopped talking
        self.ms = 0.0  # from the last sound to the finished text
        self._blocks: list = []
        self._length = self._loud_until = 0
        self._floor: float | None = None
        self._stopped = threading.Event()
        self._new = threading.Event()
        self._worker = threading.Thread(target=self._live, daemon=True)
        self._worker.start()

    def feed(self, block) -> None:
        import numpy as np

        if self._stopped.is_set() or self._length > LONGEST_S * RATE:
            self.finished.set()
            return
        block = np.asarray(block, dtype=np.float32).reshape(-1)
        self._blocks.append(block.copy())  # the driver reuses its buffer
        self._length += len(block)
        loud = float(np.sqrt(np.mean(block * block))) if len(block) else 0.0
        # the quietest moment so far is the room; speech is well above it. A first block that is
        # loud is somebody who already speaks, not the room
        self._floor = min(0.01 if self._floor is None else self._floor * 1.01, max(loud, 1e-4))
        if loud > max(0.006, self._floor * 3):
            self._loud_until = self._length
        elif (self.hands_free and self._loud_until
              and self._length - self._loud_until > PAUSE_S * RATE):
            self.finished.set()
        self.started.set()
        self._new.set()
        if self.on_level:
            self.on_level(min(1.0, loud * 8))

    def _sound(self):
        import numpy as np

        return np.concatenate(self._blocks) if self._blocks else np.zeros(0, np.float32)

    def _live(self) -> None:
        while not self._stopped.is_set():
            self._new.wait()
            self._new.clear()
            if self._stopped.is_set() or self.on_text is None:
                return
            if self._loud_until and self._length > SHORTEST_S * RATE:
                words = self._ear().hear(self._sound())
                if words and not self._stopped.is_set():
                    self.on_text(words)
            self._stopped.wait(LIVE_EVERY_S)

    def cancel(self) -> None:
        self._stopped.set()
        self._new.set()

    def stop(self, names=(), apps=()) -> str:
        """Finish and return the request, or "" when nothing was said or it was cancelled."""
        if self._stopped.is_set():
            return ""
        self.cancel()
        if self._length < SHORTEST_S * RATE or not self._loud_until:
            return ""
        t0 = time.perf_counter()
        text = tidy(self._ear().hear(self._sound()), names, apps)
        self.ms = (time.perf_counter() - t0) * 1000
        return text


def sound_library():
    """sounddevice, or what has to be installed first."""
    try:
        import sounddevice
    except ImportError as exc:
        raise VoiceError(f"The microphone needs a package ({exc}). {INSTALL}") from exc
    except OSError as exc:  # the package is here, the system library it opens is not
        raise VoiceError("The microphone needs the PortAudio library: "
                         "sudo apt install libportaudio2") from exc
    return sounddevice


class Microphone:
    """The default microphone, open only between ``start`` and ``stop``."""

    def __init__(self, listener: Listener):
        sounddevice = sound_library()
        try:
            self._stream = sounddevice.InputStream(
                samplerate=RATE, channels=1, dtype="float32", blocksize=RATE // 50,
                latency="low", callback=lambda block, *_: listener.feed(block))
            self._stream.start()
        except sounddevice.PortAudioError as exc:
            raise VoiceError(f"The microphone cannot be opened ({exc}). Check that one is "
                             "plugged in and that apps may use it (Windows: Settings > Privacy "
                             "& security > Microphone).") from exc

    def stop(self) -> None:
        self._stream.stop()
        self._stream.close()
