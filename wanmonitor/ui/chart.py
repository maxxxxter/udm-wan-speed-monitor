"""Verlaufsgrafik auf einem Tk-Canvas: Download als Flaeche/Linie/Saeulen, Upload als Linie, Tarif-Linie, Raster."""
from __future__ import annotations

import tkinter as tk
from typing import Sequence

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
        self.bind('<Configure>', lambda _e: self.draw())

    def apply_theme(self, theme: Theme, parent_bg: str) -> None:
        self.theme = theme
        self.configure(bg=parent_bg)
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
        round_rect(self, 0, 0, w, h, radius, fill=t.color('graph_bg'), outline='')
        pad_top = 4
        inner_h = h - pad_top - 2
        if self.kind == 'ping':
            values = [p[3] for p in self.points if p[3] is not None]
            top = max(values + [20.0]) * 1.2
        else:
            values = [max(p[1], p[2]) for p in self.points]
            top = max(values + [1e6])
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

        if self.kind == 'ping':
            coords = [(x_of(p[0]), y_of(p[3])) for p in self.points if p[3] is not None]
            self._line(coords, t.color('ping'), lw * 0.8)
            if t.show_axis and self.axis and values:
                self._label(f'{max(values):.0f} ms max', w)
            return

        down = [(x_of(p[0]), y_of(p[1])) for p in self.points]
        up = [(x_of(p[0]), y_of(p[2])) for p in self.points]
        style = t.graph_style
        if style == 'bars':
            slot = max(2.0, w / max(1, min(len(self.points), 400)))
            for (x, y), (_, yu) in zip(down, up):
                self.create_rectangle(x - slot * 0.42, y, x + slot * 0.08, h, fill=t.color('down'), outline='')
                self.create_rectangle(x + slot * 0.08, yu, x + slot * 0.42, h, fill=t.color('up'), outline='')
        else:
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
