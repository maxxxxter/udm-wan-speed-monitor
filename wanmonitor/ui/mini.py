"""Mini-Fenster: randlos, aktive Leitung mit Mini-Kurve. Verschiebbar, Position wird gemerkt.

Zwei Arten: schwebend (immer im Vordergrund) oder als Desktop-Widget (ganz hinten auf dem Desktop,
ohne Taskleisten-Eintrag, springt beim Anklicken nicht nach vorn)."""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from typing import TYPE_CHECKING

from unifi_core import Snapshot

from .. import winapi
from ..i18n import _
from .chart import Chart, Point
from .widgets import ARROW_DOWN, ARROW_UP, format_rate

if TYPE_CHECKING:
    from ..app import App


class MiniWindow(tk.Toplevel):
    def __init__(self, app: 'App') -> None:
        super().__init__(app.root)
        self.app = app
        self.overrideredirect(True)
        self._drag = (0, 0)
        self._keeper = None
        self.build()
        x, y = app.config.get('mini_x', -1), app.config.get('mini_y', -1)
        # Position setzen, bevor Tk das Fenster zum Ausmessen zeichnet; sonst bleibt es oben links kleben
        self.geometry(f'+{x}+{y}' if x >= 0 and y >= 0 else
                      f'+{self.winfo_screenwidth() - 300}+{self.winfo_screenheight() - 160}')
        width, height = self._size()
        if x < 0 or y < 0:
            x, y = self.winfo_screenwidth() - width - 50, self.winfo_screenheight() - height - 74
        self._place(width, height, x, y)
        self.apply_mode()

    def _size(self) -> tuple[int, int]:
        """Groesse passend zur Windows-Skalierung und zur breitesten Zahl, damit Download und Upload nie ueberlappen."""
        scale = max(1.0, self.winfo_fpixels('1i') / 96)
        units = self.app.config.get('units', 'bits')
        font = tkfont.Font(font=self.down.cget('font'))
        widest = max(font.measure(f'{ARROW_DOWN} {format_rate(v, units)}') for v in (888.8e9, 888.8e6, 888.8e3, 888.8))
        width = max(int(250 * scale), 2 * widest + int(48 * scale))
        self.update_idletasks()
        height = max(int(86 * scale), self.winfo_reqheight())
        return width, height

    def resize(self) -> None:
        """Nach Theme- oder Einheitenwechsel die Groesse neu bestimmen, Position bleibt."""
        width, height = self._size()
        # Eigene Position statt winfo_x: die meldet vor dem ersten Zeichnen noch 0,0
        self._place(width, height, *self._pos)

    def _place(self, width: int, height: int, x: int, y: int) -> None:
        # Nicht ueber den Rand der gesamten Monitorflaeche hinauswachsen; Zusatzmonitore bleiben erlaubt
        left, top, right, bottom = winapi.virtual_screen() or (0, 0, self.winfo_screenwidth(), self.winfo_screenheight())
        x = max(left, min(x, right - width))
        y = max(top, min(y, bottom - height))
        self._pos = (x, y)
        self.geometry(f'{width}x{height}+{x}+{y}')

    @property
    def on_desktop(self) -> bool:
        return bool(self.app.config.get('mini_desktop'))

    def apply_mode(self) -> None:
        """Schwebend oder Desktop-Widget; beim Desktop-Widget regelmaessig wieder nach hinten legen."""
        if self._keeper is not None:
            self.after_cancel(self._keeper)
            self._keeper = None
        self.attributes('-topmost', not self.on_desktop)
        self.update_idletasks()
        winapi.pin_to_desktop(self, self.on_desktop)
        if self.on_desktop:
            self._keep_behind()

    def _keep_behind(self) -> None:
        winapi.pin_to_desktop(self, True)
        self._keeper = self.after(2000, self._keep_behind)

    def toggle_desktop(self) -> None:
        self.app.config['mini_desktop'] = not self.on_desktop
        self.app.save_config()
        self.apply_mode()

    def build(self) -> None:
        for child in self.winfo_children():
            child.destroy()
        t = self.app.theme
        self.configure(bg=t.color('border'))
        try:
            self.attributes('-alpha', max(0.75, t.opacity))
        except tk.TclError:
            pass
        body = tk.Frame(self, bg=t.color('card'))
        body.pack(fill='both', expand=True, padx=1, pady=1)
        row = tk.Frame(body, bg=t.color('card'))
        row.pack(fill='x', padx=8, pady=(5, 0))
        self.down = tk.Label(row, text=f'{ARROW_DOWN} --', bg=t.color('card'), fg=t.color('down'), font=(t.font, 12, 'bold'))
        self.down.pack(side='left')
        self.up = tk.Label(row, text=f'{ARROW_UP} --', bg=t.color('card'), fg=t.color('up'), font=(t.font, 12, 'bold'))
        self.up.pack(side='right')
        self.info = tk.Label(body, text='', bg=t.color('card'), fg=t.color('muted'), font=(t.font, 8), anchor='w')
        self.info.pack(fill='x', padx=8)
        self.chart = Chart(body, t, height=30)
        self.chart.axis = False
        self.chart.configure(bg=t.color('card'))
        self.chart.pack(fill='both', expand=True, padx=6, pady=(0, 5))
        for widget in (self, body, row, self.down, self.up, self.info, self.chart):
            widget.bind('<ButtonPress-1>', self._press)
            widget.bind('<B1-Motion>', self._move)
            widget.bind('<ButtonRelease-1>', self._release)
            widget.bind('<Double-Button-1>', lambda _e: self.app.restore())
            widget.bind('<Button-3>', self._menu)

    def update_values(self, snapshot: Snapshot, points: list[Point], span: float, now: float) -> None:
        index = self.app.display_index(snapshot)
        reading = snapshot.get(index) if index else None
        if reading is None:
            return
        units = self.app.config.get('units', 'bits')
        self.down.configure(text=f'{ARROW_DOWN} {format_rate(reading.down_bps, units)}')
        self.up.configure(text=f'{ARROW_UP} {format_rate(reading.up_bps, units)}')
        ping = '' if reading.latency_ms is None else f"  ·  {_('Ping')} {reading.latency_ms:.0f} ms"
        self.info.configure(text=f'{self.app.wan_label(reading.index)}{ping}')
        self.chart.set_data(points, span, now)

    def show_no_data(self) -> None:
        self.down.configure(text=f'{ARROW_DOWN} --')
        self.up.configure(text=f'{ARROW_UP} --')
        self.info.configure(text=_('keine Daten'))
        self.chart.set_data([], 120, 0)

    def _press(self, event) -> None:
        self._drag = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def _move(self, event) -> None:
        self.geometry(f'+{event.x_root - self._drag[0]}+{event.y_root - self._drag[1]}')

    def _release(self, _event) -> None:
        self._pos = (self.winfo_x(), self.winfo_y())
        self.app.config['mini_x'], self.app.config['mini_y'] = self._pos
        self.app.save_config()

    def _menu(self, event) -> None:
        menu = tk.Menu(self, tearoff=False)
        menu.add_command(label=_('Fenster anzeigen'), command=self.app.restore)
        menu.add_command(label=_('Statistik und Ausfälle …'), command=self.app.open_stats)
        menu.add_checkbutton(label=_('Als Desktop-Widget (hinter allen Fenstern)'), command=self.toggle_desktop,
                             variable=tk.BooleanVar(self, value=self.on_desktop))
        menu.add_command(label=_('Mini-Fenster schließen'), command=self.app.toggle_mini)
        menu.add_command(label=_('Beenden'), command=self.app.quit)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
