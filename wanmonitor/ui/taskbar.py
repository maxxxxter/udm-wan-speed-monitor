"""Taskleisten-Anzeige: zwei Zeilen mit Download und Upload, direkt auf der Windows-Taskleiste neben der Uhr.

Windows bietet seit Version 11 keine Taskleisten-Erweiterungen mehr an. Deshalb ist die Anzeige ein
winziges randloses Fenster, das ueber der Taskleiste liegt und sich alle paar Sekunden wieder nach vorne holt.
Mit der Maus laesst es sich seitlich verschieben, die Position wird gemerkt.
"""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from typing import TYPE_CHECKING

from ..i18n import _
from ..winapi import hide_from_taskbar, taskbar_rect
from .widgets import ARROW_DOWN, ARROW_UP, format_rate, popup_menu

if TYPE_CHECKING:
    from ..app import App

WIDTH, HEIGHT = 118, 38


class TaskbarWidget(tk.Toplevel):
    def __init__(self, app: App) -> None:
        super().__init__(app.root)
        self.app = app
        self.overrideredirect(True)
        self.attributes('-topmost', True)
        self._drag = 0
        t = app.theme
        bar_color = '#1c1c1c' if t.dark else '#f3f3f3'
        text = '#ffffff' if t.dark else '#1b1b1b'
        self.configure(bg=bar_color)
        self.down = tk.Label(self, text=f'{ARROW_DOWN} --', bg=bar_color, fg=t.color('down') if t.dark else text,
                             font=(t.font, 9, 'bold'), anchor='e')
        self.down.pack(fill='x', padx=6, pady=(2, 0))
        self.up = tk.Label(self, text=f'{ARROW_UP} --', bg=bar_color, fg=t.color('up') if t.dark else text, font=(t.font, 9), anchor='e')
        self.up.pack(fill='x', padx=6)
        for widget in (self, self.down, self.up):
            widget.bind('<ButtonPress-1>', self._press)
            widget.bind('<B1-Motion>', self._move)
            widget.bind('<ButtonRelease-1>', lambda _e: self._save())
            widget.bind('<Double-Button-1>', lambda _e: self.app.restore())
            widget.bind('<Button-3>', self._menu)
        self.place_on_taskbar()
        self.after(100, lambda: hide_from_taskbar(self))
        self._keep_front()

    def place_on_taskbar(self) -> None:
        rect = taskbar_rect()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        if rect:
            left, top, right, bottom = rect
        else:
            left, top, right, bottom = 0, sh - 48, sw, sh
        available = max(24, bottom - top - 4)
        width, height = self._fit(available)
        x = self.app.config.get('taskbar_x', -1)
        if x < 0:
            x = right - width - 260  # links neben Infobereich und Uhr
        y = top + (bottom - top - height) // 2
        if bottom - top > right - left:  # senkrechte Taskleiste
            x, y = left + 2, bottom - 220
        self.geometry(f'{width}x{height}+{x}+{y}')

    def _fit(self, available: int) -> tuple[int, int]:
        """Groesse aus der Schrift ableiten statt fester Pixel: beide Zeilen muessen in die Taskleiste passen.
        Ist sie zu niedrig (Skalierung, grosse Schrift), wird die Schrift schrittweise kleiner."""
        scale = max(1.0, self.winfo_fpixels('1i') / 96)
        family = self.app.theme.font
        for size in (9, 8, 7):
            self.down.configure(font=(family, size, 'bold'))
            self.up.configure(font=(family, size))
            self.update_idletasks()
            if self.winfo_reqheight() <= available:
                break
        units, font = self.app.config.get('units'), tkfont.Font(font=self.down.cget('font'))
        widest = max(font.measure(f'{ARROW_DOWN} {format_rate(v, units)}') for v in (888.8e9, 888.8e6, 888.8e3, 888.8))
        width = max(int(WIDTH * scale), widest + int(14 * scale))
        return width, min(available, max(int(HEIGHT * scale), self.winfo_reqheight()))

    def _keep_front(self) -> None:
        if not self.winfo_exists():
            return
        try:
            self.attributes('-topmost', True)
            self.lift()
        except tk.TclError:
            return
        self.after(2000, self._keep_front)

    def update_values(self, down: float | None, up: float | None) -> None:
        units = self.app.config.get('units')
        self.down.configure(text=f'{ARROW_DOWN} {format_rate(down, units)}')
        self.up.configure(text=f'{ARROW_UP} {format_rate(up, units)}')

    def _press(self, event) -> None:
        self._drag = event.x_root - self.winfo_x()

    def _move(self, event) -> None:
        self.geometry(f'+{event.x_root - self._drag}+{self.winfo_y()}')

    def _save(self) -> None:
        self.app.config['taskbar_x'] = self.winfo_x()
        self.app.save_config()

    def _menu(self, event) -> None:
        menu = popup_menu(self, self)
        menu.add_command(label=_('Fenster zeigen'), command=self.app.restore)
        menu.add_command(label=_('Position zurücksetzen'), command=self._reset)
        menu.add_command(label=_('Taskleisten-Anzeige aus'), command=self.app.toggle_taskbar)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _reset(self) -> None:
        self.app.config['taskbar_x'] = -1
        self.app.save_config()
        self.place_on_taskbar()
