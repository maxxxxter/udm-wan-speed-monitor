"""Kleine Bausteine fuer die Oberflaeche: Formatierung, abgerundete Flaechen, flache Buttons."""
from __future__ import annotations

import tkinter as tk
from typing import Callable

from ..i18n import number
from ..theme import Theme, blend

ARROW_DOWN = '↓'
ARROW_UP = '↑'


_families: set[str] | None = None
FALLBACK_FONTS = ('Segoe UI', 'Segoe UI Variable Text', 'Inter', 'DejaVu Sans', 'Helvetica')


def resolve_font(root: tk.Misc, name: str) -> str:
    """Gibt ``name`` zurueck, wenn die Schrift installiert ist, sonst die erste vorhandene Ersatzschrift."""
    global _families
    if _families is None:
        from tkinter import font
        _families = set(font.families(root))
    if name in _families:
        return name
    for candidate in FALLBACK_FONTS:
        if candidate in _families:
            return candidate
    return 'TkDefaultFont'


def format_rate(bps: float | None, units: str = 'bits', digits: int | None = None) -> str:
    if bps is None:
        return '--'
    if units == 'bytes':
        value, labels = bps / 8, ('B/s', 'KB/s', 'MB/s', 'GB/s')
    else:
        value, labels = bps, ('bit/s', 'Kbit/s', 'Mbit/s', 'Gbit/s')
    index = 0
    while value >= 1000 and index < len(labels) - 1:
        value /= 1000
        index += 1
    if digits is None:
        digits = 0 if value >= 100 else 1 if value >= 10 else 2
    return f'{number(value, digits)} {labels[index]}'


def format_short(bps: float | None) -> str:
    """Kurzform fuer Tray-Symbol und Mini-Fenster: 847M, 1.2G, 35k."""
    if bps is None:
        return '--'
    for limit, suffix in ((1e9, 'G'), (1e6, 'M'), (1e3, 'k')):
        if bps >= limit:
            value = bps / limit
            return f'{value:.1f}{suffix}' if value < 10 else f'{value:.0f}{suffix}'
    return f'{bps:.0f}'


def format_bytes(count: float) -> str:
    value, labels, index = float(count), ('B', 'KB', 'MB', 'GB', 'TB'), 0
    while value >= 1000 and index < len(labels) - 1:
        value /= 1000
        index += 1
    return f'{number(value, 1 if value < 100 else 0)} {labels[index]}'


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return '--'
    seconds = int(seconds)
    if seconds < 60:
        return f'{seconds} s'
    if seconds < 3600:
        return f'{seconds // 60} min {seconds % 60:02d} s'
    if seconds < 86400:
        return f'{seconds // 3600} h {seconds % 3600 // 60:02d} min'
    return f'{seconds // 86400} d {seconds % 86400 // 3600} h'


def round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kw) -> int:
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    if r < 1:
        return canvas.create_rectangle(x1, y1, x2, y2, **kw)
    points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
              x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(points, smooth=True, **kw)


class FlatButton(tk.Label):
    """Flacher Button, der sich vollstaendig ueber das Theme faerben laesst (tk.Button kann das unter Windows nicht)."""

    def __init__(self, parent: tk.Misc, text: str, command: Callable[[], None] | None, theme: Theme,
                 role: str = 'plain', padx: int = 10, pady: int = 4, font=None) -> None:
        super().__init__(parent, text=text, cursor='hand2', padx=padx, pady=pady, font=font, takefocus=1)
        self.command = command
        self.role = role
        self.selected = False
        self.apply_theme(theme)
        self.bind('<Button-1>', self._click)
        self.bind('<Return>', self._click)
        self.bind('<space>', self._click)
        self.bind('<Enter>', lambda _e: self._paint(hover=True))
        self.bind('<Leave>', lambda _e: self._paint())

    def apply_theme(self, theme: Theme) -> None:
        self.theme = theme
        self._paint()

    def set_selected(self, selected: bool) -> None:
        self.selected = selected
        self._paint()

    def _colors(self) -> tuple[str, str]:
        t = self.theme
        base = t.color('title_bar') if self.role == 'title' else t.color('card')
        if self.role == 'accent' or self.selected:
            return t.color('accent'), t.color('background')
        return base, t.color('text')

    def _paint(self, hover: bool = False) -> None:
        bg, fg = self._colors()
        if hover:
            bg = blend(self.theme.color('text'), bg, 0.12)
        try:
            self.configure(bg=bg, fg=fg, highlightthickness=0)
        except tk.TclError:
            pass

    def _click(self, _event=None) -> None:
        if self.command:
            self.command()
