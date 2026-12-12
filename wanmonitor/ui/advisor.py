"""Bufferbloat-Ratgeber: Empfehlung fuer Smart Queues und Vorher-nachher-Vergleich der letzten Speedtests."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import ttk
from typing import TYPE_CHECKING

from ..i18n import _
from ..report import line_value
from ..shaping import advise
from .settings import style_ttk
from .widgets import FlatButton

if TYPE_CHECKING:
    from ..app import App


class AdvisorWindow(tk.Toplevel):
    def __init__(self, app: 'App') -> None:
        super().__init__(app.root)
        self.app = app
        t = app.theme
        self.title(_('Bufferbloat-Ratgeber'))
        self.geometry('640x560')
        self.configure(bg=t.color('card'))
        self.attributes('-topmost', bool(app.config['always_on_top']))
        style_ttk(self, t)
        self.body = ttk.Frame(self)
        self.body.pack(fill='both', expand=True, padx=18, pady=14)
        self.refresh()

    def refresh(self) -> None:
        for child in self.body.winfo_children():
            child.destroy()
        t = self.app.theme
        f = self.body
        tests = self.app.history.speedtests(0) if self.app.history is not None else []
        graded = [x for x in tests if x.get('grade')]
        last = graded[-1] if graded else None
        advice = advise(last.get('grade') if last else None, line_value(last, 'down') if last else 0,
                        line_value(last, 'up') if last else 0, last.get('bloat_ms') if last else None)
        ttk.Label(f, text=_('Bufferbloat-Ratgeber'), style='Head.TLabel').pack(anchor='w')
        color = t.color('warning') if advice.needed else t.color('ok')
        tk.Label(f, text=advice.reason, bg=t.color('card'), fg=color if last else t.color('muted'), font=(t.font, 11, 'bold'),
                 anchor='w', justify='left', wraplength=580).pack(fill='x', pady=(6, 4))
        if last:
            steps = _('So geht es in UniFi Network:\n'
                      '1. Einstellungen › Internet › deine WAN-Leitung öffnen\n'
                      '2. „Smart Queues“ einschalten\n'
                      '3. Download {d} Mbit/s und Upload {u} Mbit/s eintragen (etwa 90 % der gemessenen Leitung)\n'
                      '4. Übernehmen und hier „Vergleichstest starten“ klicken').format(d=f'{advice.down_mbps:g}', u=f'{advice.up_mbps:g}')
            if not advice.needed:
                steps = _('Smart Queues bringen hier kaum etwas. Falls sie schon an sind und der Durchsatz zu niedrig ist, '
                          'kannst du sie probeweise ausschalten und mit dem Vergleichstest prüfen.')
            ttk.Label(f, text=steps, wraplength=580, justify='left').pack(anchor='w', pady=(4, 6))
            ttk.Label(f, text=_('Hinweis: Bei sehr schnellen Leitungen können Smart Queues je nach UniFi-Modell Durchsatz kosten. '
                                'Der Vergleichstest zeigt, was bei dir besser ist.'), style='Hint.TLabel', wraplength=580,
                      justify='left').pack(anchor='w')
        ttk.Label(f, text=_('Vorher und nachher'), style='Head.TLabel').pack(anchor='w', pady=(16, 4))
        table = ttk.Treeview(f, columns=('when', 'grade', 'bloat', 'down', 'line', 'up'), show='headings', height=6)
        for key, label, width in (('when', _('Zeit'), 130), ('grade', _('Note'), 60), ('bloat', _('Ping unter Last'), 110),
                                  ('down', _('Speedtest ↓'), 90), ('line', _('Leitung ↓'), 90), ('up', _('↑'), 70)):
            table.heading(key, text=label)
            table.column(key, width=width, anchor='w')
        for test in reversed(graded[-6:]):
            table.insert('', 'end', values=(datetime.fromtimestamp(test['time']).strftime('%d.%m. %H:%M'), test.get('grade', ''),
                                            f"+{float(test.get('bloat_ms') or 0):.0f} ms", f"{float(test['down']):.0f}",
                                            f"{line_value(test, 'down'):.0f}", f"{float(test.get('up') or 0):.0f}"))
        table.pack(fill='x')
        if len(graded) >= 2:
            before, after = graded[-2], graded[-1]
            delta = float(after.get('bloat_ms') or 0) - float(before.get('bloat_ms') or 0)
            verdict = (_('Besser: Ping unter Last {d} ms niedriger.') if delta < -5 else
                       _('Schlechter: Ping unter Last {d} ms höher.') if delta > 5 else _('Kaum Unterschied ({d} ms).'))
            ttk.Label(f, text=verdict.format(d=f'{abs(delta):.0f}'), style='Hint.TLabel').pack(anchor='w', pady=(6, 0))
        row = ttk.Frame(f)
        row.pack(anchor='w', pady=(14, 0))
        FlatButton(row, _('Vergleichstest starten'), self._test, t, role='accent', padx=14, pady=6).pack(side='left')
        FlatButton(row, _('Schließen'), self.destroy, t, padx=12, pady=6).pack(side='left', padx=8)

    def _test(self) -> None:
        self.app.start_speedtest()
