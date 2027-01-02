"""Statistik-Fenster: Verfuegbarkeit, Ausfall-Protokoll, Datenmenge je Tag, Speedtests."""
from __future__ import annotations

import json
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk
from typing import TYPE_CHECKING

from .. import config as cfg
from ..i18n import _, number
from .settings import style_ttk
from ..extras import weekly_profile, worst_hours
from ..theme import blend
from .widgets import FlatButton, format_bytes, format_duration

if TYPE_CHECKING:
    from ..app import App

KIND_LABELS = {'offline': 'Ausfall', 'unreachable': 'UDM nicht erreichbar', 'failover': 'Umschaltung',
               'alert': 'Alarm', 'speedtest': 'Speedtest', 'ipchange': 'Neue IP-Adresse', 'newdevice': 'Neues Gerät'}


class StatsWindow(tk.Toplevel):
    def __init__(self, app: App) -> None:
        super().__init__(app.root)
        self.app = app
        self.days = 7
        t = app.theme
        self.title(_('Statistik und Ausfälle'))
        self.geometry('860x560')
        self.minsize(640, 440)
        self.transient(app.root)
        self.attributes('-topmost', bool(app.config['always_on_top']))
        self.bind('<Escape>', lambda _e: self.destroy())
        style_ttk(self, t)
        self.configure(bg=t.color('card'))
        app.history.flush()

        top = tk.Frame(self, bg=t.color('card'))
        top.pack(fill='x', padx=16, pady=(14, 6))
        self.summary = tk.Frame(top, bg=t.color('card'))
        self.summary.pack(fill='x')
        notebook = ttk.Notebook(self)
        notebook.pack(fill='both', expand=True, padx=16, pady=(4, 0))
        self.usage_tab = ttk.Frame(notebook, padding=10)
        self.events_tab = ttk.Frame(notebook, padding=10)
        notebook.add(self.usage_tab, text=_('Datenmenge'))
        self.heat_tab = ttk.Frame(notebook, padding=10)
        notebook.add(self.events_tab, text=_('Ereignisse'))
        notebook.add(self.heat_tab, text=_('Tageszeit'))
        self.heat_canvas = tk.Canvas(self.heat_tab, bg=t.color('card'), highlightthickness=0)
        self.heat_canvas.pack(fill='both', expand=True)
        self.heat_canvas.bind('<Configure>', lambda _e: self.draw_heat())
        self.heat_hint = ttk.Label(self.heat_tab, text='', style='Hint.TLabel')
        self.heat_hint.pack(anchor='w', pady=(4, 0))

        bar = ttk.Frame(self.usage_tab)
        bar.pack(fill='x')
        self.day_buttons = {}
        for days in (7, 30):
            button = FlatButton(bar, _('{n} Tage').format(n=days), lambda d=days: self.set_days(d), t, padx=10, pady=3)
            button.pack(side='left', padx=(0, 4))
            self.day_buttons[days] = button
        self.usage_canvas = tk.Canvas(self.usage_tab, bg=t.color('card'), highlightthickness=0)
        self.usage_canvas.pack(fill='both', expand=True, pady=(8, 0))
        self.usage_canvas.bind('<Configure>', lambda _e: self.draw_usage())
        hint = (_('Geschätzt aus den gespeicherten Mittelwerten. Zeiten ohne laufende App ergänzt der Verlauf des Routers, soweit er reicht.')
                if app.config.get('router_backfill') else
                _('Geschätzt aus den gespeicherten 10-Sekunden-Mittelwerten. Gezählt wird nur, solange die App läuft.'))
        ttk.Label(self.usage_tab, text=hint, style='Hint.TLabel', wraplength=780, justify='left').pack(anchor='w', pady=(4, 0))

        columns = ('start', 'wan', 'kind', 'duration', 'detail')
        self.tree = ttk.Treeview(self.events_tab, columns=columns, show='headings', height=12)
        for column, label, width in (('start', _('Beginn'), 150), ('wan', _('Leitung'), 110), ('kind', _('Art'), 150),
                                     ('duration', _('Dauer'), 110), ('detail', _('Details'), 260)):
            self.tree.heading(column, text=label)
            self.tree.column(column, width=width, anchor='w')
        scroll = ttk.Scrollbar(self.events_tab, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side='left', fill='both', expand=True)
        scroll.pack(side='left', fill='y')

        bottom = tk.Frame(self, bg=t.color('card'))
        bottom.pack(fill='x', padx=16, pady=10)
        FlatButton(bottom, _('Ereignisse als CSV …'), self.export_events, t, padx=12, pady=5).pack(side='left')
        FlatButton(bottom, _('Messwerte als CSV …'), self.export_samples, t, padx=12, pady=5).pack(side='left', padx=8)
        FlatButton(bottom, _('Schließen'), self.destroy, t, padx=12, pady=5).pack(side='right')
        self.refresh()

    def wans(self) -> list[int]:
        return self.app.report_wans()

    def refresh(self) -> None:
        t = self.app.theme
        history = self.app.history
        for child in self.summary.winfo_children():
            child.destroy()
        now = datetime.now()
        month_start = datetime(now.year, now.month, 1).timestamp()
        events = history.events(month_start)
        for wan in self.wans():
            box = tk.Frame(self.summary, bg=t.color('card'))
            box.pack(side='left', padx=(0, 18), anchor='n')
            availability = history.availability(wan, month_start)
            outages = [e for e in events if e.wan == wan and e.kind == 'offline']
            longest = max((e.duration or 0 for e in outages), default=0)
            tk.Label(box, text=self.app.wan_label(wan), bg=t.color('card'), fg=t.color('muted'), font=(t.font, 10)).pack(anchor='w')
            value = '--' if availability is None else f'{number(availability, 2)} %'
            tk.Label(box, text=value, bg=t.color('card'), fg=t.color('ok') if (availability or 0) >= 99.5 else t.color('warning'),
                     font=(t.font, 22, 'bold')).pack(anchor='w')
            tk.Label(box, text=_('verfügbar diesen Monat\n{n} Ausfälle, längster {d}').format(n=len(outages), d=format_duration(longest)),
                     bg=t.color('card'), fg=t.color('muted'), font=(t.font, 9), justify='left').pack(anchor='w')
        self.tree.delete(*self.tree.get_children())
        for event in history.events(time.time() - 400 * 86400)[:2000]:
            detail = event.detail
            if event.kind == 'speedtest':
                try:
                    data = json.loads(detail)
                    detail = f"↓ {float(data['down']):.0f}  ↑ {float(data['up']):.0f} Mbit/s"
                except (ValueError, KeyError, TypeError):
                    pass
            elif event.kind == 'failover' and '>' in detail:
                old, new = detail.split('>', 1)
                detail = f'{self.app.wan_label(int(old))} → {self.app.wan_label(int(new))}' if old.isdigit() and new.isdigit() else detail
            duration = '' if event.kind in ('failover', 'speedtest', 'alert') else (
                _('läuft') if event.end is None else format_duration(event.duration))
            self.tree.insert('', 'end', values=(datetime.fromtimestamp(event.start).strftime('%d.%m.%Y %H:%M:%S'),
                                                self._who(event.wan), _(KIND_LABELS.get(event.kind, event.kind)),
                                                duration, detail))
        self.set_days(self.days)

    def _who(self, wan: int) -> str:
        """Leitung oder, bei Ereignissen des ganzen Routers (0, 100, 200, ...), der Router."""
        if wan % cfg.ROUTER_OFFSET:
            return self.app.wan_label(wan)
        return self.app._router_label(wan // cfg.ROUTER_OFFSET) if wan else 'UDM'

    def set_days(self, days: int) -> None:
        self.days = days
        for value, button in self.day_buttons.items():
            button.set_selected(value == days)
        self.draw_usage()

    def draw_usage(self) -> None:
        canvas = self.usage_canvas
        canvas.delete('all')
        t = self.app.theme
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if w < 50 or h < 50:
            return
        wans = self.wans()
        data = {wan: self.app.history.daily_volume(wan, self.days) for wan in wans}
        days = [d for d, _down, _up in data[wans[0]]]
        totals = [sum(data[wan][i][1] + data[wan][i][2] for wan in wans) for i in range(len(days))]
        top = max([*totals, 1.0])
        left, bottom = 8, h - 22
        weekdays = _('Mo Di Mi Do Fr Sa So').split()
        slot = (w - left * 2) / max(1, len(days))
        colors = [t.color('down'), t.color('up'), t.color('ping'), t.color('plan')]
        for i, day in enumerate(days):
            x = left + i * slot
            y = bottom
            for n, wan in enumerate(wans):
                _d, down, up = data[wan][i]
                height = (down + up) / top * (bottom - 44)
                if height < 0.5:
                    continue
                canvas.create_rectangle(x + slot * 0.15, y - height, x + slot * 0.85, y, fill=colors[n % 4], outline='')
                y -= height
            if totals[i] and (self.days <= 7 or totals[i] == top):
                canvas.create_text(x + slot / 2, y - 8, text=format_bytes(totals[i]), fill=t.color('muted'), font=(t.font, 8))
            if self.days <= 7 or i % 5 == 0:
                parsed = datetime.fromisoformat(day)
                label = f'{weekdays[parsed.weekday()]} {parsed.day}.' if self.days <= 7 else parsed.strftime('%d.%m.')
                canvas.create_text(x + slot / 2, bottom + 11, text=label, fill=t.color('muted'), font=(t.font, 8))
        x = left
        for n, wan in enumerate(wans):
            canvas.create_rectangle(x, 4, x + 10, 14, fill=colors[n % 4], outline='')
            item = canvas.create_text(x + 15, 9, text=self.app.wan_label(wan), anchor='w', fill=t.color('text'), font=(t.font, 9))
            x = canvas.bbox(item)[2] + 16

    def draw_heat(self) -> None:
        """Ping nach Wochentag und Stunde (letzte 30 Tage): je roter, desto langsamer reagiert die Leitung."""
        canvas = self.heat_canvas
        canvas.delete('all')
        t = self.app.theme
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if w < 100 or h < 80:
            return
        rows = [(r[0], r[1]) for r in self.app.history.quality_series(time.time() - 30 * 86400)]
        profile = weekly_profile(rows)
        values = [v for row in profile for v in row if v is not None]
        if not values:
            canvas.create_text(w / 2, h / 2, text=_('Noch zu wenig Messwerte. Die Heatmap füllt sich mit der Zeit.'),
                               fill=t.color('muted'), font=(t.font, 10))
            self.heat_hint.configure(text='')
            return
        low, high = min(values), max(values)
        left, top = 34, 8
        cell_w = (w - left - 8) / 24
        cell_h = (h - top - 22) / 7
        days = _('Mo Di Mi Do Fr Sa So').split()
        for d, row in enumerate(profile):
            y = top + d * cell_h
            canvas.create_text(left - 6, y + cell_h / 2, text=days[d], anchor='e', fill=t.color('muted'), font=(t.font, 9))
            for hour, value in enumerate(row):
                x = left + hour * cell_w
                if value is None:
                    color = blend(t.color('border'), t.color('card'), 0.35)
                else:
                    share = 0.0 if high <= low else (value - low) / (high - low)
                    color = (blend(t.color('error'), t.color('warning'), (share - 0.5) * 2) if share > 0.5
                             else blend(t.color('warning'), t.color('ok'), share * 2))
                canvas.create_rectangle(x + 1, y + 1, x + cell_w - 1, y + cell_h - 1, fill=color, outline='')
        for hour in range(0, 24, 3):
            canvas.create_text(left + hour * cell_w + cell_w / 2, h - 10, text=f'{hour:02d}', fill=t.color('muted'), font=(t.font, 8))
        worst = worst_hours(profile, 2)
        text = _('Grün = schnell, Rot = langsam (Ping {a}–{b} ms).').format(a=f'{low:.0f}', b=f'{high:.0f}')
        if worst:
            text += ' ' + _('Am langsamsten: {w}.').format(w=', '.join(f'{days[d]} {hh:02d} Uhr' for d, hh, _v in worst))
        self.heat_hint.configure(text=text)

    def export_events(self) -> None:
        target = filedialog.asksaveasfilename(parent=self, defaultextension='.csv', initialfile='udm-ereignisse.csv',
                                              filetypes=[('CSV', '*.csv')])
        if target:
            self.app.history.export_events_csv(Path(target))

    def export_samples(self) -> None:
        target = filedialog.asksaveasfilename(parent=self, defaultextension='.csv', initialfile='udm-messwerte.csv',
                                              filetypes=[('CSV', '*.csv')])
        if target:
            self.app.history.flush()
            self.app.history.export_samples_csv(Path(target))
