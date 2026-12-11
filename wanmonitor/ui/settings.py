"""Einstellungsfenster mit Seitennavigation links."""
from __future__ import annotations

import threading
import tkinter as tk
from copy import deepcopy
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING, Any

from unifi_core import UdmClient
from unifi_core.client import short_fp

from .. import APP_NAME, AUTHOR, __version__, config as cfg, paths
from ..alerts import Notification, send_webhook
from ..i18n import _
from ..theme import blend
from .widgets import UNIT_LABELS, FlatButton, format_rate

if TYPE_CHECKING:
    from ..app import App

PAGES = [('connection', 'Verbindung'), ('display', 'Anzeige'), ('plans', 'Tarif'), ('alerts', 'Benachrichtigungen'),
         ('history', 'Verlauf'), ('system', 'System')]
MAX_WANS = 4


def style_ttk(root: tk.Misc, theme) -> ttk.Style:
    style = ttk.Style(root)
    try:
        style.theme_use('clam')
    except tk.TclError:
        pass
    bg, card, text, muted = theme.color('background'), theme.color('card'), theme.color('text'), theme.color('muted')
    field = blend(theme.color('text'), card, 0.06)
    style.configure('.', background=card, foreground=text, fieldbackground=field, bordercolor=theme.color('border'),
                    lightcolor=card, darkcolor=card, troughcolor=bg, font=(theme.font, 10), focuscolor=theme.color('accent'))
    style.configure('TEntry', insertcolor=text, padding=5)
    style.configure('TSpinbox', insertcolor=text, padding=4, arrowcolor=text)
    style.configure('TCombobox', padding=4, arrowcolor=text)
    style.map('TCombobox', fieldbackground=[('readonly', field)], foreground=[('readonly', text)])
    style.configure('TCheckbutton', background=card, foreground=text, indicatorbackground=field, indicatorforeground=theme.color('accent'))
    style.map('TCheckbutton', background=[('active', card)], indicatorbackground=[('selected', theme.color('accent'))])
    style.configure('TRadiobutton', background=card, foreground=text, indicatorbackground=field)
    style.map('TRadiobutton', background=[('active', card)], indicatorbackground=[('selected', theme.color('accent'))])
    style.configure('Hint.TLabel', foreground=muted, font=(theme.font, 9))
    style.configure('Head.TLabel', font=(theme.font, 13, 'bold'))
    style.configure('Treeview', background=card, fieldbackground=card, foreground=text, rowheight=24)
    style.configure('Treeview.Heading', background=bg, foreground=text, relief='flat')
    style.configure('TNotebook', background=card, borderwidth=0)
    style.configure('TNotebook.Tab', background=bg, foreground=muted, padding=(12, 5))
    style.map('TNotebook.Tab', background=[('selected', card)], foreground=[('selected', text)])
    style.configure('TScale', background=card, troughcolor=field)
    return style


class SettingsWindow(tk.Toplevel):
    def __init__(self, app: 'App', page: str = 'connection') -> None:
        super().__init__(app.root)
        self.app = app
        self.title(_('Einstellungen'))
        self.geometry('760x560')
        self.minsize(640, 460)
        self.attributes('-topmost', bool(app.config['always_on_top']))
        self.transient(app.root)
        self.working = deepcopy(app.config)
        self.vars: dict[str, tk.Variable] = {}
        t = app.theme
        style_ttk(self, t)
        self.configure(bg=t.color('background'))
        nav = tk.Frame(self, bg=t.color('background'), width=180)
        nav.pack(side='left', fill='y')
        nav.pack_propagate(False)
        tk.Label(nav, text=_('Einstellungen'), bg=t.color('background'), fg=t.color('text'),
                 font=(t.font, 14, 'bold'), anchor='w').pack(fill='x', padx=14, pady=(14, 10))
        self.nav_buttons: dict[str, FlatButton] = {}
        for key, label in PAGES:
            button = FlatButton(nav, _(label), lambda k=key: self.show_page(k), t, padx=14, pady=7, font=(t.font, 10))
            button.configure(anchor='w', bg=t.color('background'))
            button.pack(fill='x', padx=6, pady=1)
            self.nav_buttons[key] = button
        right = tk.Frame(self, bg=t.color('card'))
        right.pack(side='left', fill='both', expand=True)
        self.page_host = tk.Frame(right, bg=t.color('card'))
        self.page_host.pack(fill='both', expand=True, padx=18, pady=14)
        buttons = tk.Frame(right, bg=t.color('card'))
        buttons.pack(fill='x', padx=18, pady=(0, 14))
        FlatButton(buttons, _('Speichern'), self.save, t, role='accent', padx=16, pady=6).pack(side='right')
        FlatButton(buttons, _('Abbrechen'), self.destroy, t, padx=14, pady=6).pack(side='right', padx=8)
        self.message = ttk.Label(buttons, text='', style='Hint.TLabel')
        self.message.pack(side='left')
        self.pages: dict[str, ttk.Frame] = {}
        for key, _label in PAGES:
            frame = ttk.Frame(self.page_host)
            getattr(self, f'_page_{key}')(frame)
            self.pages[key] = frame
        self.show_page(page)
        self.bind('<Escape>', lambda _e: self.destroy())

    # --- Bausteine -----------------------------------------------------------------------------
    def _var(self, key: str, kind=tk.StringVar, value: Any = None) -> tk.Variable:
        var = kind(value=self.working.get(key) if value is None else value)
        self.vars[key] = var
        return var

    def _head(self, frame, text: str, hint: str = '') -> None:
        ttk.Label(frame, text=text, style='Head.TLabel').pack(anchor='w', pady=(0, 2))
        if hint:
            ttk.Label(frame, text=hint, style='Hint.TLabel', wraplength=520, justify='left').pack(anchor='w', pady=(0, 10))

    def _row(self, frame, label: str, widget_factory, hint: str = ''):
        row = ttk.Frame(frame)
        row.pack(fill='x', pady=3)
        ttk.Label(row, text=label, width=24).pack(side='left', anchor='n', pady=4)
        holder = ttk.Frame(row)
        holder.pack(side='left', fill='x', expand=True)
        widget = widget_factory(holder)
        widget.pack(anchor='w', fill='x' if isinstance(widget, ttk.Entry) else None)
        if hint:
            ttk.Label(holder, text=hint, style='Hint.TLabel', wraplength=380, justify='left').pack(anchor='w')
        return widget

    def _check(self, frame, key: str, label: str, hint: str = '') -> None:
        var = self._var(key, tk.BooleanVar, bool(self.working.get(key)))
        ttk.Checkbutton(frame, text=label, variable=var).pack(anchor='w', pady=(4, 0))
        if hint:
            ttk.Label(frame, text=hint, style='Hint.TLabel', wraplength=520).pack(anchor='w', padx=(24, 0))

    def _spin(self, key: str, low: float, high: float, step: float = 1, width: int = 8):
        var = self._var(key, tk.StringVar, f'{self.working.get(key):g}')
        return lambda parent: ttk.Spinbox(parent, from_=low, to=high, increment=step, textvariable=var, width=width)

    def show_page(self, key: str) -> None:
        for name, frame in self.pages.items():
            frame.pack_forget()
            self.nav_buttons[name].set_selected(name == key)
        self.pages.get(key, self.pages['connection']).pack(fill='both', expand=True)

    # --- Seiten --------------------------------------------------------------------------------
    def _page_connection(self, f) -> None:
        if not self.app.has_credentials():
            self._head(f, _('Willkommen!'), _('Trage die Adresse deiner UniFi Dream Machine und ein lokales Konto ein. '
                                             'Die Rolle „Nur Anzeigen“ genügt, 2FA muss für dieses Konto aus sein.'))
        else:
            self._head(f, _('Verbindung'))
        host = self._var('host')
        self._row(f, _('Router-IP oder URL'), lambda p: ttk.Entry(p, textvariable=host), _('z. B. 192.168.1.1'))
        user = self._var('username')
        self._row(f, _('Benutzername'), lambda p: ttk.Entry(p, textvariable=user))
        password = self._var('password')
        self._row(f, _('Passwort'), lambda p: ttk.Entry(p, textvariable=password, show='•'))
        self._check(f, 'remember_password', _('Passwort speichern'), _('Verschlüsselt mit Windows-DPAPI, nur auf diesem PC lesbar.'))
        site = self._var('site')
        self._row(f, _('Site'), lambda p: ttk.Entry(p, textvariable=site, width=16), _('Fast immer „default“.'))
        self._row(f, _('Abfrageintervall (s)'), self._spin('poll_seconds', 1, 60, 1))
        tls = self._var('tls_mode')
        labels = {'pin': _('Zertifikat merken und prüfen (empfohlen)'), 'ca': _('Normale Prüfung (gültiges Zertifikat nötig)'),
                  'off': _('Nicht prüfen (unsicher, wie Version 1.x)')}

        def tls_widget(parent):
            box = ttk.Frame(parent)
            for value, text in labels.items():
                ttk.Radiobutton(box, text=text, value=value, variable=tls).pack(anchor='w')
            fp = self.working.get('tls_fingerprint')
            row = ttk.Frame(box)
            row.pack(anchor='w', pady=(2, 0))
            self.fp_label = ttk.Label(row, text=_('Gemerkt: {f}').format(f=short_fp(fp)) if fp else _('Noch kein Zertifikat gemerkt.'),
                                      style='Hint.TLabel')
            self.fp_label.pack(side='left')
            if fp:
                ttk.Button(row, text=_('Vergessen'), command=self._forget_fp).pack(side='left', padx=8)
            return box

        self._row(f, _('Zertifikat'), tls_widget)
        test_row = ttk.Frame(f)
        test_row.pack(fill='x', pady=(10, 0))
        FlatButton(test_row, _('Verbindung testen'), self._test, self.app.theme, padx=12, pady=5).pack(side='left')
        self.test_result = ttk.Label(test_row, text='', style='Hint.TLabel', wraplength=380)
        self.test_result.pack(side='left', padx=10)

    def _forget_fp(self) -> None:
        self.working['tls_fingerprint'] = ''
        self.fp_label.configure(text=_('Wird beim nächsten Verbinden neu gemerkt.'))

    def _test(self) -> None:
        values = self._collect()
        self.test_result.configure(text=_('Teste …'))

        def run() -> None:
            try:
                client = UdmClient(values['host'], values['username'], values['password'], values['site'], values['tls_mode'],
                                   values.get('tls_fingerprint', ''))
                snapshot = client.snapshot()
                client.logout()
                parts = [f'{r.name}: ↓ {format_rate(r.down_bps)}' for r in snapshot.readings]
                text = _('Verbunden mit {g}. Gefunden: {w}').format(g=snapshot.gateway or 'UDM', w=', '.join(parts))
            except Exception as exc:
                text = _('Fehler: {e}').format(e=exc)
            self.after(0, lambda: self.test_result.winfo_exists() and self.test_result.configure(text=text))

        threading.Thread(target=run, daemon=True).start()

    def _page_display(self, f) -> None:
        self._head(f, _('Anzeige'))
        lang = self._var('language')
        self._row(f, _('Sprache'), lambda p: ttk.Combobox(p, textvariable=lang, values=['de', 'en'], state='readonly', width=8))
        units = self._var('units')
        unit_names = {code: _(label) for code, label in UNIT_LABELS.items()}
        shown = tk.StringVar(value=unit_names.get(units.get(), unit_names['bits']))
        shown.trace_add('write', lambda *_a: units.set(next((c for c, n in unit_names.items() if n == shown.get()), 'bits')))
        self.unit_display = shown
        self._row(f, _('Einheiten'), lambda p: ttk.Combobox(p, textvariable=shown, values=list(unit_names.values()), state='readonly', width=34),
                  _('Bit wie beim Tarif und bei Speedtests, Byte wie bei Downloads im Browser oder in Steam. Binär zählt wie Windows-Explorer mit 1024.'))
        names = self.app.themes.names()
        theme = self._var('theme')
        self._row(f, _('Theme'), lambda p: ttk.Combobox(p, textvariable=theme, values=names, state='readonly', width=24))
        self._check(f, 'follow_windows_theme', _('Hell/Dunkel von Windows übernehmen'))
        light = self._var('theme_light')
        self._row(f, _('Theme im hellen Modus'), lambda p: ttk.Combobox(p, textvariable=light, values=names, state='readonly', width=24))
        ttk.Label(f, text=_('Leitungen'), style='Head.TLabel').pack(anchor='w', pady=(12, 2))
        grid = ttk.Frame(f)
        grid.pack(anchor='w')
        visible = self.working.get('visible_wans') or []
        self.wan_vars: dict[int, tuple[tk.BooleanVar, tk.StringVar]] = {}
        known = sorted(set(self.app.known_wans) | {1, 2})
        for row, wan in enumerate(known[:MAX_WANS + 2]):
            show = tk.BooleanVar(value=not visible or wan in visible)
            name = tk.StringVar(value=self.working.get('wan_names', {}).get(str(wan), ''))
            self.wan_vars[wan] = (show, name)
            ttk.Checkbutton(grid, text=f'WAN {wan}', variable=show).grid(row=row, column=0, sticky='w', pady=2)
            ttk.Entry(grid, textvariable=name, width=22).grid(row=row, column=1, padx=8)
            ttk.Label(grid, text=_('eigener Name, z. B. Glasfaser'), style='Hint.TLabel').grid(row=row, column=2, sticky='w')
        ttk.Label(f, text=_('Fenster'), style='Head.TLabel').pack(anchor='w', pady=(12, 2))
        self._check(f, 'always_on_top', _('Immer im Vordergrund'))
        self._check(f, 'minimize_to_tray', _('Minimieren in den Infobereich'))
        self._check(f, 'close_to_tray', _('Schließen in den Infobereich'), _('Die App misst im Hintergrund weiter.'))
        self._check(f, 'tray_values', _('Live-Werte im Infobereich-Symbol'))
        self._check(f, 'start_minimized', _('Minimiert starten'))

    def _page_plans(self, f) -> None:
        self._head(f, _('Gebuchter Tarif'), _('Trage ein, was dein Anbieter verspricht. Dann zeigt jede Leitung die Auslastung in Prozent '
                                            'und der Graph eine Tarif-Linie. Leer oder 0 bedeutet keine Anzeige.'))
        grid = ttk.Frame(f)
        grid.pack(anchor='w')
        ttk.Label(grid, text=_('Download Mbit/s')).grid(row=0, column=1, padx=6)
        ttk.Label(grid, text=_('Upload Mbit/s')).grid(row=0, column=2, padx=6)
        self.plan_vars: dict[int, tuple[tk.StringVar, tk.StringVar]] = {}
        plans = self.working.get('plans', {})
        for row, wan in enumerate(sorted(set(self.app.known_wans) | {1, 2})[:MAX_WANS + 2], start=1):
            plan = plans.get(str(wan), {})
            down = tk.StringVar(value=f"{plan.get('down', 0):g}" if plan.get('down') else '')
            up = tk.StringVar(value=f"{plan.get('up', 0):g}" if plan.get('up') else '')
            self.plan_vars[wan] = (down, up)
            ttk.Label(grid, text=cfg.wan_name(self.working, wan)).grid(row=row, column=0, sticky='w', pady=3)
            ttk.Entry(grid, textvariable=down, width=10).grid(row=row, column=1, padx=6)
            ttk.Entry(grid, textvariable=up, width=10).grid(row=row, column=2, padx=6)
        ttk.Label(f, text=_('Ab 70 % wird der Balken gelb, ab 90 % rot.'), style='Hint.TLabel').pack(anchor='w', pady=(10, 0))

    def _page_alerts(self, f) -> None:
        self._head(f, _('Benachrichtigungen'), _('Erscheinen als Windows-Benachrichtigung und werden im Ausfall-Protokoll gespeichert.'))
        self._check(f, 'notify_offline', _('Leitung offline oder UDM nicht erreichbar'))
        self._check(f, 'notify_failover', _('Umschaltung auf eine andere Leitung'))
        self._check(f, 'notify_recovered', _('Leitung wieder online'))
        ttk.Label(f, text=_('Alarme'), style='Head.TLabel').pack(anchor='w', pady=(12, 2))
        self._check(f, 'alert_low_enabled', _('Download der aktiven Leitung zu niedrig'))
        row = ttk.Frame(f)
        row.pack(anchor='w', padx=(24, 0))
        ttk.Label(row, text=_('unter')).pack(side='left')
        self._spin('alert_low_mbps', 0.1, 100000, 10)(row).pack(side='left', padx=4)
        ttk.Label(row, text=_('Mbit/s für')).pack(side='left')
        self._spin('alert_low_minutes', 1, 240, 1, 5)(row).pack(side='left', padx=4)
        ttk.Label(row, text=_('Minuten')).pack(side='left')
        self._check(f, 'alert_latency_enabled', _('Ping zu hoch'))
        row = ttk.Frame(f)
        row.pack(anchor='w', padx=(24, 0))
        ttk.Label(row, text=_('über')).pack(side='left')
        self._spin('alert_latency_ms', 1, 10000, 5)(row).pack(side='left', padx=4)
        ttk.Label(row, text=_('ms für')).pack(side='left')
        self._spin('alert_latency_minutes', 1, 240, 1, 5)(row).pack(side='left', padx=4)
        ttk.Label(row, text=_('Minuten')).pack(side='left')
        self._row(f, _('Pause zwischen Alarmen (min)'), self._spin('alert_cooldown_minutes', 1, 1440, 5))
        hook = self._var('webhook_url')
        self._row(f, _('Webhook (optional)'), lambda p: ttk.Entry(p, textvariable=hook),
                  _('Adresse von ntfy, Discord, Home Assistant o. ä. Bekommt jede Benachrichtigung zusätzlich.'))
        FlatButton(f, _('Test-Benachrichtigung senden'), self._test_notification, self.app.theme, padx=12, pady=5).pack(anchor='w', pady=8)

    def _test_notification(self) -> None:
        note = Notification('test', _('Test von UDM WAN Speed Monitor'), _('Benachrichtigungen funktionieren.'), 0, 'info')
        shown = self.app.tray.notify(note.title, note.message)
        url = self.vars['webhook_url'].get().strip()
        if url:
            send_webhook(url, note)
        self.message.configure(text=_('Gesendet.') if shown or url else _('Kein Infobereich verfügbar.'))

    def _page_history(self, f) -> None:
        self._head(f, _('Verlauf'), _('Speichert 10-Sekunden-Mittelwerte lokal in SQLite. Grundlage für 1 h bis 30 Tage, '
                                     'Statistik, Verfügbarkeit und CSV-Export. 30 Tage brauchen etwa 30 MB.'))
        self._check(f, 'history_enabled', _('Verlauf speichern'))
        self._row(f, _('Aufbewahren (Tage)'), self._spin('history_days', 1, 365, 1))
        row = ttk.Frame(f)
        row.pack(anchor='w', pady=10)
        FlatButton(row, _('Statistik öffnen'), self.app.open_stats, self.app.theme, padx=12, pady=5).pack(side='left')
        FlatButton(row, _('Messwerte als CSV …'), lambda: self._export_csv('samples'), self.app.theme, padx=12, pady=5).pack(side='left', padx=8)
        FlatButton(row, _('Ereignisse als CSV …'), lambda: self._export_csv('events'), self.app.theme, padx=12, pady=5).pack(side='left')

    def _export_csv(self, what: str) -> None:
        if self.app.history is None:
            return
        target = filedialog.asksaveasfilename(parent=self, defaultextension='.csv', initialfile=f'udm-{what}.csv',
                                              filetypes=[('CSV', '*.csv')])
        if target:
            self.app.history.flush()
            count = (self.app.history.export_samples_csv if what == 'samples' else self.app.history.export_events_csv)(Path(target))
            self.message.configure(text=_('{n} Zeilen exportiert.').format(n=count))

    def _page_system(self, f) -> None:
        self._head(f, _('System'))
        self._check(f, 'autostart', _('Mit Windows starten'), _('Eintrag unter HKCU\\…\\Run, ohne Konsolenfenster.'))
        self._check(f, 'check_updates', _('Beim Start nach neuen Versionen suchen'), _('Fragt nur die öffentliche GitHub-Seite ab.'))
        ttk.Label(f, text=_('Sichern und übertragen'), style='Head.TLabel').pack(anchor='w', pady=(12, 2))
        row = ttk.Frame(f)
        row.pack(anchor='w')
        FlatButton(row, _('Einstellungen exportieren …'), self._export_settings, self.app.theme, padx=12, pady=5).pack(side='left')
        FlatButton(row, _('Einstellungen importieren …'), self._import_settings, self.app.theme, padx=12, pady=5).pack(side='left', padx=8)
        ttk.Label(f, text=_('Das Passwort wird nicht exportiert, es ist an diesen PC gebunden.'), style='Hint.TLabel').pack(anchor='w')
        row = ttk.Frame(f)
        row.pack(anchor='w', pady=(10, 0))
        FlatButton(row, _('Diagnose speichern …'), self.app.save_diagnosis, self.app.theme, padx=12, pady=5).pack(side='left')
        FlatButton(row, _('Datenordner öffnen'), self._open_folder, self.app.theme, padx=12, pady=5).pack(side='left', padx=8)
        portable = (paths.RUNTIME_DIR / 'portable.flag').exists()
        ttk.Label(f, text=_('Datenordner: {p}').format(p=paths.data_dir()) + ('  ' + _('(portabel)') if portable else ''),
                  style='Hint.TLabel', wraplength=520).pack(anchor='w', pady=(6, 0))
        ttk.Label(f, text=_('Portabel: lege eine leere Datei „portable.flag“ neben die EXE, dann landen alle Daten im Ordner „Daten“.'),
                  style='Hint.TLabel', wraplength=520).pack(anchor='w')
        ttk.Label(f, text=f'{APP_NAME} {__version__}  ·  {_("Autor")}: {AUTHOR}', style='Hint.TLabel').pack(anchor='w', pady=(14, 0))
        logout = ttk.Frame(f)
        logout.pack(anchor='w', pady=(10, 0))
        FlatButton(logout, _('Abmelden und Passwort löschen'), self._logout, self.app.theme, padx=12, pady=5).pack(side='left')

    def _open_folder(self) -> None:
        import os
        import subprocess
        folder = str(paths.data_dir())
        try:
            if hasattr(os, 'startfile'):
                os.startfile(folder)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(['xdg-open', folder])
        except OSError:
            pass

    def _export_settings(self) -> None:
        target = filedialog.asksaveasfilename(parent=self, defaultextension='.json', initialfile='udm-einstellungen.json',
                                              filetypes=[('JSON', '*.json')])
        if target:
            cfg.export_settings(self._collect(), Path(target))
            self.message.configure(text=_('Exportiert.'))

    def _import_settings(self) -> None:
        source = filedialog.askopenfilename(parent=self, filetypes=[('JSON', '*.json')])
        if not source:
            return
        try:
            imported = cfg.import_settings(self.app.config, Path(source))
        except (OSError, ValueError) as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)
            return
        self.app.apply_settings(imported, reconnect=True)
        self.destroy()

    def _logout(self) -> None:
        self.app.stop_monitoring()
        self.working.update(password='', password_encrypted='')
        self.app.config.update(password='', password_encrypted='')
        self.app.save_config()
        self.vars['password'].set('')
        self.app.window.set_status(_('Abgemeldet, gespeichertes Passwort entfernt.'), 'warning')

    # --- Speichern -----------------------------------------------------------------------------
    def _collect(self) -> dict[str, Any]:
        values = deepcopy(self.working)
        for key, var in self.vars.items():
            value = var.get()
            default = cfg.DEFAULTS.get(key)
            if isinstance(default, bool):
                values[key] = bool(value)
            elif isinstance(default, (int, float)):
                try:
                    number = float(str(value).replace(',', '.'))
                    values[key] = int(number) if isinstance(default, int) else number
                except ValueError:
                    pass
            else:
                values[key] = str(value).strip() if key != 'password' else str(value)
        if hasattr(self, 'wan_vars'):
            shown = [wan for wan, (show, _n) in self.wan_vars.items() if show.get()]
            values['visible_wans'] = [] if len(shown) == len(self.wan_vars) else shown
            values['wan_names'] = {str(wan): name.get().strip() for wan, (_s, name) in self.wan_vars.items() if name.get().strip()}
        if hasattr(self, 'plan_vars'):
            plans = {}
            for wan, (down, up) in self.plan_vars.items():
                entry = {}
                for direction, var in (('down', down), ('up', up)):
                    try:
                        number = float(var.get().replace(',', '.'))
                        if number > 0:
                            entry[direction] = number
                    except ValueError:
                        pass
                if entry:
                    plans[str(wan)] = entry
            values['plans'] = plans
        return values

    def save(self) -> None:
        values = self._collect()
        if not values['host'] or not values['username'] or not values['password']:
            if not self.app.demo:
                self.show_page('connection')
                self.message.configure(text=_('Router-IP, Benutzername und Passwort sind erforderlich.'))
                return
        old = self.app.config
        reconnect = any(values.get(k) != old.get(k) for k in ('host', 'username', 'password', 'site', 'poll_seconds', 'tls_mode', 'tls_fingerprint'))
        if values['host'] != old.get('host'):
            values['tls_fingerprint'] = ''
        normalized = cfg.normalize(values)
        normalized['password'] = values['password']
        self.app.apply_settings(normalized, reconnect=reconnect or self.app.monitor is None)
        self.destroy()
