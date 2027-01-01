"""
The line at the centre of the window: one request, drawn like the strip chart of a nerve test.

Time runs to the right in real milliseconds. The height is the rung of the ladder, so the
line climbs as high as Reflex had to think and comes down to act. A question opens the line
like a switch until the person answers. A request that was learned stays on the floor and is
visibly shorter than the grey line of its first time. Nothing on it is decoration.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

RUNGS = ("Reflex", "Plan", "Read", "Look")
SPANS = (1000, 2000, 5000, 10_000, 20_000, 60_000, 120_000, 300_000, 600_000, 1_800_000)
THINKING = ("perceive", "plan", "check")
WELL = ("done", "undone", "found")  # found: a cause that the person has to remove
STAGE_NAMES = {"perceive": "looking", "plan": "planning", "check": "checking", "act": "acting",
               "match": "matching"}


def figures(px: int, weight=QFont.Weight.Normal) -> QFont:
    """Numbers are set in DIN, the lettering of instruments (Windows calls it Bahnschrift)."""
    font = QFont()
    font.setFamilies(["Bahnschrift", "DIN Alternate", "Ubuntu Sans", "Ubuntu", "DejaVu Sans"])
    font.setPixelSize(px)
    font.setWeight(weight)
    return font


def ink(color: str, width: float = 2.5) -> QPen:
    return QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin)


def seconds(ms: float) -> str:
    if ms < 100:
        return f"{ms:.0f} ms"
    return f"{ms / 1000:.2f} s" if ms < 10_000 else f"{ms / 1000:.0f} s"


@dataclass
class Trace:
    """One request on a time axis. The time a person takes to answer is not on it."""

    request: str = ""
    voice: list[float] = field(default_factory=list)  # loudness while it was said, 0..1
    stages: list[tuple[float, int, str]] = field(default_factory=list)  # (start ms, rung, name)
    switches: list[list] = field(default_factory=list)  # [ms, True | False | None = still open]
    end: float | None = None
    state: str = "running"

    def stage(self, ms: float, rung: int, name: str) -> None:
        if not self.stages or self.stages[-1][1:] != (rung, name):
            self.stages.append((ms, rung, name))

    @property
    def top(self) -> int:
        return max((rung for _, rung, _ in self.stages), default=0)

    @classmethod
    def from_log(cls, row: dict) -> Trace:
        """A finished request. The log keeps how long each stage took, not when it started, so
        the stages are drawn in the order Reflex works."""
        trace = cls(row["request"] or "", end=row["total_ms"] or 0.0,
                    state="done" if row["success"] else row.get("status") or "failed")
        rung = int((row["rung_final"] or "R0")[1:])
        at = row["stage_ms"].get("match", 0.0)
        for name in THINKING:
            if rung and (ms := row["stage_ms"].get(name)):
                trace.stage(at, rung, name)
                at += ms
        trace.stage(min(at, trace.end), 0, "act")
        return trace

    def told(self) -> str:
        """The same as a sentence, for a screen reader."""
        parts = []
        ends = [s[0] for s in self.stages[1:]] + [self.end or 0.0]
        for (start, rung, name), end in zip(self.stages, ends, strict=False):
            if end - start >= 1:
                parts.append(f"{STAGE_NAMES.get(name, name)} {end - start:.0f} ms"
                             + (f" on rung R{rung}" if rung else ""))
        return ", ".join([*parts, f"{self.state} after {seconds(self.end or 0.0)}"])


def path(trace: Trace, now: float, x, y, gap: float = 0.0, bend: float = 20.0) -> QPainterPath:
    """The line from 0 to ``now``. ``x(ms)`` and ``y(rung)`` place it, so the strip and the
    small lines in the history are the same drawing. It rises and falls inside the stage that
    needed the height, so the time on the floor keeps its true length."""
    line = QPainterPath(QPointF(x(0), y(0)))
    rung, turned = 0, x(0)
    rungs = [0] + [stage[1] for stage in trace.stages]
    turns = sorted([(ms, 0, new) for before, (ms, new, _) in zip(rungs, trace.stages, strict=False)
                    if new != before and ms <= now]
                   + [(s[0], 1, None) for s in trace.switches if gap])
    for i, (ms, is_switch, new) in enumerate(turns):
        if is_switch:
            line.lineTo(x(ms), y(rung))
            turned = x(ms) + gap
            line.moveTo(turned, y(rung))
        else:
            after = x(turns[i + 1][0] if i + 1 < len(turns) else now)
            start = x(ms) - (min(bend, (x(ms) - turned) / 2) if rung else 0)
            end = x(ms) + (min(bend, (after - x(ms)) / 2) if new else 0)
            middle = (start + end) / 2
            line.lineTo(start, y(rung))
            line.cubicTo(middle, y(rung), middle, y(new), end, y(new))
            rung, turned = new, x(ms)
    if not (trace.switches and trace.switches[-1][1] is not True and gap):
        line.lineTo(max(x(now), line.currentPosition().x()), y(rung))
    return line


def burst(rect: QRectF, levels: list[float]) -> QPainterPath:
    """A voice, drawn the way a muscle answers on paper: dense needles around the floor."""
    line = QPainterPath(QPointF(rect.left(), rect.center().y()))
    n = max(2, int(rect.width() / 3))
    for i in range(n):
        at, after = i * len(levels) // n, (i + 1) * len(levels) // n
        part = levels[at:max(after, at + 1)]
        rough = 0.12 + 0.88 * (math.sin(i * 12.9898) * 43758.5453 % 1) ** 2
        height = min(1.0, max(part, default=0.0)) * rough * rect.height() / 2
        line.lineTo(rect.left() + (i + 0.5) * rect.width() / n,
                    rect.center().y() + (height if i % 2 else -height))
    line.lineTo(rect.right(), rect.center().y())
    return line


class Strip(QWidget):
    GUTTER, HEAD, TAIL, SWITCH = 92, 64, 88, 40

    def __init__(self, colors: dict, parent=None):
        super().__init__(parent)
        self.colors = colors
        self.trace: Trace | None = None
        self.first: Trace | None = None  # how long the same request took the first time
        self.levels: list[float] = []    # the voice while it is being said
        self.listening = False
        self._t0 = self._asked_at = 0.0
        self._span, self._head, self._lever, self._back = float(SPANS[0]), 0.0, 0.0, 0.0
        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._tick)
        self.set_rise(40)
        self.setAccessibleName("What Reflex is doing")

    def set_rise(self, rise: int) -> None:
        """Pixels from one rung to the next."""
        self.rise = rise
        self.setFixedHeight(4 * rise + 40)

    # ---- what happens -----------------------------------------------------
    def listen(self) -> None:
        self.trace, self.first, self.levels, self.listening = None, None, [], True
        self._timer.start()

    def quiet(self) -> None:
        """Nothing was said, or the recording was cancelled."""
        self.levels, self.listening = [], False
        self.update()

    def begin(self, request: str, first: Trace | None = None) -> None:
        self.trace, self.first = Trace(request, voice=self.levels), first
        self._head = float(self.width() - self.GUTTER) if self.listening else float(self.HEAD)
        self.levels, self.listening = [], False
        self._t0, self._asked_at, self._span = time.perf_counter(), 0.0, float(SPANS[0])
        self._timer.start()

    def now(self, at: float | None = None) -> float:
        """Milliseconds since the request, without the time the person took to answer."""
        if self.trace and self.trace.end is not None:
            return self.trace.end
        return max(0.0, ((self._asked_at or at or time.perf_counter()) - self._t0) * 1000)

    def stage(self, name: str, rung: int, at: float) -> None:
        if self.trace and self.trace.end is None:
            self.trace.stage(self.now(at), rung if name in THINKING else 0, name)
            self.update()

    def ask(self) -> None:
        if self.trace and self.trace.end is None and not self._asked_at:
            self._asked_at, self._lever = time.perf_counter(), 1.0
            self.trace.stage(self.now(), 0, "act")  # the line comes down before it opens
            self.trace.switches.append([self.now(), None])

    def answered(self, yes: bool) -> None:
        if self.trace and self._asked_at:
            self.trace.switches[-1][1] = yes
            self._t0 += time.perf_counter() - self._asked_at
            self._asked_at = 0.0

    def finish(self, total_ms: float, state: str) -> None:
        if not self.trace:
            return
        if self._asked_at:
            self.answered(False)
        self.trace.end, self.trace.state = total_ms, state
        self.trace.stages = [(min(ms, total_ms), *rest) for ms, *rest in self.trace.stages]
        for switch in self.trace.switches:
            switch[0] = min(switch[0], total_ms)
        self.setAccessibleDescription(self.trace.told())
        self._timer.start()

    def show_trace(self, trace: Trace | None) -> None:
        self.trace, self.first, self._head = trace, None, float(self.HEAD)
        self._span = float(self._wanted_span())
        self.update()

    def run_back(self) -> None:
        """Undo: the pulse runs back along the line it came."""
        if self.trace and self.trace.end is not None:
            self._back = 1.0
            self._timer.start()

    def undone(self) -> None:
        if self.trace:
            self.trace.state = "undone"
            self._timer.start()

    # ---- drawing ----------------------------------------------------------
    def _wanted_span(self) -> int:
        longest = max(self.now() if self.trace else 0.0, self.first.end if self.first else 0.0)
        return next((s for s in SPANS if s >= longest * 1.02), SPANS[-1])

    def _tick(self) -> None:
        self._span += (self._wanted_span() - self._span) * 0.18
        self._head += (self.HEAD - self._head) * 0.22
        closed = self.trace and self.trace.switches and self.trace.switches[-1][1] is True
        self._lever = max(0.0, self._lever - 0.12) if closed else self._lever
        self._back = max(0.0, self._back - 0.045)
        running = self.listening or (self.trace and self.trace.end is None and not self._asked_at)
        if not running and not self._lever * bool(closed) and not self._back \
                and abs(self._span - self._wanted_span()) < 1 and abs(self._head - self.HEAD) < 0.5:
            self._span, self._head = float(self._wanted_span()), float(self.HEAD)
            self._timer.stop()
        self.update()

    def _x(self, ms: float) -> float:
        before = sum(1 for s in self.trace.switches if s[0] < ms) if self.trace else 0
        room = self.width() - self.GUTTER - self.HEAD - self.TAIL
        return self.GUTTER + self.HEAD + room * ms / self._span + before * self.SWITCH

    def _y(self, rung: int) -> float:
        return 12.5 + (3 - rung) * self.rise + self.rise / 2

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c, trace = self.colors, self.trace
        now = self.now() if trace else 0.0
        at = trace.stages[-1][1] if trace and trace.stages and trace.end is None else \
            trace.top if trace else 0
        self._draw_ladder(p, at)
        floor = self._y(0)
        if self.listening:
            width = min(self.width() - self.GUTTER - 24.0, 24.0 + len(self.levels) * 3)
            p.setPen(ink(c["accent"], 1.5))
            p.drawPath(burst(QRectF(self.GUTTER, floor - 56, width, 112), self.levels))
            return
        p.setPen(ink(c["text"]))
        if trace is None:
            p.drawLine(QPointF(self.GUTTER, floor), QPointF(self.GUTTER + self.HEAD, floor))
            self._dot(p, self.GUTTER + self.HEAD, floor, c["text"])
            return
        if self.first:
            self._draw_first(p)
        if trace.voice:
            p.setPen(ink(c["accent"], 1.5))
            p.drawPath(burst(QRectF(self.GUTTER, floor - 22, self._head, 44), trace.voice))
        else:
            p.setPen(ink(c["text"]))
            p.drawLine(QPointF(self.GUTTER, floor), QPointF(self._x(0), floor))
            p.drawLine(QPointF(self._x(0), floor - 7), QPointF(self._x(0), floor + 7))
        undone = trace.state == "undone" and not self._back
        pen = ink(c["muted" if undone else "text"])
        if undone:
            pen.setDashPattern([1.5, 2.5])
        p.setPen(pen)
        line = path(trace, now, self._x, self._y, self.SWITCH)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(line)
        self._draw_switches(p)
        self._draw_stage_names(p, now)
        tip = line.currentPosition()
        if self._back:
            self._dot(p, *line.pointAtPercent(self._back).toTuple(), c["accent"], 5)
        elif trace.end is None:
            if not self._asked_at:
                self._dot(p, tip.x(), tip.y(), c["accent"], 5)
        else:
            self._draw_end(p, tip)

    def _draw_ladder(self, p: QPainter, at: int) -> None:
        c = self.colors
        for rung, name in enumerate(RUNGS):
            y = self._y(rung)
            p.setPen(QPen(QColor(c["line"]), 1))
            p.drawLine(QPointF(self.GUTTER, y), QPointF(self.width(), y))
            p.setFont(figures(12))
            p.setPen(QColor(c["muted"]))
            p.drawText(QRectF(0, y - 10, 24, 20), Qt.AlignmentFlag.AlignVCenter, f"R{rung}")
            font = QFont(self.font())
            font.setPixelSize(13)
            p.setFont(font)
            p.setPen(QColor(c["text"] if rung == at else c["muted"]))
            p.drawText(QRectF(28, y - 10, 60, 20), Qt.AlignmentFlag.AlignVCenter, name)
        if self.listening:
            return
        p.setFont(figures(12))
        p.setPen(QColor(c["muted"]))
        room = self.width() - self.GUTTER - self.HEAD - self.TAIL
        for i in range(41):  # a ruler; it has no gap for a switch, because it is time
            x = self.GUTTER + self.HEAD + room * i / 40
            p.setPen(QPen(QColor(c["ghost" if i % 10 == 0 else "edge"]), 1))
            p.drawLine(QPointF(x, self._y(0) + 14), QPointF(x, self._y(0) + (20 if i % 10 else 24)))
            if i % 10 == 0:
                value = f"{self._span * i / 40_000:.2f}".rstrip("0").rstrip(".")
                p.setPen(QColor(c["muted"]))
                p.drawText(QRectF(x - 40, self._y(0) + 28, 80, 16), Qt.AlignmentFlag.AlignCenter,
                           f"{value} s" if i else "0")

    def _draw_first(self, p: QPainter) -> None:
        """The same request the first time, in grey."""
        p.setPen(ink(self.colors["ghost"]))
        line = path(self.first, self.first.end, self._x, self._y)
        p.drawPath(line)
        tip = line.currentPosition()
        self._dot(p, tip.x(), tip.y(), self.colors["ghost"])
        p.setPen(QColor(self.colors["muted"]))
        p.setFont(figures(13))
        p.drawText(QPointF(tip.x() + 12, tip.y() - 8), seconds(self.first.end))
        small = QFont(self.font())
        small.setPixelSize(12)
        p.setFont(small)
        top = (self._x(self.first.stages[0][0]) + tip.x()) / 2
        p.drawText(QRectF(top - 80, self._y(self.first.top) - 24, 160, 16),
                   Qt.AlignmentFlag.AlignCenter, "the first time")

    def _draw_switches(self, p: QPainter) -> None:
        for ms, answer in self.trace.switches:
            left, y = QPointF(self._x(ms), self._y(0)), self._y(0)
            last = ms == self.trace.switches[-1][0]
            lift = (self._lever if last else 0.0) if answer is True else 1.0
            angle = math.radians(32 * lift)
            waiting = answer is None
            p.setPen(ink(self.colors["accent" if waiting else "text"]))
            p.drawLine(left, QPointF(left.x() + self.SWITCH * math.cos(angle),
                                     y - self.SWITCH * math.sin(angle)))
            p.setBrush(QColor(self.colors["page"]))
            for x in (left.x(), left.x() + self.SWITCH):
                p.drawEllipse(QPointF(x, y), 4, 4)
            p.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_stage_names(self, p: QPainter, now: float) -> None:
        """How long each stage took, written where there is room for it."""
        p.setFont(figures(13))
        metrics = QFontMetricsF(p.font())
        stages = self.trace.stages
        for i, (start, rung, name) in enumerate(stages):
            end = stages[i + 1][0] if i + 1 < len(stages) else now
            text = f"{STAGE_NAMES.get(name, name)} {end - start:.0f} ms"
            left, right = self._x(start), self._x(end)
            if rung and right - left > metrics.horizontalAdvance(text) + 16:
                p.setPen(QColor(self.colors["second"]))
                p.drawText(QRectF(left, self._y(rung) - 26, right - left, 18),
                           Qt.AlignmentFlag.AlignCenter, text)

    def _draw_end(self, p: QPainter, tip: QPointF) -> None:
        c, trace = self.colors, self.trace
        ok = trace.state in WELL
        if trace.switches and trace.switches[-1][1] is False:
            tip = QPointF(tip.x() + self.SWITCH, self._y(0))  # after the open switch
        elif ok:
            self._dot(p, tip.x(), tip.y(), c["muted"] if trace.state == "undone" else c["text"])
        else:
            p.setPen(ink(c["bad"]))
            p.drawLine(QPointF(tip.x(), tip.y() - 8), QPointF(tip.x(), tip.y() + 8))
        p.setFont(figures(20))
        p.setPen(QColor(c["text"] if ok else c["second"]))
        text = "undone" if trace.state == "undone" else seconds(trace.end)
        width = QFontMetricsF(p.font()).horizontalAdvance(text)
        fits = tip.x() + 14 + width <= self.width()
        p.drawText(QPointF(tip.x() + 14 if fits else tip.x() - 14 - width, tip.y() - 10), text)

    def _dot(self, p: QPainter, x: float, y: float, color: str, radius: float = 4.5) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(x, y), radius, radius)
        p.setBrush(Qt.BrushStyle.NoBrush)
