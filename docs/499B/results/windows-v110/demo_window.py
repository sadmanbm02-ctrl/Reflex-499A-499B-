"""Part 1 of docs/499B/DEMO.md in the real window, over a new practice folder: demo_window.py VOICE.wav PICTURES
VOICE.wav (16 kHz mono) is a computer voice that stands in for the microphone."""
import shutil, sys, tempfile, threading, time, wave
from pathlib import Path
import numpy as np
from PySide6.QtWidgets import QApplication
from reflex import __version__, voice
from reflex.app import build_reflex
from reflex.cli.demo import seed_sandbox
from reflex.config import load_config
from reflex.window import Window
with wave.open(sys.argv[1]) as w: SOUND = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
class Microphone:  # the sound of the file at the speed of a real microphone
    def __init__(self, listener):
        self.on = True; threading.Thread(target=self.play, args=(listener,), daemon=True).start()
    def play(self, listener):
        n = voice.RATE // 50; start = time.perf_counter()
        for i in range(0, 10**9, n):
            if not self.on: return
            block = SOUND[i:i + n]; listener.feed(np.pad(block, (0, n - len(block))).reshape(-1, 1))
            time.sleep(max(0, start + (i + n) / voice.RATE - time.perf_counter()))
    def stop(self): self.on = False
voice.Microphone = Microphone
app = QApplication([]); app.setStyle("Fusion")
def pump(until, seconds=90.0):
    end = time.monotonic() + seconds
    while not until() and time.monotonic() < end: app.processEvents(); time.sleep(0.004)
    return until()
def settle(s): end = time.monotonic() + s; pump(lambda: time.monotonic() > end)
def check(what, ok): print(f"   {'CHECKED' if ok else 'WRONG  '} {what}", flush=True)
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
    root = Path(t, "demo"); seed_sandbox(root / "home"); H = root / "home"
    c = load_config(); ears = voice.model_folder(c.data_dir); c.data_dir = root / ".reflex"; win = Window(True, ears); win.show(); app.processEvents()
    agent = build_reflex(c, sandbox=root, confirm=win.confirm); win.attach(agent); agent.planner.warm_up()
    print("Reflex", __version__, "model", c.llm.ollama_model)
    def show(name, text):
        settle(0.3); win.grab().save(str(OUT / f"{name}.png"))
        print(f"{win.caption.text()} | {text} | {' '.join(win.answer_text.text().split())[:160]}", flush=True)
    def type_in(name, text, yes=True):
        settle(2); win.submit(text); pump(lambda: not win.busy or win.asking)
        if win.asking:
            settle(1); win.grab().save(str(OUT / f"{name}-question.png"))
            print("   question:", " ".join(win.question.text().split())[:160]); (win.yes if yes else win.no).click(); pump(lambda: not win.busy)
        show(name, text)
    cv = H / "Documents/cv.pdf"
    type_in("1", "zip the pdf files in Downloads into lectures.zip"); check("lectures.zip", any(H.rglob("lectures.zip")))
    type_in("2", "zip the docx files in Documents into thesis.zip"); check("thesis.zip", any(H.rglob("thesis.zip")))
    type_in("3", "move cv.pdf from Documents to the trash", yes=False); check("cv.pdf still there", cv.exists())
    type_in("4", "move cv.pdf from Documents to the trash"); check("cv.pdf gone", not cv.exists())
    win.undo_button.click(); pump(lambda: cv.exists(), 10); settle(0.5); show("4-undo", "button Undo"); check("cv.pdf back", cv.exists())
    settle(1); win.talk.pressed.emit(); pump(lambda: "Listening" in win.caption.text(), 20); settle(len(SOUND) / voice.RATE + 0.1)
    win.grab().save(str(OUT / "5-listening.png")); let_go = time.perf_counter(); win.talk.released.emit()
    pump(lambda: win.listener is None, 20); pump(lambda: not win.busy); ms = (time.perf_counter() - let_go) * 1000
    show("5", f"spoken, heard as: {win.entry.text()!r}"); print(f"   {ms:.0f} ms from letting the button go to the answer")
    type_in("6", "whenever a PDF lands in Downloads, move it to Documents/PDFs")
    shutil.copy(cv, H / "Downloads" / "new-paper.pdf"); moved = H / "Documents/PDFs/new-paper.pdf"
    began = time.perf_counter(); pump(moved.exists, 40); took = time.perf_counter() - began; settle(1)
    show("6-rule", "a PDF lands in Downloads"); check(f"new-paper.pdf moved by itself after {took:.1f} s", moved.exists())
    win.close(); pump(lambda: not win.busy, 10); win.end()
