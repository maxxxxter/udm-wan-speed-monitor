"""Kleine Bausteine fuer die Oberflaeche: Formatierung, abgerundete Flaechen, flache Buttons."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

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


def popup_menu(owner, master: tk.Misc, **options) -> tk.Menu:
    """Neues Kontextmenue fuer `owner`. Das vorige Menue desselben Besitzers wird dabei zerstoert, sonst sammeln
    sich bei jedem Rechtsklick Menues samt Befehlen an, bis das Fenster geschlossen wird. Variablen fuer Haken
    gehoeren in `menu.vars`, damit sie so lange leben wie das Menue."""
    old = getattr(owner, '_popup_menu', None)
    if old is not None:
        try:
            old.destroy()
        except tk.TclError:
            pass
    menu = tk.Menu(master, tearoff=False, **options)
    menu.vars = []
    owner._popup_menu = menu
    return menu


def round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kw) -> int:
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    if r < 1:
        return canvas.create_rectangle(x1, y1, x2, y2, **kw)
    points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
              x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(points, smooth=True, **kw)


def paint_metal_edge(canvas: tk.Canvas, w: int, h: int, theme: Theme) -> None:
    """Gebuerstete Metallkante: helle Oberkante, dunklere Unterkante und ein feiner Glanzstreifen oben."""
    r = max(0, min(theme.radius, w // 2, h // 2))
    light = blend('#ffffff', theme.color('border'), 0.45)
    dark = blend('#000000', theme.color('border'), 0.35)
    canvas.create_line(r, 1, w - r, 1, fill=light)
    canvas.create_line(r + 6, 2, w - r - 6, 2, fill=blend(light, theme.color('card'), 0.35))
    canvas.create_line(r, h - 2, w - r, h - 2, fill=dark)
    if r:
        canvas.create_arc(1, 1, 2 * r, 2 * r, start=90, extent=90, style='arc', outline=light)
        canvas.create_arc(w - 2 * r - 1, 1, w - 2, 2 * r, start=0, extent=90, style='arc', outline=light)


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
        # sichtbarer Tastaturfokus (Tab): Rahmen in der Akzentfarbe
        self.bind('<FocusIn>', lambda _e: self._paint())
        self.bind('<FocusOut>', lambda _e: self._paint())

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
            focused = self.focus_displayof() is self
        except (tk.TclError, KeyError):
            focused = False
        try:
            self.configure(bg=bg, fg=fg, highlightthickness=2, highlightbackground=bg,
                           highlightcolor=self.theme.color('accent'))
            if not focused:
                self.configure(highlightcolor=bg)
        except tk.TclError:
            pass

    def _click(self, _event=None) -> None:
        if self.command:
            self.command()


class PinButton(tk.Canvas):
    """Kleine Pin-Nadel: aufrecht und in Akzentfarbe = immer im Vordergrund, schraeg und dezent = normal.

    Die Nadel wird gezeichnet statt als Emoji gesetzt, damit sie in jeder Schrift gleich fein aussieht.
    """

    SIZE = 22

    def __init__(self, parent: tk.Misc, theme: Theme, pinned: bool, command: Callable[[], None], tooltip: Callable[[bool], str]) -> None:
        super().__init__(parent, width=self.SIZE + 8, height=self.SIZE, highlightthickness=0, bd=0, cursor='hand2',
                         bg=theme.color('title_bar'))
        self.theme = theme
        self.pinned = pinned
        self.command = command
        self.tooltip = tooltip
        self.hover = False
        self._tip: tk.Toplevel | None = None
        self.bind('<Button-1>', lambda _e: self.command())
        self.bind('<Enter>', self._enter)
        self.bind('<Leave>', self._leave)
        self.draw()

    def set_pinned(self, pinned: bool) -> None:
        self.pinned = pinned
        self.draw()

    def draw(self) -> None:
        import math
        t = self.theme
        self.delete('all')
        base = t.color('title_bar')
        self.configure(bg=blend(t.color('text'), base, 0.10) if self.hover else base)
        color = t.color('accent') if self.pinned else t.color('muted')
        if self.hover and not self.pinned:
            color = t.color('text')
        cx, cy = (self.SIZE + 8) / 2, self.SIZE / 2
        angle = 0 if self.pinned else math.radians(45)

        def point(x: float, y: float) -> tuple[float, float]:
            # um die Mitte drehen; y waechst nach unten
            return (cx + x * math.cos(angle) - y * math.sin(angle), cy + x * math.sin(angle) + y * math.cos(angle))

        head = [point(-4, -8), point(4, -8), point(3, -6), point(3, -1), point(5.5, 1.5), point(-5.5, 1.5), point(-3, -1), point(-3, -6)]
        self.create_polygon([c for xy in head for c in xy], fill=color, outline=color, smooth=False)
        x1, y1 = point(0, 1.5)
        x2, y2 = point(0, 8.5)
        self.create_line(x1, y1, x2, y2, fill=color, width=1.4, capstyle='round')
        if self.pinned:
            self.create_oval(cx - 1.6, cy + 8.2, cx + 1.6, cy + 9.8, fill=blend(color, base, 0.45), outline='')

    def _enter(self, _event=None) -> None:
        self.hover = True
        self.draw()
        self.after(450, self._show_tip)

    def _leave(self, _event=None) -> None:
        self.hover = False
        self.draw()
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None

    def _show_tip(self) -> None:
        if not self.hover or self._tip is not None:
            return
        t = self.theme
        tip = tk.Toplevel(self)
        tip.overrideredirect(True)
        tip.attributes('-topmost', True)
        tk.Label(tip, text=self.tooltip(self.pinned), bg=t.color('card'), fg=t.color('text'), font=(t.font, 9),
                 padx=8, pady=4, highlightthickness=1, highlightbackground=t.color('border')).pack()
        tip.geometry(f'+{self.winfo_rootx() - 60}+{self.winfo_rooty() + self.SIZE + 6}')
        self._tip = tip
