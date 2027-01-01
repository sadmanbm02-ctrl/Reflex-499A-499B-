"""
The designed window (``pip install -e ".[gui]"``): type a request, or hold a key and
say it. In its centre is one line that shows what Reflex does while it does it (strip.py).

The agent and the rules are those of gui.py, which stays as the window without packages: one
worker thread runs the requests, only the main thread touches the screen, Stop (or Esc, or
closing the window) is sticky and answers a pending question with "no".

A voice can only ask. Approving needs a click or Ctrl+Enter.
"""

from __future__ import annotations

import copy
import io
import queue
import re
import sys
import textwrap
import threading
import time
from types import SimpleNamespace

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal, Slot
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QKeySequence,
    QPainter,
    QPen,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from reflex import voice
from reflex.cli.display import Display
from reflex.core.router import UNDO_RE
from reflex.session import Worker
from reflex.strip import RUNGS, WELL, Strip, Trace, figures, path, seconds

GUARD_MS = 400        # a double click must not approve the next question before it is read
TAP_MS = 250          # shorter than this is a click: then listening ends by itself
CLOSE_WAIT_MS = 5000  # a model call cannot be interrupted; do not hang the window on it
FOLDED_S = 6          # the small strip goes away this long after the last thing happened
ROWS = 60
EXAMPLES = ("Turn on dark mode", "What is using my memory?", "Turn my last 3 photos into a PDF",
            "Whenever a PDF lands in Downloads, move it to Documents/PDFs")

# One grey ramp; the accent is the orange rubber of a reflex hammer. It marks what is live and
# what waits for the person, nothing else.
LIGHT = {"page": "#fafafa", "card": "#ffffff", "raised": "#f0f0f1", "line": "#e7e7e9",
         "edge": "#d9d9dc", "ghost": "#c6c6ca", "text": "#171717", "second": "#525257",
         "muted": "#6e6e74", "accent": "#e4572e", "on_accent": "#1c0a04", "bad": "#c81e1e"}
DARK = {"page": "#141415", "card": "#1b1b1d", "raised": "#28282b", "line": "#252527",
        "edge": "#363639", "ghost": "#4b4b50", "text": "#ededed", "second": "#b2b2b8",
        "muted": "#8e8e95", "accent": "#ff7a4d", "on_accent": "#1c0a04", "bad": "#f0686b"}

STYLE = """
* {{ font-family: "Segoe UI Variable Text", "Segoe UI", "Ubuntu Sans", "Ubuntu", "Noto Sans";
     font-size: 14px; color: {text}; }}
#window {{ background: {page}; }}
#window[folded="true"] {{ border: 1px solid {edge}; }}
#name {{ font-size: 15px; font-weight: 600; }}
#quiet {{ color: {muted}; font-size: 13px; }}
#card {{ background: {card}; border: 1px solid {edge}; border-radius: 16px; }}
#card[focus="true"] {{ border-color: {muted}; }}
#entry {{ background: transparent; border: none; font-size: 22px;
          font-family: "Segoe UI Variable Display", "Segoe UI", "Ubuntu Sans", "Ubuntu";
          selection-background-color: {edge}; selection-color: {text}; }}
#entry[live="true"] {{ color: {second}; }}
QPushButton {{ background: {raised}; border: 1px solid {edge}; border-radius: 8px;
               padding: 0 16px; min-height: 34px; }}
QPushButton:hover {{ border-color: {muted}; }}
QPushButton:focus {{ border: 2px solid {text}; padding: 0 15px; }}
QPushButton:disabled {{ color: {muted}; }}
#yes {{ background: {text}; color: {page}; border-color: {text}; }}
#yes:disabled {{ background: {raised}; color: {muted}; border-color: {edge}; }}
#talk[live="true"] {{ background: {accent}; color: {on_accent}; border-color: {accent}; }}
#question {{ font-size: 16px; }}
#answer {{ font-size: 18px; font-family: "Segoe UI Variable Display", "Segoe UI", "Ubuntu"; }}
#steps {{ color: {second}; font-size: 13px; }}
#details {{ background: {card}; border: 1px solid {edge}; border-radius: 8px; padding: 8px;
            font-family: "Cascadia Mono", "Consolas", "Ubuntu Mono", "DejaVu Sans Mono";
            font-size: 13px; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {edge}; border-radius: 4px; min-height: 32px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


def readable(planner: str) -> str:
    return planner.replace("ollama:", "").replace("(local)", "on this PC")


class Rows(QStyledItemDelegate):
    """Earlier requests. All their lines share one time scale, so a learned request is
    visibly shorter than its first time."""

    LINE, RIGHT, HEIGHT = 200, 148, 40

    def __init__(self, colors: dict, parent):
        super().__init__(parent)
        self.colors, self.scale = colors, 1000.0

    def sizeHint(self, option, index) -> QSize:
        return QSize(0, self.HEIGHT)

    def paint(self, p: QPainter, option, index) -> None:
        c, r, trace = self.colors, QRectF(option.rect), index.data(Qt.ItemDataRole.UserRole)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        chosen = option.state & QStyle.StateFlag.State_Selected and self.parent().hasFocus()
        if chosen or option.state & QStyle.StateFlag.State_MouseOver:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c["raised"]))
            p.drawRoundedRect(r.adjusted(-0.0, 1, 0, -1), 8, 8)
        ok = trace is None or trace.state in WELL
        p.setPen(QColor(c["text"] if ok else c["muted"]))
        room = r.width() - 24 - (self.LINE + self.RIGHT if trace else 0)
        text = p.fontMetrics().elidedText(index.data(), Qt.TextElideMode.ElideRight, int(room))
        p.drawText(r.adjusted(12, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, text)
        if trace:
            left, floor = r.right() - self.RIGHT - self.LINE, r.center().y() + 9
            width = self.LINE - 24

            def x(ms: float) -> float:
                return left + min(1.0, ms / self.scale) * width

            p.setPen(QPen(QColor(c["line"]), 1))
            p.drawLine(QPointF(left, floor), QPointF(left + width, floor))
            p.setPen(QPen(QColor(c["second"] if ok else c["muted"]), 1.75))
            line = path(trace, trace.end, x, lambda rung: floor - rung * 6, bend=8)
            p.drawPath(line)
            if trace.end <= self.scale:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(c["second"] if ok else c["bad"]))
                p.drawEllipse(line.currentPosition(), 2.75, 2.75)
            right = QRectF(r.right() - self.RIGHT, r.top(), self.RIGHT - 12, r.height())
            p.setPen(QColor(c["muted"]))
            p.drawText(right, Qt.AlignmentFlag.AlignVCenter,
                       RUNGS[trace.top] if ok else trace.state.replace("_", " "))
            p.setPen(QColor(c["second"]))
            p.setFont(figures(14))
            p.drawText(right, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                       seconds(trace.end))
        p.restore()


class Window(QWidget, Worker):
    arrived = Signal(object)  # messages from other threads, see session.py

    def __init__(self, sandbox: bool = False, voice_model=None):
        super().__init__()
        self.agent = None
        self.busy = self._closing = self._undoing = False
        self.stop = threading.Event()  # sticky: Router.handle resets the kill switch
        self.jobs: queue.Queue = queue.Queue()
        self.ui = SimpleNamespace(put=self._put)
        self.asking: list[tuple] = []  # pending confirmations: (step, decision, reply queue)
        self.voice_model, self.speech, self.listener = voice_model, None, None
        self._let_go = threading.Event()
        self._pressed_at = 0.0
        self._rung = self._behind = self._rest = 0
        self._folded = False
        self._typed: list[str] = []
        self._undo = "undo that"  # what the button says to Reflex
        self._changed: tuple = (None, 0)  # what it means by that: an episode, and its rule
        self._rule: Trace | None = None  # the line of a rule that is at work by itself
        self._model = ""
        self.colors: dict = {}
        self._build(sandbox)
        self.arrived.connect(self._arrived, Qt.ConnectionType.QueuedConnection)
        self._watch = QTimer(self, interval=30)
        self._watch.timeout.connect(self._keep_stopping)
        self._guard = QTimer(self, interval=GUARD_MS, singleShot=True)
        self._guard.timeout.connect(lambda: self.yes.setEnabled(True))
        self._unfold = QTimer(self, interval=1000)
        self._unfold.timeout.connect(self._rested)
        self._close_panel()

    # ---- layout -----------------------------------------------------------
    def _build(self, sandbox: bool) -> None:
        self.setObjectName("window")
        self.setWindowTitle("Reflex" + (" (sandbox)" if sandbox else ""))
        self.resize(960, 760)
        self.setMinimumSize(640, 520)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

        def label(name: str, text: str = "", wrap: bool = False) -> QLabel:
            made = QLabel(text, objectName=name, wordWrap=wrap)
            made.setTextFormat(Qt.TextFormat.PlainText)  # file names and web pages are not HTML
            return made

        def button(text: str, name: str, slot, tip: str = "") -> QPushButton:
            made = QPushButton(text, objectName=name, toolTip=tip, autoDefault=False)
            made.clicked.connect(slot)
            return made

        self.planner = label("quiet")
        self.top = QWidget()
        top = QHBoxLayout(self.top)
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(label("name", "Reflex"))
        if sandbox:
            top.addWidget(label("quiet", "Sandbox: nothing on this PC changes"))
        top.addStretch()
        top.addWidget(self.planner)

        self.entry = QLineEdit(objectName="entry", placeholderText="What should this PC do?")
        self.entry.setAccessibleName("Request")
        self.entry.returnPressed.connect(self.submit)
        self.entry.installEventFilter(self)
        self.talk = QPushButton("Hold to talk", objectName="talk", autoDefault=False,
                                toolTip="Hold this, or Ctrl+Space, and speak. A short click "
                                        "listens until you stop talking.")
        self.talk.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Space belongs to Ctrl+Space
        self.talk.pressed.connect(self.press_talk)
        self.talk.released.connect(self.release_talk)
        self.stop_button = button("Stop", "stop", self.request_stop, "Esc")
        self.stop_button.hide()
        self.card = QFrame(objectName="card")
        self.card.setFixedHeight(64)
        row = QHBoxLayout(self.card)
        row.setContentsMargins(20, 8, 12, 8)
        for widget in (self.entry, self.talk, self.stop_button):
            row.addWidget(widget)

        self.strip = Strip(self.colors)
        self.caption = label("quiet", "Starting")

        self.question = label("question", wrap=True)
        self.yes = button("Approve", "yes", lambda: self._accept(), "Ctrl+Enter")
        self.no = button("Decline", "no", lambda: self._refuse())
        self.panel = QWidget()
        row = QHBoxLayout(self.panel)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.question, 1)
        row.addWidget(self.yes)
        row.addWidget(self.no)
        self.panel.hide()

        self.answer_text = label("answer", wrap=True)
        self.answer_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.undo_button = button("Undo", "undo", self._take_back)
        self.undo_button.hide()
        said = QHBoxLayout()
        said.addWidget(self.answer_text, 1)
        said.addWidget(self.undo_button, 0, Qt.AlignmentFlag.AlignTop)
        self.steps = label("steps", wrap=True)
        self.details = QPlainTextEdit(objectName="details", readOnly=True, maximumHeight=220)
        self.details.setAccessibleName("Result")
        for widget in (self.steps, self.details):
            widget.hide()

        self.earlier = label("quiet", "Try")
        self.list = QListWidget()
        self.list.setAccessibleName("Earlier requests")
        self.list.setMouseTracking(True)
        self.rows = Rows(self.colors, self.list)
        self.list.setItemDelegate(self.rows)
        self.list.itemClicked.connect(self._again)
        self.list.itemActivated.connect(self._again)
        for text in EXAMPLES:
            self.list.addItem(text)

        page = QVBoxLayout(self)
        page.setContentsMargins(32, 20, 32, 16)
        page.setSpacing(12)
        page.addWidget(self.top)
        page.addWidget(self.card)
        page.addSpacing(8)
        page.addWidget(self.strip)
        page.addWidget(self.caption)
        page.addWidget(self.panel)
        page.addLayout(said)
        page.addWidget(self.steps)
        page.addWidget(self.details)
        page.addSpacing(12)
        page.addWidget(self.earlier)
        page.addWidget(self.list, 1)

        QShortcut(QKeySequence("Esc"), self, activated=self.escape)
        for keys in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(keys), self, activated=self.yes.click)
        hints = QGuiApplication.styleHints()
        hints.colorSchemeChanged.connect(lambda scheme: self.recolor())
        self.recolor()
        self.entry.setFocus()

    def recolor(self, dark: bool | None = None) -> None:
        if dark is None:
            dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        self.colors.update(DARK if dark else LIGHT)  # the strip and the rows hold the same dict
        self.setStyleSheet(STYLE.format(**self.colors))
        self.strip.update()

    def _mark(self, widget: QWidget, **marks: bool) -> None:
        for name, value in marks.items():
            widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    # ---- main thread ------------------------------------------------------
    def attach(self, agent) -> None:
        self.agent = agent
        agent.on_event = lambda message: self._put(("event", message))
        agent.on_stage = lambda name: self._put(("stage", name, time.perf_counter()))
        self.start()
        self._on_planner(agent.llm.describe())
        self.caption.setText(agent.llm.note or "Ready")
        earlier = [Trace.from_log(row) for row in agent.episodes.recent(ROWS)
                   if row["rung_final"] and not UNDO_RE.fullmatch(row["request"])]
        for trace in reversed(earlier):
            self._remember(trace)

    def _remember(self, trace: Trace) -> None:
        """Newest first. The first real request takes the place of the examples."""
        if self.list.count() and self.list.item(0).data(Qt.ItemDataRole.UserRole) is None:
            self.list.clear()
            self.earlier.setText("Earlier")
        item = QListWidgetItem(trace.request)
        item.setData(Qt.ItemDataRole.UserRole, trace)
        item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, trace.told())
        self.list.insertItem(0, item)
        if self.list.count() > ROWS:
            self.list.takeItem(ROWS)
        times = sorted(self._trace(i).end for i in range(self.list.count()))
        # one long download must not press every other line flat
        self.rows.scale = max(1000.0, times[int(len(times) * 0.9)] if len(times) > 4 else times[-1])
        self.list.viewport().update()

    def _trace(self, row: int) -> Trace:
        return self.list.item(row).data(Qt.ItemDataRole.UserRole)

    def _first_time(self, request: str) -> Trace | None:
        """When the same request still needed the model."""
        for i in range(self.list.count()):
            trace = self._trace(i)
            if trace and trace.top and trace.state == "done" \
                    and trace.request.strip().lower() == request.lower():
                return trace
        return None

    def _again(self, item: QListWidgetItem) -> None:
        if not self.busy:
            by_rule = re.match(r"rule \d+: ", item.text())  # not a request that can be repeated
            self.entry.setText("Show my rules" if by_rule
                               else item.text().removeprefix("from a terminal: "))
            self.entry.setFocus()

    def submit(self, request: str | None = None) -> None:
        request = (self.entry.text() if request is None else request).strip()
        if not request or self.busy or self._closing or self.agent is None or self.listener:
            return
        self.stop.clear()
        self.agent.killswitch.reset()  # an earlier Stop or hotkey must not cancel this one
        self._close_panel()
        self._rung = self._behind = 0
        # does it undo what the line shows? "undo" alone never means what a rule did
        self._undoing = (request.lower() == self._undo if "rule" in self._undo
                         else bool(UNDO_RE.fullmatch(request))) and self._is_last()
        self._show_answer("")
        if self._undoing:
            self.strip.run_back()
        else:
            self._typed.append(request)
            self.entry.setText(request)
            self.strip.begin(request, self._first_time(request))
        self._set_busy(True)
        self.caption.setText("Working")
        self.jobs.put(request)

    def _is_last(self) -> bool:
        """Nothing changed after what the line shows. A terminal may have asked for more."""
        episode, rule = self._changed
        return self.agent.journal.last_undoable_episode(rule) in (None, episode)

    def _take_back(self) -> None:
        """The button belongs to the answer next to it, "undo that" to the last change."""
        if self._is_last():
            self.submit(self._undo)
        else:
            self.undo_button.hide()
            self.caption.setText("Something else was changed since then. Type undo to take "
                                 "that back first")

    def request_stop(self) -> None:
        if self.busy or self._rule:
            self.stop.set()
            self.agent.killswitch.trigger()
            self.caption.setText("Stopping")
            while self.asking:
                self.answer(False)

    def escape(self) -> None:
        if self.listener:
            self._end_talk(cancel=True)
        elif self.busy or self._rule:
            self.request_stop()
        elif self.panel.isVisible():
            self._refuse()
        else:
            self.entry.clear()

    def answer(self, approved: bool) -> None:
        if not self.asking:
            return
        _step, _decision, reply = self.asking.pop(0)
        approved = approved and not self.stop.is_set()
        self.strip.answered(approved)
        reply.put(approved)
        self._show_question()

    def _show_question(self) -> None:
        if not self.asking:
            self._close_panel()
            return
        decision = self.asking[0][1]
        why = f"\n{decision.reason}" if decision.reason else ""
        if why.endswith("Confirm-tier action"):
            why = "\nReflex always asks before it does this"
        self.strip.ask()
        self.caption.setText("Waiting for you")
        effect = decision.effect[:1].upper() + decision.effect[1:]
        self._open_panel(effect + why, "Approve", "Decline",
                         lambda: self.answer(True), lambda: self.answer(False))

    def _open_panel(self, text: str, yes: str, no: str, on_yes, on_no) -> None:
        self.question.setText(text)
        self.yes.setText(yes)
        self.no.setText(no)
        self._accept, self._refuse = on_yes, on_no
        self.yes.setEnabled(False)
        self._guard.start()
        self.panel.show()
        QApplication.alert(self)  # the task bar blinks when another window is in front

    def _close_panel(self) -> None:
        self._guard.stop()
        self.yes.setEnabled(False)
        self.panel.hide()

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.entry.setReadOnly(busy)
        self.talk.setVisible(not busy)
        self.stop_button.setVisible(busy)
        self.undo_button.setEnabled(not busy)
        if busy:
            self._watch.start()
        else:
            self._watch.stop()
            self.entry.setFocus()
            self.entry.selectAll()  # typing starts the next request

    def _keep_stopping(self) -> None:
        # covers the global hotkey, and Router.handle resetting the switch after Stop
        if self.busy and (self.stop.is_set() or self.agent.killswitch.triggered):
            self.request_stop()

    def _put(self, message: tuple) -> None:
        try:
            self.arrived.emit(message)
        except RuntimeError:  # the window is gone; the thread behind it ends with the process
            pass

    @Slot(object)
    def _arrived(self, message: tuple) -> None:
        try:
            getattr(self, "_on_" + message[0])(*message[1:])
        except Exception as exc:  # one bad message must not freeze Stop, Approve and Close
            self.caption.setText(f"Window error: {type(exc).__name__}: {exc}")
        if self._folded:
            self._place()

    def _on_rule(self, name: str) -> None:
        """New files came, and a rule starts by itself. What the person types stays as it is."""
        self.stop_button.show()
        self.undo_button.setEnabled(False)  # it would wait, and then mean what happens now
        self._rule = Trace(name)
        if self.busy or self.listener or self.panel.isVisible():
            return  # the line belongs to what the person does; the list tells about it later
        self.stop.clear()
        if self._typed and self.entry.text() == self._typed[-1]:
            self.entry.clear()  # an old request above the new line
        self._rung = 0
        self._show_answer("")
        self.strip.begin(name)
        self._rule = self.strip.trace
        self.caption.setText(name[:1].upper() + name[1:])

    def _on_ruled(self, number: int, res) -> None:
        shown, self._rule = not self._out_of_sight(), None
        self.stop_button.setVisible(self.busy)
        self.undo_button.setEnabled(not self.busy)
        if shown:
            self._undoing = False
            self._on_result(res, number)
        else:
            self._remember(Trace.from_log({**res.model_dump(), "rung_final": res.rung}))
        self._on_planner()

    def _out_of_sight(self) -> bool:
        """A rule is at work, and the person began something else meanwhile."""
        return self._rule is not None and self._rule is not self.strip.trace

    def _on_event(self, text: str) -> None:
        if self._out_of_sight():
            return
        if text[:1] == "R" and text[2:3] == ":":
            self._rung = int(text[1])
            text = text[4:5].upper() + text[5:]
        if not self.stop.is_set() and not self.asking:
            self.caption.setText(readable(text))

    def _on_stage(self, name: str, at: float) -> None:
        # R1 is announced after the look at the files; a replay (R0) is checked on the floor
        if not self._out_of_sight():
            self.strip.stage(name, self._rung if name == "check" else max(1, self._rung), at)

    def _on_note(self, text: str) -> None:
        if text.startswith("learned"):
            saved = text.rpartition(" needs ")[2].removesuffix(" call")
            text = f"Learned. Next time this needs {saved}"
        self.caption.setText(f"{self.caption.text()}  ·  {text}")

    def _on_confirm(self, *question) -> None:
        self.asking.append(question)
        if self.stop.is_set():
            self.answer(False)
        else:
            self._show_question()

    def _on_result(self, res, rule: int = 0) -> None:
        if self._undoing:  # the line on the strip belongs to the request that was undone
            if res.success:
                self.strip.undone()
        else:
            self.strip.finish(res.total_ms, "done" if res.success else res.status)
            if self.strip.trace:
                self._remember(self.strip.trace)
        text = res.message
        checked = any(s.tool == "pc.check" for s in res.steps)  # its message is the answer
        if res.steps and not checked and (
                text in ("", "done") or (res.success and res.skill_used)):
            last = res.steps[-1]  # what was done says more than the name of the skill
            made = [s for s in res.steps[:-1] if last.tool == "files.open"
                    and s.output.get("path") == last.output.get("path")]
            text = (made or [last])[-1].message  # and "1 to look at" more than "opened"
        for step in res.steps:
            text = text.removeprefix(f"{step.tool}: ")
        self._show_answer(text[:1].upper() + text[1:] or res.status, res, rule)
        calls = ("no model" if not res.model_calls else
                 f"{res.model_calls} model call{'' if res.model_calls == 1 else 's'}")
        words = [] if self._undoing else [f"{res.rung} {RUNGS[int(res.rung[1])]}", calls]
        by_rule = [res.request[:1].upper() + res.request[1:]] if rule else []
        self.caption.setText("  ·  ".join([*by_rule, res.status.replace("_", " ").capitalize(),
                                          *words, *res.warnings]))

    def _on_error(self, text: str) -> None:
        self.strip.finish(self.strip.now(), "failed")
        self._show_answer(text)
        self.caption.setText("Error")

    def _on_idle(self) -> None:
        self._set_busy(False)
        self._on_planner()
        if self._closing:
            self.close()

    def _on_planner(self, text: str = "") -> None:
        self._model = text or self._model
        on = len(self.agent.ctx.rules.all("on"))
        rules = f"{on} rule{'' if on == 1 else 's'} on  ·  " if on else ""
        self.planner.setText(rules + readable(self._model))

    def _show_answer(self, text: str, res=None, rule: int = 0) -> None:
        self.answer_text.setText(text)
        well = bool(res) and res.status in WELL
        self._mark(self.answer_text, bad=bool(res) and not well)
        steps = res.steps if res and len(res.steps) > 1 else []
        rows = [f"{s.tool}   {s.message}" for s in steps[:8]]
        if len(steps) > 8:
            rows.append(f"and {len(steps) - 8} more")
        self.steps.setText("\n".join(rows))
        self.steps.setVisible(bool(rows))
        shown = io.StringIO()
        if res and res.steps:
            Display(color=False, stream=shown)._output_details(res.steps[-1], True)
        self.details.setPlainText(textwrap.dedent(shown.getvalue()).strip("\n"))
        self.details.setVisible(bool(shown.getvalue()))
        self._undo = f"undo rule {rule}" if rule else "undo that"
        self._changed = (res.episode_id if res else None, rule)
        self.undo_button.setVisible(bool(well and res.status != "undone"
                                         and self.agent.journal.last_undoable_episode(rule)
                                         == res.episode_id))

    # ---- voice ------------------------------------------------------------
    def press_talk(self) -> None:
        if self.listener:  # the second click of a hands-free recording
            self._end_talk()
            return
        if self.busy or self.agent is None or self.voice_model is None:
            return
        if not (self.voice_model / "tokens.txt").exists():
            try:
                voice.sound_library()
            except voice.VoiceError as exc:
                self.caption.setText(str(exc))
                return
            m = voice.MODEL
            self._show_answer("")
            self._open_panel(f"To hear you, Reflex needs a speech model on this PC.\n{m['title']}, "
                             f"{m['mb']} MB from github.com/k2-fsa/sherpa-onnx. After that it "
                             "works offline, and no sound leaves this PC.",
                             f"Download {m['mb']} MB", "Not now", self._get_voice,
                             self._close_panel)
            return
        from reflex.cli.listen import Voice

        self.speech = self.speech or Voice(self.voice_model)  # loads while the person talks
        self._let_go = threading.Event()
        self._pressed_at = time.perf_counter()
        self._close_panel()
        self.listener = voice.Listener(self.speech.ear, lambda text: self._put(("live", text)),
                                       lambda level: self._put(("level", level)))
        self.strip.listen()
        self._show_answer("")
        self.entry.clear()
        self._mark(self.entry, live=True)
        self._mark(self.talk, live=True)
        self.caption.setText("Opening the microphone")
        threading.Thread(target=self._hear, args=(self.listener, self._let_go),
                         daemon=True).start()

    def release_talk(self) -> None:
        if not self.listener or self._let_go.is_set():
            return
        if (time.perf_counter() - self._pressed_at) * 1000 < TAP_MS:
            self.listener.hands_free = True
            self.caption.setText("Listening. Stop talking, or click once more, when you are done")
            self.talk.setText("Done")
        else:
            self._end_talk()

    def _end_talk(self, cancel: bool = False) -> None:
        if cancel:
            self.listener.cancel()
        self._let_go.set()

    def _hear(self, listener, let_go) -> None:  # its own thread, one per recording
        try:
            microphone = voice.Microphone(listener)
            try:
                listener.started.wait(5)
                self._put(("listening",))
                names = voice.names_here(self.agent.ctx, [s.name for s in self.agent.skills.all()])
                while not let_go.wait(0.03):
                    if listener.hands_free and listener.finished.is_set():
                        break
            finally:
                microphone.stop()
            text = listener.stop(*names)
            self._put(("heard", text, listener.ms))
        except Exception as exc:
            self.speech = None  # try again next time
            self._put(("heard", "", 0.0, str(exc)))
        finally:
            listener.cancel()

    def _on_listening(self) -> None:
        if self.listener and not self.listener.hands_free:
            self.caption.setText("Listening. Let go when you are done")

    def _on_level(self, level: float) -> None:
        if self.listener:
            self.strip.levels.append(level)

    def _on_live(self, text: str) -> None:
        if self.listener:
            self.entry.setText(text)

    def _on_heard(self, text: str, ms: float, problem: str = "") -> None:
        self.listener = None
        self._mark(self.entry, live=False)
        self._mark(self.talk, live=False)
        self.talk.setText("Hold to talk")
        self.entry.setText(text)
        if text and not self._closing:
            self.submit(text)
            self.caption.setText(f"Heard in {ms:.0f} ms")
        else:
            self.strip.quiet()
            self.caption.setText(problem or "Nothing was said")

    def _get_voice(self) -> None:
        self._close_panel()

        def fetch() -> None:
            try:
                voice.fetch_model(self.voice_model, lambda part: self._put(
                    ("event", f"Downloading the speech model, {part:.0%}")))
                self._put(("event", "Voice is ready. Hold Ctrl+Space and speak"))
            except voice.VoiceError as exc:
                self._put(("event", str(exc)))

        threading.Thread(target=fetch, daemon=True).start()

    # ---- called from another program --------------------------------------
    def _on_call(self, down: bool) -> None:
        """The talk key, held in any program."""
        if not down:
            self.release_talk()
            return
        self.press_talk()
        if not self.isActiveWindow():
            self.fold(True)

    def fold(self, small: bool) -> None:
        """Small: only the request and its line, at the bottom of the screen. The program in
        front keeps the keyboard, so "make the second line bold" means that program."""
        self._rest = 0
        if small == self._folded:
            return
        self._folded = small
        for widget in (self.top, self.earlier, self.list):
            widget.setVisible(not small)
        self.strip.set_rise(28 if small else 40)
        self._mark(self, folded=small)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        if small:
            self._before = (self.saveGeometry(), self.isMinimized())
            self.hide()
            self.windowHandle().destroy()  # un-minimizing it would take the keyboard
            self.setWindowState(Qt.WindowState.WindowNoState)
            self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                                | Qt.WindowType.WindowStaysOnTopHint
                                | Qt.WindowType.WindowDoesNotAcceptFocus)
            self.setMinimumSize(0, 0)
            self.setFixedWidth(720)
            self._place()
            self.show()
            self._unfold.start()
        else:
            self._unfold.stop()
            self.setWindowFlags(Qt.WindowType.Window)
            self.setMinimumSize(640, 520)
            self.setMaximumWidth(16_777_215)  # Qt's "no limit"
            geometry, minimized = self._before
            self.restoreGeometry(geometry)
            if minimized:
                self.showMinimized()
            else:
                self.show()
                self.lower()  # behind the program that was in front
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)

    def _place(self) -> None:
        self.layout().activate()
        self.adjustSize()
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        free = screen.availableGeometry()
        self.move(free.center().x() - self.width() // 2, free.bottom() - self.height() - 24)

    def _rested(self) -> None:
        if self.busy or self.listener or self.panel.isVisible() or self.underMouse():
            self._rest = 0
            return
        self._rest += 1
        if self._rest >= FOLDED_S:
            self.fold(False)

    # ---- keys and closing -------------------------------------------------
    def eventFilter(self, watched, event) -> bool:
        if watched is self.entry and event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self._mark(self.card, focus=event.type() == QEvent.Type.FocusIn)
        if event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Space \
                    and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
                if not event.isAutoRepeat():
                    self.press_talk()
                return True
            if watched is self.entry and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down) \
                    and not self.busy and self._typed:
                step = 1 if event.key() == Qt.Key.Key_Up else -1
                self._behind = min(max(self._behind + step, 0), len(self._typed))
                self.entry.setText(self._typed[-self._behind] if self._behind else "")
                return True
        elif event.type() == QEvent.Type.KeyRelease and self.listener and not event.isAutoRepeat() \
                and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Control) \
                and not self.talk.isDown() and not self.listener.hands_free:
            self.release_talk()
            return True
        return super().eventFilter(watched, event)

    def changeEvent(self, event) -> None:
        # the key is released in another window, so this one would listen for ever
        if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow() \
                and self.listener and not self.listener.hands_free and not self._folded:
            self._end_talk(cancel=True)
        super().changeEvent(event)

    def closeEvent(self, event) -> None:
        if self.listener:
            self._end_talk(cancel=True)
        if self.busy and not self._closing:
            event.ignore()
            self.request_stop()
            self._closing = True
            QTimer.singleShot(CLOSE_WAIT_MS, QApplication.quit)
        elif self.busy:
            event.ignore()


def watch_talk_key(window: Window, combo: str) -> None:
    """Holding ``combo`` in any program calls Reflex. Windows only: Ubuntu's Wayland shows no
    program the keys of another one."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    *held, key = combo.lower().split("+")
    code = 0x20 if key == "<space>" else ord(key.upper())
    held = sum({"<alt>": 1, "<ctrl>": 2, "<shift>": 4, "<cmd>": 8}[name] for name in held)
    once = 0x4000  # no repeats while it is held

    def wait() -> None:
        if not user32.RegisterHotKey(None, 1, held | once, code):
            window._put(("event", f"Another program uses {readable_keys(combo)}. Choose a "
                                  "different talk_hotkey in Reflex's settings"))
            return
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == 0x0312:  # WM_HOTKEY
                window._put(("call", True))
                while user32.GetAsyncKeyState(code) & 0x8000:
                    time.sleep(0.01)
                window._put(("call", False))

    threading.Thread(target=wait, daemon=True).start()


def readable_keys(combo: str) -> str:
    return "+".join(name.strip("<>").capitalize() for name in combo.split("+"))


def run_window(config, sandbox, voice_model=None, door: bool = False) -> int:
    """``door``: commands typed in a terminal may run in this window (door.py)."""
    from reflex.app import build_reflex
    from reflex.door import Door, usable

    settings = copy.deepcopy(config)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setStyle("Fusion")  # the same controls on Windows and Ubuntu
    app.setApplicationName("Reflex")
    app.setFont(QFont("Segoe UI Variable Text"))
    window = Window(sandbox is not None, voice_model)
    window.show()
    app.processEvents()  # the window is on the screen before the agent is built
    agent = build_reflex(config, sandbox=sandbox, confirm=window.confirm)
    agent.killswitch.install_hotkey(config.killswitch_hotkey)
    window.attach(agent)
    app.installEventFilter(window)  # Ctrl+Space works wherever the focus is in the window
    if sys.platform == "win32":
        watch_talk_key(window, config.talk_hotkey)
        window.talk.setToolTip(f"{window.talk.toolTip()} In any other program: hold "
                               f"{readable_keys(config.talk_hotkey)}.")
    if agent.llm.provider == "ollama":  # load the model while the user types
        def warm() -> None:
            name = agent.llm.describe()
            window._put(("planner", f"{name}, loading"))
            agent.planner.warm_up()
            window._put(("planner", name))

        threading.Thread(target=warm, daemon=True).start()
    door = Door(window, settings) if door and usable() else None
    app.exec()
    if door:
        door.close()
    if not window.busy:
        window.end()
    return 0
