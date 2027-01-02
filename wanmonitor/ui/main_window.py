"""Hauptfenster: eigene Titelleiste, eine Karte je WAN, Zeitraum-Auswahl, Statuszeile."""
from __future__ import annotations

import time
import tkinter as tk
from typing import TYPE_CHECKING

from unifi_core import Snapshot, WanReading

from .. import LICENSE_LINE, __version__
from ..config import RANGES, plan_for, wan_name
from ..extras import nat_kind
from ..i18n import _, number
from ..theme import Theme, blend
from ..winapi import IS_WINDOWS
from .chart import Chart, Point
from .top_clients import TopPanel, draw_padlock
from .widgets import ARROW_DOWN, ARROW_UP, FlatButton, PinButton, format_rate, paint_metal_edge, popup_menu, round_rect

if TYPE_CHECKING:
    from ..app import App


class Meter(tk.Canvas):
    """Schmaler Balken fuer die Tarif-Auslastung, ab 70 % gelb, ab 90 % rot."""

    def __init__(self, parent: tk.Misc, theme: Theme) -> None:
        super().__init__(parent, width=10, height=5, highlightthickness=0, bd=0)
        self.theme = theme
        self.ratio: float | None = None
        self.color = theme.color('down')
        self.bind('<Configure>', lambda _e: self.draw())

    def set(self, ratio: float | None, color: str) -> None:
        self.ratio, self.color = ratio, color
        self.draw()

    def draw(self) -> None:
        self.delete('all')
        w, h = self.winfo_width(), self.winfo_height()
        if self.ratio is None or w < 4:
            return
        self.create_rectangle(0, 0, w, h, fill=self.theme.color('grid'), outline='')
        ratio = max(0.0, min(1.0, self.ratio))
        color = self.theme.color('error') if ratio >= 0.9 else self.theme.color('warning') if ratio >= 0.7 else self.color
        self.create_rectangle(0, 0, w * ratio, h, fill=color, outline='')
        if self.theme.finish == 'metal' and ratio > 0:
            self.create_line(0, 0, w * ratio, 0, fill=blend('#ffffff', color, 0.55))


class WanCard(tk.Frame):
    def __init__(self, parent: tk.Misc, window: MainWindow, wan: int) -> None:
        self.window = window
        self.app = window.app
        self.wan = wan
        t = window.theme
        super().__init__(parent, bg=t.color('background'))
        self.canvas_bg = tk.Canvas(self, highlightthickness=0, bd=0, bg=t.color('background'))
        self.canvas_bg.place(x=0, y=0, relwidth=1, relheight=1)
        self.body = tk.Frame(self, bg=t.color('card'))
        self.body.pack(fill='both', expand=True, padx=max(2, t.radius // 3), pady=max(2, t.radius // 3))
        self.bind('<Configure>', self._paint_bg)
        card = t.color('card')
        head = tk.Frame(self.body, bg=card)
        head.pack(fill='x')
        self.title = tk.Label(head, text=wan_name(self.app.config, wan), bg=card, fg=t.color('text'), anchor='w')
        self.title.pack(side='left')
        self.isp = tk.Label(head, text='', bg=card, fg=t.color('muted'), anchor='w')
        self.isp.pack(side='left', padx=(8, 0))
        self.nat = tk.Label(head, text='', bg=card, fg=t.color('warning'), anchor='w', cursor='hand2')
        self.nat_kind = ''
        self.nat.bind('<Button-1>', lambda _e: self._explain_nat())
        self.chip = tk.Label(head, text='', bg=card, fg=t.color('muted'), padx=6)
        self.chip.pack(side='right')

        values = tk.Frame(self.body, bg=card)
        values.pack(fill='x', pady=(2, 0))
        self.down_col = tk.Frame(values, bg=card)
        self.down_col.pack(side='left', fill='x', expand=True)
        self.up_col = tk.Frame(values, bg=card)
        self.up_col.pack(side='left', fill='x', expand=True, padx=(12, 0))
        self.down = tk.Label(self.down_col, text=f'{ARROW_DOWN} --', bg=card, fg=t.color('down'), anchor='w')
        self.down.pack(fill='x')
        self.down_meter = Meter(self.down_col, t)
        self.down_util = tk.Label(self.down_col, text='', bg=card, fg=t.color('muted'), anchor='w')
        self.up = tk.Label(self.up_col, text=f'{ARROW_UP} --', bg=card, fg=t.color('up'), anchor='w')
        self.up.pack(fill='x')
        self.up_meter = Meter(self.up_col, t)
        self.up_util = tk.Label(self.up_col, text='', bg=card, fg=t.color('muted'), anchor='w')
        for meter, label, direction in ((self.down_meter, self.down_util, 'down'), (self.up_meter, self.up_util, 'up')):
            if plan_for(self.app.config, wan, direction):
                meter.configure(bg=card)
                meter.pack(fill='x', pady=(2, 0))
                label.pack(fill='x')

        self.chart: Chart | None = None
        self.ping_chart: Chart | None = None
        if t.layout != 'numbers':
            self.chart = Chart(self.body, t, height=64 if t.layout == 'compact' else 96)
            self.chart.configure(bg=card)
            self.chart.pack(fill='both', expand=True, pady=(6, 0))
            if t.show_ping and t.layout != 'compact':
                self.ping_chart = Chart(self.body, t, height=26, kind='ping')
                self.ping_chart.configure(bg=card)
                self.ping_chart.pack(fill='x', pady=(3, 0))
        foot = tk.Frame(self.body, bg=card)
        foot.pack(fill='x', pady=(3, 0))
        self.ping = tk.Label(foot, text=_('Ping') + ' --', bg=card, fg=t.color('ping') if t.show_ping else t.color('muted'), anchor='w')
        self.ping.pack(side='left')
        self.peaks = tk.Label(foot, text='', bg=card, fg=t.color('muted'), anchor='e')
        self.peaks.pack(side='right')
        self.extra = tk.Label(foot, text='', bg=card, fg=t.color('muted'), anchor='w')
        self.extra.pack(side='left', padx=(10, 0))
        for widget in (self, self.body, head, self.title, self.isp):
            widget.bind('<Double-Button-1>', lambda _e: self.app.open_settings('display'))

    def _paint_bg(self, _event=None) -> None:
        t = self.window.theme
        c = self.canvas_bg
        c.delete('all')
        w, h = self.winfo_width(), self.winfo_height()
        round_rect(c, 0, 0, w, h, t.radius, fill=t.color('card'), outline=t.color('border'))
        if t.finish == 'metal':
            paint_metal_edge(c, w, h, t)

    def apply_fonts(self, scale: float, card_width: float) -> None:
        t = self.window.theme
        base = max(8, min(11, int(10 * scale)))
        # zwei Werte wie "↓ 951 Mbit/s" muessen nebeneinander passen (Punktgroesse ~ Breite / 23)
        big = max(10, int(min(26 * scale, card_width / 23) * t.number_scale))
        self.title.configure(font=(t.font, base + 1, 'bold'))
        self.isp.configure(font=(t.font, base - 1))
        self.nat.configure(font=(t.font, base - 1, 'bold'))
        self.chip.configure(font=(t.font, base - 1, 'bold'))
        self.down.configure(font=(t.font, big, 'bold'))
        self.up.configure(font=(t.font, big, 'bold'))
        for label in (self.down_util, self.up_util, self.ping, self.peaks, self.extra):
            label.configure(font=(t.font, base - 1))

    def _show_nat(self, kind: str) -> None:
        if kind == self.nat_kind:
            return
        self.nat_kind = kind
        if kind:
            self.nat.configure(text=_('CGNAT') if kind == 'cgnat' else _('Doppel-NAT'))
            self.nat.pack(side='left', padx=(6, 0), after=self.isp)
        else:
            self.nat.pack_forget()

    def _explain_nat(self) -> None:
        from tkinter import messagebox
        if self.nat_kind == 'cgnat':
            text = _('Dein Anbieter gibt dir keine eigene öffentliche IPv4-Adresse, sondern teilt eine mit anderen Kunden '
                     '(Carrier-Grade NAT). Surfen und Streamen gehen normal. Portfreigaben, eigene Server und manche '
                     'VPNs funktionieren über IPv4 aber nicht. Abhilfe: IPv6 nutzen oder beim Anbieter eine öffentliche '
                     'IPv4-Adresse anfragen, oft kostenlos.')
        else:
            text = _('Die UDM bekommt eine private Adresse. Vor ihr hängt also noch ein Router, zum Beispiel das Gerät '
                     'des Anbieters. Portfreigaben müssen dann auf beiden Geräten eingerichtet werden. Besser: das Gerät '
                     'des Anbieters in den Bridge- oder Modem-Modus schalten oder die UDM als Exposed Host eintragen.')
        messagebox.showinfo(self.nat.cget('text'), text, parent=self)

    def update_reading(self, reading: WanReading | None) -> None:
        t = self.window.theme
        units = self.app.config.get('units', 'bits')
        if reading is None or self.app.is_stale(self.wan):
            self.down.configure(text=f'{ARROW_DOWN} --')
            self.up.configure(text=f'{ARROW_UP} --')
            self.chip.configure(text=_('keine Daten'), fg=t.color('muted'), bg=t.color('card'))
            self.ping.configure(text=f"{_('Ping')} --")
            for meter, label in ((self.down_meter, self.down_util), (self.up_meter, self.up_util)):
                meter.set(0, t.color('muted'))
                label.configure(text='')
            return
        self.down.configure(text=f'{ARROW_DOWN} {format_rate(reading.down_or_none, units)}')
        self.up.configure(text=f'{ARROW_UP} {format_rate(reading.up_or_none, units)}')
        self.isp.configure(text=reading.isp)
        self._show_nat(nat_kind(reading.ip))
        if reading.online is False:
            chip, color = _('offline'), t.color('error')
        elif reading.active:
            chip, color = _('aktiv'), t.color('ok')
        elif reading.active is False:
            chip, color = _('Reserve'), t.color('muted')
        else:
            chip, color = _('online'), t.color('ok')
        self.chip.configure(text=chip, fg=t.color('background') if reading.active or reading.online is False else color,
                            bg=color if reading.active or reading.online is False else t.color('card'))
        ping = '--' if reading.latency_ms is None else f'{number(reading.latency_ms, 1 if reading.latency_ms < 10 else 0)} ms'
        self.ping.configure(text=f"{_('Ping')} {ping}")
        for meter, label, value, direction, color in ((self.down_meter, self.down_util, reading.down_bps, 'down', t.color('down')),
                                                      (self.up_meter, self.up_util, reading.up_bps, 'up', t.color('up'))):
            plan = plan_for(self.app.config, self.wan, direction)
            if plan and reading.rates_known:
                ratio = value / plan
                meter.set(ratio, color)
                label.configure(text=_('{p} % von {plan}').format(p=number(ratio * 100, 0), plan=format_rate(plan, units, 0)))

    def set_extra(self, text: str, level: str = 'muted') -> None:
        self.extra.configure(text=text, fg=self.window.theme.color(level))

    def set_series(self, points: list[Point], span: float, now: float) -> None:
        if self.chart is not None:
            self.chart.set_data(points, span, now, plan_for(self.app.config, self.wan, 'down'), plan_for(self.app.config, self.wan, 'up'))
        if self.ping_chart is not None:
            self.ping_chart.set_data(points, span, now)
        if points:
            peak_down = max(p[1] for p in points)
            avg_down = sum(p[1] for p in points) / len(points)
            self.peaks.configure(text=_('Spitze {p}  ·  Ø {a}').format(p=format_rate(peak_down, self.app.config.get('units', 'bits'), 0),
                                                                       a=format_rate(avg_down, self.app.config.get('units', 'bits'), 0)))


class MainWindow:
    def __init__(self, app: App, root: tk.Tk) -> None:
        self.app = app
        self.root = root
        self.theme = app.theme
        self.cards: dict[int, WanCard] = {}
        self.range_buttons: dict[str, FlatButton] = {}
        self.status_text = ''
        self.status_level = 'muted'
        self._resize_job: str | None = None
        self._drag = (0, 0)
        self.root.bind('<Configure>', self._on_configure, add='+')

    # --- Aufbau ------------------------------------------------------------------------------
    def build(self, wans: list[int]) -> None:
        self.theme = t = self.app.theme
        for child in self.root.winfo_children():
            if not isinstance(child, tk.Toplevel):
                child.destroy()
        self.cards.clear()
        self.root.configure(bg=t.color('border'))
        shell = tk.Frame(self.root, bg=t.color('background'))
        shell.pack(fill='both', expand=True, padx=1, pady=1)
        self.shell = shell

        bar = tk.Frame(shell, bg=t.color('title_bar'), height=34)
        bar.pack(fill='x')
        bar.pack_propagate(False)
        self.bar = bar
        if t.finish == 'metal':
            tk.Frame(shell, bg=blend('#ffffff', t.color('border'), 0.3), height=1).pack(fill='x')
        font = (t.font, 10)
        self.menu_button = FlatButton(bar, _('Menü ▾'), self._open_menu, t, role='title', font=font)
        self.menu_button.pack(side='left', padx=(6, 0))
        title = tk.Label(bar, text='UDM WAN Speed Monitor', bg=t.color('title_bar'), fg=t.color('text'), font=(t.font, 10, 'bold'))
        title.pack(side='left', padx=12)
        FlatButton(bar, '✕', self.app.on_close_button, t, role='title', font=font, padx=12).pack(side='right')
        FlatButton(bar, '—', self.app.minimize, t, role='title', font=font, padx=12).pack(side='right')
        self.pin = PinButton(bar, t, bool(self.app.config['always_on_top']), self.app.toggle_topmost,
                             lambda pinned: _('Angeheftet: bleibt vorne. Klick schickt es nach hinten.') if pinned
                             else _('Anheften: immer im Vordergrund'))
        self.pin.pack(side='right', padx=(0, 2))
        ranges = tk.Frame(bar, bg=t.color('title_bar'))
        ranges.pack(side='right', padx=8)
        self.range_buttons.clear()
        for key in RANGES:
            button = FlatButton(ranges, key, lambda k=key: self.app.set_range(k), t, role='title', font=(t.font, 9), padx=7, pady=2)
            button.pack(side='left', padx=1)
            self.range_buttons[key] = button
        self._mark_range()
        for widget in (bar, title):
            widget.bind('<ButtonPress-1>', self._start_drag)
            widget.bind('<B1-Motion>', self._drag_move)
            widget.bind('<ButtonRelease-1>', lambda _e: self.app.remember_geometry())
            widget.bind('<Double-Button-1>', lambda _e: self.app.toggle_mini())

        foot = tk.Frame(shell, bg=t.color('background'))
        foot.pack(side='bottom', fill='x', padx=10, pady=(0, 4))
        self.top = None
        if self.app.config.get('top_clients') and not getattr(self.app, 'integration_only', False):
            self.top = TopPanel(shell, self)
            self.top.pack(side='bottom', fill='x', padx=12, pady=(2, 2))
        self.content = tk.Frame(shell, bg=t.color('background'))
        self.content.pack(fill='both', expand=True, padx=8, pady=(8, 2))
        for wan in wans:
            self.cards[wan] = WanCard(self.content, self, wan)
        if not wans:
            tk.Label(self.content, text=_('Warte auf Daten …'), bg=t.color('background'), fg=t.color('muted'),
                     font=(t.font, 12)).pack(expand=True)

        self.status = tk.Label(foot, text=self.status_text, bg=t.color('background'), fg=t.color(self.status_level),
                               anchor='w', font=(t.font, 9))
        self.status.pack(side='left', fill='x', expand=True)
        self.lock = tk.Canvas(foot, width=20, height=18, highlightthickness=0, bd=0, bg=t.color('background'), cursor='hand2')
        self.lock.bind('<Enter>', self._lock_tip_show)
        self.lock.bind('<Leave>', self._lock_tip_hide)
        self.lock.bind('<Button-1>', self._lock_tip_show)
        self._lock_tip: tk.Toplevel | None = None
        grip = tk.Label(foot, text='◢', bg=t.color('background'), fg=t.color('accent') if self.top is not None else t.color('muted'),
                        cursor='size_nw_se' if IS_WINDOWS else 'bottom_right_corner', font=(t.font, 9))
        grip.pack(side='right')
        grip.bind('<ButtonPress-1>', self._start_resize)
        grip.bind('<B1-Motion>', self._resize_move)
        grip.bind('<ButtonRelease-1>', self._grip_release)
        self.grip = grip
        self.update_plaintext()
        tk.Label(foot, text=f'{LICENSE_LINE}  ·  v{__version__}', bg=t.color('background'), fg=t.color('muted'),
                 font=(t.font, 9)).pack(side='right', padx=8)
        try:
            self.root.attributes('-alpha', t.opacity)
        except tk.TclError:
            pass
        self.layout()

    def _mark_range(self) -> None:
        for key, button in self.range_buttons.items():
            button.set_selected(key == self.app.config.get('chart_range'))

    def layout(self) -> None:
        if not self.cards:
            return
        width = max(200, self.root.winfo_width())
        n = len(self.cards)
        if self.theme.layout == 'row':
            cols = n
        elif width < 640:
            cols = 1
        elif n == 4 or n == 2:
            cols = 2 if width < 1300 or n == 2 else 4
        else:
            cols = min(n, 3 if width >= 980 else 2)
        rows = (n + cols - 1) // cols
        for i in range(max(cols, 4)):
            self.content.grid_columnconfigure(i, weight=1 if i < cols else 0, uniform='c' if i < cols else '')
        for i in range(max(rows, 4)):
            self.content.grid_rowconfigure(i, weight=1 if i < rows else 0)
        card_width = (width - 24) / cols - 8
        scale = max(0.7, min(1.4, card_width / 420))
        for index, card in enumerate(self.cards.values()):
            card.grid(row=index // cols, column=index % cols, sticky='nsew', padx=4, pady=4)
            card.apply_fonts(scale, card_width)

    def _on_configure(self, event) -> None:
        if event.widget is not self.root:
            return
        if self._resize_job:
            self.root.after_cancel(self._resize_job)
        self._resize_job = self.root.after(80, self._after_resize)

    def _after_resize(self) -> None:
        self._resize_job = None
        self.layout()

    # --- Werte -------------------------------------------------------------------------------
    def update_snapshot(self, snapshot: Snapshot) -> None:
        for wan, card in self.cards.items():
            card.update_reading(snapshot.get(wan))

    def update_series(self, series: dict[int, list[Point]], span: float, now: float) -> None:
        for wan, card in self.cards.items():
            card.set_series(series.get(wan, []), span, now)

    def update_plaintext(self) -> None:
        """Offenes Schloss unten rechts, solange ein Geraet viel unverschluesselt uebertraegt."""
        lock = getattr(self, 'lock', None)
        if lock is None:
            return
        try:
            lock.delete('all')
            if self.app.plaintext_lines():
                t = self.theme
                draw_padlock(lock, 9, 9, 14, t.color('warning'), t.color('background'))
                if not lock.winfo_ismapped():
                    lock.pack(side='right', padx=(4, 4), after=self.grip)
            else:
                lock.pack_forget()
                self._lock_tip_hide()
        except tk.TclError:
            pass

    def _lock_tip_show(self, _event=None) -> None:
        lines = self.app.plaintext_lines()
        if not lines or self._lock_tip is not None:
            return
        t = self.theme
        tip = tk.Toplevel(self.root)
        tip.overrideredirect(True)
        try:
            tip.attributes('-topmost', True)
        except tk.TclError:
            pass
        frame = tk.Frame(tip, bg=t.color('card'), highlightthickness=1, highlightbackground=t.color('warning'))
        frame.pack()
        tk.Label(frame, text=_('Großer Verkehr unverschlüsselt'), bg=t.color('card'), fg=t.color('warning'),
                 font=(t.font, 10, 'bold'), anchor='w').pack(fill='x', padx=10, pady=(8, 2))
        for line in lines:
            tk.Label(frame, text=line, bg=t.color('card'), fg=t.color('text'), font=(t.font, 9), anchor='w',
                     justify='left').pack(fill='x', padx=10)
        tk.Label(frame, text=_('Was dabei übertragen wird, kann unterwegs mitgelesen und verändert werden. Passwörter und '
                               'Zahlungsdaten nur auf Seiten mit Schloss (https) eingeben, Downloads lieber aus '
                               'bekannten Quellen holen.'), bg=t.color('card'), fg=t.color('muted'), font=(t.font, 9),
                 wraplength=360, justify='left', anchor='w').pack(fill='x', padx=10, pady=(6, 8))
        tip.update_idletasks()
        x = self.lock.winfo_rootx() + 20 - tip.winfo_width()
        y = self.lock.winfo_rooty() - tip.winfo_height() - 6
        tip.geometry(f'+{max(0, x)}+{max(0, y)}')
        tip.bind('<Button-1>', lambda _e: self._lock_tip_hide())
        self._lock_tip = tip

    def _lock_tip_hide(self, _event=None) -> None:
        if self._lock_tip is not None:
            try:
                self._lock_tip.destroy()
            except tk.TclError:
                pass
            self._lock_tip = None

    def set_status(self, text: str, level: str = 'muted') -> None:
        self.status_text, self.status_level = text, level
        try:
            self.status.configure(text=text, fg=self.theme.color(level))
        except (tk.TclError, AttributeError):
            pass

    # --- Fenster bewegen ---------------------------------------------------------------------
    def _start_drag(self, event) -> None:
        self._drag = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def _drag_move(self, event) -> None:
        self.root.geometry(f'+{event.x_root - self._drag[0]}+{event.y_root - self._drag[1]}')

    def _start_resize(self, event) -> None:
        self._drag = (event.x_root - self.root.winfo_width(), event.y_root - self.root.winfo_height())
        self._press = (event.x_root, event.y_root)
        self._moved = False

    def _grip_release(self, event) -> None:
        """Eckchen unten rechts: ziehen aendert die Groesse, ein Klick klappt die Grossverbraucher auf oder zu."""
        if not getattr(self, '_moved', False) and self.top is not None:
            self.app.toggle_top_expanded()
        else:
            self.app.remember_geometry()

    def _resize_move(self, event) -> None:
        press = getattr(self, '_press', (event.x_root, event.y_root))
        if abs(event.x_root - press[0]) + abs(event.y_root - press[1]) < 4 and not getattr(self, '_moved', False):
            return
        self._moved = True
        w = max(260, event.x_root - self._drag[0])
        h = max(150, event.y_root - self._drag[1])
        self.root.geometry(f'{w}x{h}')

    def _open_menu(self) -> None:
        t = self.theme
        menu = popup_menu(self, self.root, bg=t.color('card'), fg=t.color('text'),
                          activebackground=blend(t.color('accent'), t.color('card'), 0.35), activeforeground=t.color('text'),
                          font=(t.font, 10))

        def flag(value) -> tk.BooleanVar:
            var = tk.BooleanVar(self.root, value=bool(value))
            menu.vars.append(var)
            return var

        app = self.app
        menu.add_command(label=_('Einstellungen …'), command=app.open_settings)
        menu.add_command(label=_('Theme-Editor …'), command=app.open_theme_editor)
        themes = tk.Menu(menu, tearoff=False, bg=t.color('card'), fg=t.color('text'), font=(t.font, 10))
        current = tk.StringVar(self.root, value=app.theme.name)
        menu.vars.append(current)
        for name in app.themes.names():
            themes.add_radiobutton(label=name, command=lambda n=name: app.select_theme(n), variable=current, value=name)
        menu.add_cascade(label=_('Theme'), menu=themes)
        menu.add_separator()
        menu.add_command(label=_('Statistik und Ausfälle …'), command=app.open_stats)
        menu.add_command(label=_('Speedtest mit Bufferbloat-Test'), command=app.start_speedtest)
        menu.add_command(label=_('Bufferbloat-Ratgeber …'), command=app.open_advisor)
        menu.add_command(label=_('Ergebnis als Bild teilen …'), command=app.share_result)
        menu.add_command(label=_('Tarif-Bericht erstellen …'), command=app.save_report)
        menu.add_command(label=_('Wochenbericht öffnen'), command=app.open_weekly)
        menu.add_command(label=_('DNS-Check …'), command=app.dns_check)
        menu.add_separator()
        menu.add_checkbutton(label=_('Großverbraucher anzeigen'), command=app.toggle_top_clients,
                             variable=flag(app.config.get('top_clients')))
        menu.add_command(label=_('Mini-Fenster ein/aus'), command=app.toggle_mini)
        menu.add_command(label=_('Desktop-Widget ein/aus'), command=app.toggle_desktop_widget)
        menu.add_checkbutton(label=_('Hauptfenster am Desktop festpinnen'), command=app.toggle_main_desktop,
                             variable=flag(app.config.get('main_desktop')))
        menu.add_command(label=_('Taskleisten-Anzeige ein/aus'), command=app.toggle_taskbar)
        menu.add_checkbutton(label=_('Immer im Vordergrund'), command=app.toggle_topmost,
                             variable=flag(app.config.get('always_on_top')))
        menu.add_separator()
        if getattr(app, 'pending_release', None) is not None:
            menu.add_command(label=_('Jetzt aktualisieren auf {v}').format(v=app.pending_release.version), command=app.install_update)
        menu.add_command(label=_('Diagnose speichern …'), command=app.save_diagnosis)
        menu.add_command(label=_('Über …'), command=app.show_about)
        menu.add_command(label=_('Beenden'), command=app.quit)
        x = self.menu_button.winfo_rootx()
        y = self.menu_button.winfo_rooty() + self.menu_button.winfo_height()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()


def points_from_live(buffer, since: float) -> list[Point]:
    return [p for p in buffer if p[0] >= since]


def now() -> float:
    return time.time()
