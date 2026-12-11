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


# Einheiten: Kennung -> (Faktor auf bit/s, Stufen, Basis). Stufen None = feste Einheit.
UNIT_SPECS: dict[str, tuple[float, tuple[str, ...], int]] = {
    'bits': (1, ('bit/s', 'kbit/s', 'Mbit/s', 'Gbit/s', 'Tbit/s'), 1000),
    'bps': (1, ('bps', 'kbps', 'Mbps', 'Gbps', 'Tbps'), 1000),
    'mbit': (1e6, ('Mbit/s',), 0),
    'gbit': (1e9, ('Gbit/s',), 0),
    'bytes': (8, ('B/s', 'kB/s', 'MB/s', 'GB/s', 'TB/s'), 1000),
    'mbyte': (8e6, ('MB/s',), 0),
    'bytes_bin': (8, ('B/s', 'KiB/s', 'MiB/s', 'GiB/s', 'TiB/s'), 1024),
}
UNIT_LABELS: dict[str, str] = {
    'bits': 'Automatisch: kbit/s, Mbit/s, Gbit/s',
    'bps': 'Automatisch: kbps, Mbps, Gbps',
    'mbit': 'Immer Mbit/s',
    'gbit': 'Immer Gbit/s',
    'bytes': 'Automatisch: kB/s, MB/s, GB/s',
    'mbyte': 'Immer MB/s',
    'bytes_bin': 'Binär: KiB/s, MiB/s, GiB/s',
}
_default_units = 'bits'


def set_default_units(units: str) -> None:
    """Merkt sich die eingestellte Einheit fuer Stellen, die keine Konfiguration kennen (Graph-Achse, Statistik)."""
    global _default_units
    _default_units = units if units in UNIT_SPECS else 'bits'


def default_units() -> str:
    return _default_units


def _auto_digits(value: float) -> int:
    return 0 if value >= 100 else 1 if value >= 10 else 2


def format_rate(bps: float | None, units: str | None = None, digits: int | None = None) -> str:
    """Formatiert bit/s in der gewaehlten Einheit. ``digits`` gilt nur fuer Werte ab 10, kleinere bleiben lesbar."""
    if bps is None:
        return '--'
    factor, labels, base = UNIT_SPECS.get(units or _default_units, UNIT_SPECS['bits'])
    value, index = bps / factor, 0
    if base:
        while value >= base and index < len(labels) - 1:
            value /= base
            index += 1
    if digits is None or (value < 10 and value != int(value)):
        digits = _auto_digits(value)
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


def format_bytes(count: float, units: str | None = None) -> str:
    """Datenmenge; im Binaer-Modus in KiB/MiB/GiB, sonst dezimal wie Router und Provider."""
    binary = (units or _default_units) == 'bytes_bin'
    base = 1024 if binary else 1000
    labels = ('B', 'KiB', 'MiB', 'GiB', 'TiB') if binary else ('B', 'kB', 'MB', 'GB', 'TB')
    value, index = float(count), 0
    while value >= base and index < len(labels) - 1:
        value /= base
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
