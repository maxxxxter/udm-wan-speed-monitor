"""Mini-Fenster: randlos, aktive Leitung mit Mini-Kurve. Verschiebbar, Position wird gemerkt.

Zwei Arten: schwebend (immer im Vordergrund) oder als Desktop-Widget (ganz hinten auf dem Desktop,
ohne Taskleisten-Eintrag, springt beim Anklicken nicht nach vorn). Die Ecke unten rechts zieht das Fenster
groesser oder kleiner; Zahlen und Kurve wachsen mit, die Groesse wird gemerkt."""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from typing import TYPE_CHECKING

from unifi_core import Snapshot

from .. import winapi
from ..i18n import _
from .chart import Chart, Point
from .widgets import ARROW_DOWN, ARROW_UP, format_rate, popup_menu

BASE_VALUE_SIZE = 12   # Schriftgroesse der Zahlen bei automatischer Groesse
BASE_INFO_SIZE = 8
MAX_SCALE = 4.0

if TYPE_CHECKING:
    from ..app import App


class MiniWindow(tk.Toplevel):
    def __init__(self, app: App) -> None:
        super().__init__(app.root)
        self.app = app
        self.overrideredirect(True)
        self._drag = (0, 0)
        self._grip_start: tuple[int, int, int, int] | None = None
        self._keeper = None
        self.build()
        x, y = app.config.get('mini_x', -1), app.config.get('mini_y', -1)
        if x >= 0 and y >= 0 and not winapi.on_screen(x, y, 260, 80):
            x = y = -1   # Monitor abgesteckt: an die Standardstelle
        # Position setzen, bevor Tk das Fenster zum Ausmessen zeichnet; sonst bleibt es oben links kleben
        self.geometry(f'+{x}+{y}' if x >= 0 and y >= 0 else
                      f'+{self.winfo_screenwidth() - 300}+{self.winfo_screenheight() - 160}')
        width, height = self._size()
        if x < 0 or y < 0:
            x, y = self.winfo_screenwidth() - width - 50, self.winfo_screenheight() - height - 74
        self._place(width, height, x, y)
        self.apply_mode()

    def _min_size(self) -> tuple[int, int]:
        """Kleinste Groesse passend zur Windows-Skalierung und zur breitesten Zahl, damit Download und Upload nie
        ueberlappen. Gemessen mit der Grundschrift, unabhaengig von einer gewaehlten Vergroesserung."""
        scale = max(1.0, self.winfo_fpixels('1i') / 96)
        units = self.app.config.get('units', 'bits')
        font = tkfont.Font(family=self.app.theme.font, size=BASE_VALUE_SIZE, weight='bold')
        widest = max(font.measure(f'{ARROW_DOWN} {format_rate(v, units)}') for v in (888.8e9, 888.8e6, 888.8e3, 888.8))
        width = max(int(250 * scale), 2 * widest + int(48 * scale))
        self._set_font_scale(1.0)
        self.update_idletasks()
        height = max(int(86 * scale), self.winfo_reqheight())
        return width, height

    def _size(self) -> tuple[int, int]:
        """Gemerkte eigene Groesse, aber nie kleiner als noetig und nie groesser als MAX_SCALE."""
        min_w, min_h = self._min_size()
        width = int(self.app.config.get('mini_width') or 0)
        height = int(self.app.config.get('mini_height') or 0)
        width = min(max(width, min_w), int(min_w * MAX_SCALE))
        height = min(max(height, min_h), int(min_h * MAX_SCALE))
        self._min = (min_w, min_h)
        return width, height

    def _set_font_scale(self, factor: float) -> None:
        font = self.app.theme.font
        value = (font, max(BASE_VALUE_SIZE, round(BASE_VALUE_SIZE * factor)), 'bold')
        self.down.configure(font=value)
        self.up.configure(font=value)
        self.info.configure(font=(font, max(BASE_INFO_SIZE, round(BASE_INFO_SIZE * factor))))

    def _apply_scale(self, width: int, height: int) -> None:
        min_w, min_h = getattr(self, '_min', (width, height))
        self._set_font_scale(max(1.0, min(width / min_w, height / min_h, MAX_SCALE)))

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
        self._dims = (width, height)
        self._apply_scale(width, height)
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
        self.grip = tk.Canvas(self, width=12, height=12, bg=t.color('card'), highlightthickness=0,
                              cursor='size_nw_se' if winapi.IS_WINDOWS else 'bottom_right_corner')
        for offset in (3, 7, 11):
            self.grip.create_line(offset, 12, 12, offset, fill=t.color('muted'))
        self.grip.place(relx=1.0, rely=1.0, x=-2, y=-2, anchor='se')
        self.grip.bind('<ButtonPress-1>', self._grip_press)
        self.grip.bind('<B1-Motion>', self._grip_move)
        self.grip.bind('<ButtonRelease-1>', self._grip_release)
        self.grip.bind('<Double-Button-1>', lambda _e: (self.reset_size(), 'break')[1])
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
        self.down.configure(text=f'{ARROW_DOWN} {format_rate(reading.down_or_none, units)}')
        self.up.configure(text=f'{ARROW_UP} {format_rate(reading.up_or_none, units)}')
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

    # Die Griff-Handler geben 'break' zurueck, sonst laufen ueber die Bindtags auch Verschieben und
    # Doppelklick (Hauptfenster oeffnen) des Toplevels mit.
    def _grip_press(self, event) -> str:
        self._grip_start = (event.x_root, event.y_root, *self._dims)
        return 'break'

    def _grip_move(self, event) -> str:
        if self._grip_start is None:
            return 'break'
        x0, y0, w0, h0 = self._grip_start
        min_w, min_h = getattr(self, '_min', (w0, h0))
        width = min(max(min_w, w0 + event.x_root - x0), int(min_w * MAX_SCALE))
        height = min(max(min_h, h0 + event.y_root - y0), int(min_h * MAX_SCALE))
        self._place(width, height, *self._pos)
        return 'break'

    def _grip_release(self, _event) -> str:
        if self._grip_start is None:
            return 'break'
        self._grip_start = None
        self.app.config['mini_width'], self.app.config['mini_height'] = self._dims
        self.app.save_config()
        return 'break'

    def reset_size(self) -> None:
        """Zurueck zur automatischen Groesse."""
        self.app.config['mini_width'] = self.app.config['mini_height'] = 0
        self.app.save_config()
        self.resize()

    def _menu(self, event) -> None:
        menu = popup_menu(self, self)
        on_desktop = tk.BooleanVar(self, value=self.on_desktop)
        menu.vars.append(on_desktop)
        menu.add_command(label=_('Fenster anzeigen'), command=self.app.restore)
        menu.add_command(label=_('Statistik und Ausfälle …'), command=self.app.open_stats)
        menu.add_checkbutton(label=_('Als Desktop-Widget (hinter allen Fenstern)'), command=self.toggle_desktop,
                             variable=on_desktop)
        menu.add_command(label=_('Größe zurücksetzen'), command=self.reset_size)
        menu.add_command(label=_('Mini-Fenster schließen'), command=self.app.toggle_mini)
        menu.add_command(label=_('Beenden'), command=self.app.quit)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
