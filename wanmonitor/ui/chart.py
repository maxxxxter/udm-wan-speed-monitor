"""Verlaufsgrafik auf einem Tk-Canvas: Download als Flaeche/Linie/Saeulen, Upload als Linie, Tarif-Linie, Raster."""
from __future__ import annotations

import random
import tkinter as tk
from collections.abc import Sequence

from ..history import split_at_gaps
from ..theme import Theme, blend
from .widgets import format_rate, round_rect

Point = tuple[float, float, float, float | None]   # (Zeit, Download, Upload, Ping)


class Chart(tk.Canvas):
    def __init__(self, parent: tk.Misc, theme: Theme, height: int = 90, kind: str = 'rate') -> None:
        super().__init__(parent, width=10, height=height, highlightthickness=0, bd=0)
        self.theme = theme
        self.kind = kind            # 'rate' oder 'ping'
        self.points: list[Point] = []
        self.span = 300.0
        self.now = 0.0
        self.plan_down = 0.0
        self.plan_up = 0.0
        self.axis = True
        self._rain: list[list] = []          # Spalten: [x, y, tempo, zeichen]
        self._rain_job: str | None = None
        self.bind('<Configure>', lambda _e: self.draw())
        self.bind('<Destroy>', lambda _e: self._rain_stop())

    def apply_theme(self, theme: Theme, parent_bg: str) -> None:
        self.theme = theme
        self.configure(bg=parent_bg)
        self._rain = []
        self.draw()

    def set_data(self, points: Sequence[Point], span: float, now: float, plan_down: float = 0.0, plan_up: float = 0.0) -> None:
        self.points = list(points)
        self.span = span
        self.now = now
        self.plan_down = plan_down
        self.plan_up = plan_up
        self.draw()

    # --- Zeichnen ----------------------------------------------------------------------------
    def draw(self) -> None:
        self.delete('all')
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or h < 12:
            return
        t = self.theme
        radius = max(0, t.radius // 2)
        round_rect(self, 0, 0, w, h, radius, fill=t.color('graph_bg'), outline='', tags=('bg',))
        self._rain_paint()
        pad_top = 4
        inner_h = h - pad_top - 2
        if self.kind == 'ping':
            values = [p[3] for p in self.points if p[3] is not None]
            top = max([*values, 20.0]) * 1.2
        else:
            values = [max(p[1], p[2]) for p in self.points]
            top = max([*values, 1000000.0])
            if t.show_plan_line and self.plan_down:
                top = max(top, self.plan_down)
            top *= 1.12
        for i in range(1, (t.grid_lines if self.kind == 'rate' else 0) + 1):
            y = pad_top + inner_h * i / (t.grid_lines + 1)
            self.create_line(0, y, w, y, fill=t.color('grid'))
        if not self.points:
            return
        start = self.now - self.span
        x_of = lambda ts: max(0.0, min(w, (ts - start) / self.span * w))  # noqa: E731
        y_of = lambda v: pad_top + inner_h - min(1.0, v / top) * inner_h  # noqa: E731
        lw = max(1.0, t.line_width)

        # Luecken (PC aus, Router weg) nicht mit einer Linie ueberbruecken: je zusammenhaengendem Stueck zeichnen
        pieces = split_at_gaps(self.points)
        if self.kind == 'ping':
            for piece in split_at_gaps([p for p in self.points if p[3] is not None]):
                self._line([(x_of(p[0]), y_of(p[3])) for p in piece], t.color('ping'), lw * 0.8)
            if t.show_axis and self.axis and values:
                self._label(f'{max(values):.0f} ms max', w)
            return

        down = [(x_of(p[0]), y_of(p[1])) for p in self.points]
        up = [(x_of(p[0]), y_of(p[2])) for p in self.points]
        style = t.graph_style
        if style == 'bars':
            slot = max(2.0, w / max(1, min(len(self.points), 400)))
            for (x, y), (_, yu) in zip(down, up, strict=True):
                self.create_rectangle(x - slot * 0.42, y, x + slot * 0.08, h, fill=t.color('down'), outline='')
                self.create_rectangle(x + slot * 0.08, yu, x + slot * 0.42, h, fill=t.color('up'), outline='')
        else:
            for piece in pieces:
                down = [(x_of(p[0]), y_of(p[1])) for p in piece]
                up = [(x_of(p[0]), y_of(p[2])) for p in piece]
                if style == 'area' and len(down) > 1:
                    fill = blend(t.color('down'), t.color('graph_bg'), 0.28)
                    self.create_polygon([down[0][0], h] + [c for xy in down for c in xy] + [down[-1][0], h], fill=fill, outline='')
                    fill_up = blend(t.color('up'), t.color('graph_bg'), 0.18)
                    self.create_polygon([up[0][0], h] + [c for xy in up for c in xy] + [up[-1][0], h], fill=fill_up, outline='')
                self._line(up, t.color('up'), lw)
                self._line(down, t.color('down'), lw)
        if t.show_plan_line:
            for plan, color in ((self.plan_down, t.color('plan')), (self.plan_up, blend(t.color('plan'), t.color('graph_bg'), 0.55))):
                if plan:
                    y = y_of(plan)
                    self.create_line(0, y, w, y, fill=color, dash=(5, 4))
        if t.show_axis and self.axis:
            self._label(format_rate(top / 1.12, None, 0), w)

    def _line(self, coords: list[tuple[float, float]], color: str, width: float) -> None:
        if len(coords) == 1:
            x, y = coords[0]
            self.create_oval(x - 1.5, y - 1.5, x + 1.5, y + 1.5, fill=color, outline='')
        elif coords:
            flat = [c for xy in coords for c in xy]
            self.create_line(*flat, fill=color, width=width, smooth=len(coords) < 600, capstyle='round', joinstyle='round')
            if self.theme.finish == 'metal' and width >= 1.5:
                # Lichtreflex: feine helle Linie knapp ueber der Hauptlinie
                shine = [v - 0.8 if i % 2 else v for i, v in enumerate(flat)]
                self.create_line(*shine, fill=blend('#ffffff', color, 0.6), width=1, smooth=len(coords) < 600)

    def _label(self, text: str, w: int) -> None:
        font = (self.theme.font, 8)
        self.create_text(w - 6, 4, text=text, anchor='ne', fill=self.theme.color('muted'), font=font)

    # --- Zeichenregen (nur Theme-Option "rain") ---------------------------------------------------
    RAIN_CHARS = '0123456789ABCDEFアイウエオカキクケコサシスセソタチツテト$#*+<>=:'
    RAIN_STEP = 13

    def _rain_on(self) -> bool:
        return bool(getattr(self.theme, 'rain', False)) and self.kind == 'rate'

    def _rain_stop(self) -> None:
        if self._rain_job:
            try:
                self.after_cancel(self._rain_job)
            except tk.TclError:
                pass
            self._rain_job = None

    def _rain_layout(self, w: int, h: int) -> None:
        cols = list(range(7, max(8, w - 4), 17))
        if len(self._rain) == len(cols):
            return
        rnd = random.Random(w)
        self._rain = [[x, rnd.uniform(-h, h), rnd.uniform(1.5, 4.5),
                       [rnd.choice(self.RAIN_CHARS) for _ in range(rnd.randint(4, 9))]] for x in cols]

    def _rain_paint(self) -> None:
        self.delete('rain')
        if not self._rain_on():
            self._rain_stop()
            return
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or h < 12:
            return
        self._rain_layout(w, h)
        t = self.theme
        bg, fg = t.color('graph_bg'), t.color('down')
        font = (t.font, 8)
        for x, y, _speed, chars in self._rain:
            n = len(chars)
            for k, ch in enumerate(chars):
                yy = y - k * self.RAIN_STEP
                if 0 < yy < h:
                    alpha = 0.55 if k == 0 else 0.32 * (1 - k / n) + 0.04
                    self.create_text(x, yy, text=ch, fill=blend(fg, bg, alpha), font=font, tags=('rain',))
        self.tag_lower('rain')
        self.tag_lower('bg')
        if not self._rain_job:
            self._rain_job = self.after(110, self._rain_tick)

    def _rain_tick(self) -> None:
        self._rain_job = None
        if not self._rain_on():
            return
        if not self.winfo_viewable():
            self._rain_job = self.after(1000, self._rain_tick)
            return
        h = self.winfo_height()
        for col in self._rain:
            col[1] += col[2]
            if col[1] - len(col[3]) * self.RAIN_STEP > h:
                col[1] = random.uniform(-h * 0.6, 0)
                col[2] = random.uniform(1.5, 4.5)
            if random.random() < 0.15:
                col[3][random.randrange(len(col[3]))] = random.choice(self.RAIN_CHARS)
        self._rain_paint()
