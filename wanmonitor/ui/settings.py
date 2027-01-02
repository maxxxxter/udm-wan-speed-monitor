"""Einstellungsfenster mit Seitennavigation links."""
from __future__ import annotations

import threading
import tkinter as tk
from copy import deepcopy
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING, Any

from unifi_core.client import short_fp

from .. import APP_NAME, AUTHOR, PUBLISHER, __version__, config as cfg, paths, winapi
from ..alerts import Notification, send_webhook
from .. import i18n
from ..modules import FEATURES, MODULES, Feature, linked_changes
from ..quality import valid_target
from ..i18n import _, error_text
from ..theme import blend
from .widgets import UNIT_LABELS, FlatButton, format_rate

if TYPE_CHECKING:
    from ..app import App

PAGES = [('connection', 'Verbindung'), ('routers', 'Weitere Router'), ('display', 'Anzeige'), ('plans', 'Tarif und Volumen'),
         ('quality', 'Qualität und Speedtest'), ('alerts', 'Benachrichtigungen'), ('history', 'Verlauf'),
         ('export', 'Weitergabe'), ('modules', 'Module'), ('system', 'System')]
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


WHEEL_EVENTS = ('<MouseWheel>', '<Button-4>', '<Button-5>')


class SettingsWindow(tk.Toplevel):
    def __init__(self, app: App, page: str = 'connection') -> None:
        super().__init__(app.root)
        self.app = app
        self.title(_('Einstellungen'))
        self.geometry('920x640')   # Platz fuer die laengsten Beschriftungen aller Sprachen
        self.minsize(640, 460)
        self.attributes('-topmost', bool(app.config['always_on_top']))
        self.transient(app.root)
        self.working = deepcopy(app.config)
        self.opened = deepcopy(app.config)   # Stand beim Oeffnen, siehe save()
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
        # Lange Namen (z. B. Franzoesisch „Routeurs supplémentaires“) brauchen mehr als die 180 px
        nav.configure(width=max(180, 12 + max(b.winfo_reqwidth() for b in self.nav_buttons.values())))
        right = tk.Frame(self, bg=t.color('card'))
        right.pack(side='left', fill='both', expand=True)
        self.page_host = tk.Frame(right, bg=t.color('card'))
        self.page_host.pack(fill='both', expand=True, padx=18, pady=14)
        buttons = tk.Frame(right, bg=t.color('card'))
        buttons.pack(fill='x', padx=18, pady=(0, 14))
        FlatButton(buttons, _('Speichern'), self.save, t, role='accent', padx=16, pady=6).pack(side='right')
        FlatButton(buttons, _('Abbrechen'), self.destroy, t, padx=14, pady=6).pack(side='right', padx=8)
        self.message = ttk.Label(buttons, text='', style='Hint.TLabel', justify='left')
        self.message.pack(side='left', fill='x', expand=True, padx=(0, 8))
        # Lange Meldungen umbrechen statt neben den Knoepfen abzuschneiden
        self.message.bind('<Configure>', lambda e: self.message.configure(wraplength=max(120, e.width)))
        self.pages: dict[str, tk.Widget] = {}
        self._wheels: dict[tk.Widget, Any] = {}
        for key, _label in PAGES:
            outer, inner = self._scrollable(self.page_host)
            getattr(self, f'_page_{key}')(inner)
            self.pages[key] = outer
        self.show_page(page)
        self.bind('<Escape>', lambda _e: self.destroy())
        # Mausrad am Fenster selbst binden (gilt fuer alle Kinder), nicht global: so verschwinden Bindung und
        # Tcl-Befehle mit dem Fenster, und geschlossene Fenster bleiben nicht referenziert.
        for sequence in WHEEL_EVENTS:
            self.bind(sequence, self._on_wheel, add='+')

    def _on_wheel(self, event) -> None:
        try:
            if event.widget.winfo_toplevel() is not self:
                return
        except (AttributeError, KeyError, tk.TclError):   # Menues liefern teils nur einen Namen
            return
        for outer, wheel in self._wheels.items():
            if outer.winfo_ismapped():
                wheel(event)
                return


    # --- Bausteine -----------------------------------------------------------------------------
    def _scrollable(self, parent) -> tuple[tk.Frame, ttk.Frame]:
        """Seite mit senkrechtem Bildlauf, falls sie hoeher als das Fenster ist."""
        t = self.app.theme
        outer = tk.Frame(parent, bg=t.color('card'))
        canvas = tk.Canvas(outer, bg=t.color('card'), highlightthickness=0, bd=0)
        bar = ttk.Scrollbar(outer, orient='vertical', command=canvas.yview)
        inner = ttk.Frame(canvas)
        window = canvas.create_window(0, 0, window=inner, anchor='nw')
        canvas.configure(yscrollcommand=bar.set)

        def resize(_event=None) -> None:
            canvas.itemconfigure(window, width=canvas.winfo_width())
            canvas.configure(scrollregion=(0, 0, inner.winfo_reqwidth(), inner.winfo_reqheight()))
            if inner.winfo_reqheight() > canvas.winfo_height():
                bar.pack(side='right', fill='y')
            else:
                bar.pack_forget()

        inner.bind('<Configure>', resize)
        canvas.bind('<Configure>', resize)

        def wheel(event) -> None:
            if inner.winfo_reqheight() > canvas.winfo_height():
                canvas.yview_scroll(-1 if (event.delta > 0 or event.num == 4) else 1, 'units')

        self._wheels[outer] = wheel
        canvas.pack(side='left', fill='both', expand=True)
        return outer, inner

    def _var(self, key: str, kind=tk.StringVar, value: Any = None) -> tk.Variable:
        if key in self.vars:   # derselbe Schalter auf zwei Seiten (Module) teilt sich eine Variable
            return self.vars[key]
        var = kind(value=self.working.get(key) if value is None else value)
        self.vars[key] = var
        return var

    def _head(self, frame, text: str, hint: str = '') -> None:
        ttk.Label(frame, text=text, style='Head.TLabel').pack(anchor='w', pady=(0, 2))
        if hint:
            self._wrapped(frame, hint, style='Hint.TLabel').pack(fill='x', pady=(0, 10))

    @staticmethod
    def _wrapped(parent, text: str, **options) -> ttk.Label:
        """Text, der an der tatsaechlichen Breite umbricht (mit fill='x' oder sticky='ew' einsetzen)."""
        label = ttk.Label(parent, text=text, justify='left', wraplength=300, **options)
        label.bind('<Configure>', lambda e: label.configure(wraplength=max(80, e.width - 6)))   # 6: Innenrand des Labels
        return label

    def _buttons(self, frame, items, pady=(10, 0)) -> None:
        """Knoepfe nebeneinander; was nicht mehr in die Breite passt, rutscht in die naechste Zeile."""
        row = ttk.Frame(frame)
        row.pack(fill='x', pady=pady)
        buttons = [FlatButton(row, text, command, self.app.theme, padx=12, pady=5) for text, command in items]

        def arrange(event=None) -> None:
            left, line, column = event.width if event else 10_000, 0, 0
            for button in buttons:
                need = button.winfo_reqwidth() + 8
                if column and need > left:
                    left, line, column = event.width, line + 1, 0
                button.grid(row=line, column=column, sticky='w', padx=(0, 8), pady=(0, 2))
                left, column = left - need, column + 1

        arrange()
        row.bind('<Configure>', arrange)

    def _row(self, frame, label: str, widget_factory, hint: str = ''):
        row = ttk.Frame(frame)
        row.pack(fill='x', pady=3)
        self._wrapped(row, label, width=24).pack(side='left', anchor='n', pady=4)
        holder = ttk.Frame(row)
        holder.pack(side='left', fill='x', expand=True)
        widget = widget_factory(holder)
        widget.pack(anchor='w', fill='x' if isinstance(widget, (ttk.Entry, ttk.Frame)) else None)
        if hint:
            self._wrapped(holder, hint, style='Hint.TLabel').pack(fill='x')
        return widget

    def _check(self, frame, key: str, label: str, hint: str = '') -> None:
        var = self._var(key, tk.BooleanVar, bool(self.working.get(key)))
        box = ttk.Checkbutton(frame, text=label, variable=var)
        if key in FEATURES:   # gleiche Regeln wie auf der Seite „Module“: Voraussetzungen schalten mit
            box.configure(command=lambda: self._feature_toggled(FEATURES[key]))
        box.pack(anchor='w', pady=(4, 0))
        if hint:
            self._wrapped(frame, hint, style='Hint.TLabel').pack(fill='x', padx=(24, 0))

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
            if not self.app.demo:
                demo_row = ttk.Frame(f)
                demo_row.pack(fill='x', pady=(0, 8))
                FlatButton(demo_row, _('Erst mal die Demo ansehen'), self.app.start_demo, self.app.theme,
                           padx=12, pady=5).pack(side='left')
                ttk.Label(demo_row, text=_('Beispieldaten, ohne Router und ohne deine Einstellungen zu ändern.'),
                          style='Hint.TLabel').pack(side='left', padx=10)
        else:
            self._head(f, _('Verbindung'))
        host = self._var('host')
        self._row(f, _('Router-IP oder URL'), lambda p: ttk.Entry(p, textvariable=host), _('z. B. 192.168.1.1'))
        mode = self._var('auth_mode')

        def mode_widget(parent):
            box = ttk.Frame(parent)
            ttk.Radiobutton(box, text=_('Lokales Konto (Benutzer und Passwort)'), value='password', variable=mode,
                            command=self._auth_fields).pack(anchor='w')
            ttk.Radiobutton(box, text=_('API-Schlüssel (geht auch mit 2FA)'), value='api_key', variable=mode,
                            command=self._auth_fields).pack(anchor='w')
            return box

        self._row(f, _('Anmeldung'), mode_widget)
        self.auth_box = ttk.Frame(f)
        self.auth_box.pack(fill='x')
        self.pw_box = ttk.Frame(self.auth_box)
        user = self._var('username')
        self._row(self.pw_box, _('Benutzername'), lambda p: ttk.Entry(p, textvariable=user))
        password = self._var('password')
        self._row(self.pw_box, _('Passwort'), lambda p: ttk.Entry(p, textvariable=password, show='•'))
        self.key_box = ttk.Frame(self.auth_box)
        key = self._var('api_key')
        self._row(self.key_box, _('API-Schlüssel'), lambda p: ttk.Entry(p, textvariable=key, show='•'),
                  _('In UniFi Network unter Einstellungen › Control Plane › Integrationen erzeugen. '
                    'Nimmt die Konsole den Schlüssel nur für die offizielle Schnittstelle an, zeigt die App das aktive WAN ohne Speedtest.'))
        self._auth_fields()
        self._check(f, 'remember_password', _('Zugangsdaten speichern'), _('Verschlüsselt mit Windows-DPAPI, nur auf diesem PC lesbar.'))
        site = self._var('site')
        self._row(f, _('Site'), lambda p: ttk.Entry(p, textvariable=site, width=16), _('Fast immer „default“.'))
        self._row(f, _('Abfrageintervall (s)'), self._spin('poll_seconds', 1, 60, 1))
        self._check(f, 'realtime', _('Echtzeit über den Event-Stream der UDM'),
                    _('Werte kommen sofort statt im Abfragetakt. Fällt der Stream aus, fragt die App wie gewohnt ab.'))
        tls = self._var('tls_mode')
        labels = {'pin': _('Zertifikat merken und prüfen (empfohlen)'), 'ca': _('Normale Prüfung (gültiges Zertifikat nötig)'),
                  'off': _('Nicht prüfen (unsicher, wie Version 1.x)')}
        if winapi.is_packaged():   # Store-Fassung: immer pruefen
            labels.pop('off')
            if tls.get() == 'off':
                tls.set('pin')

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

    def _auth_fields(self) -> None:
        use_key = self.vars['auth_mode'].get() == 'api_key'
        self.pw_box.pack_forget()
        self.key_box.pack_forget()
        (self.key_box if use_key else self.pw_box).pack(fill='x')

    def _forget_fp(self) -> None:
        self.working['tls_fingerprint'] = ''
        self.fp_label.configure(text=_('Wird beim nächsten Verbinden zur Bestätigung angezeigt.'))

    def _test(self) -> None:
        if self.app.demo:
            self.test_result.configure(text=_('Im Demo-Modus wird keine Verbindung aufgebaut.'))
            return
        values = self._collect()
        self.test_result.configure(text=_('Teste …'))

        def run() -> None:
            from unifi_core import CertificateMismatch
            try:
                from ..app_parts.polling import make_client
                client = make_client(values)
                snapshot = client.snapshot()
                client.logout()
                parts = [f'{r.name}: ↓ {format_rate(r.down_bps)}' for r in snapshot.readings]
                text = _('Verbunden mit {g}. Gefunden: {w}').format(g=snapshot.gateway or 'UDM', w=', '.join(parts))
            except CertificateMismatch as exc:
                self.app.ui_call(lambda e=exc: self.winfo_exists() and self._confirm_certificate(e))
                text = _('Bitte das Zertifikat bestätigen.')
            except Exception as exc:
                text = _('Fehler: {e}').format(e=error_text(exc))
            self.app.ui_call(lambda: self.test_result.winfo_exists() and self.test_result.configure(text=text))

        threading.Thread(target=run, daemon=True).start()

    def _confirm_certificate(self, exc) -> None:
        """Fingerabdruck beim Verbindungstest bestaetigen; erst danach werden Zugangsdaten gesendet."""
        from ..app_parts.polling import trust_question
        if not messagebox.askyesno(APP_NAME, trust_question(self.vars['host'].get() or 'UDM', exc), parent=self):
            self.test_result.configure(text=_('Zertifikat nicht bestätigt, keine Zugangsdaten gesendet.'))
            return
        self.working['tls_fingerprint'] = exc.actual
        self.fp_label.configure(text=_('Gemerkt: {f}').format(f=short_fp(exc.actual)))
        self._test()

    def _page_display(self, f) -> None:
        self._head(f, _('Anzeige'))
        lang = self._var('language')
        lang_names = i18n.languages()   # eigener Name: "names" wird weiter unten fuer die Themes neu belegt
        lang_shown = tk.StringVar(value=lang_names.get(lang.get(), 'Deutsch'))
        lang_shown.trace_add('write', lambda *_a: lang.set(next((c for c, n in lang_names.items() if n == lang_shown.get()), 'de')))
        self.language_display = lang_shown
        self._row(f, _('Sprache'), lambda p: ttk.Combobox(p, textvariable=lang_shown, values=list(lang_names.values()), state='readonly', width=16),
                  _('Eigene Übersetzungen: JSON-Datei in den Datenordner unter „locales“ legen. Anleitung auf GitHub.'))
        units = self._var('units')
        unit_names = {code: _(label) for code, label in UNIT_LABELS.items()}
        shown = tk.StringVar(value=unit_names.get(units.get(), unit_names['bits']))
        shown.trace_add('write', lambda *_a: units.set(next((c for c, n in unit_names.items() if n == shown.get()), 'bits')))
        self.unit_display = shown
        self._row(f, _('Einheiten'), lambda p: ttk.Combobox(p, textvariable=shown, values=list(unit_names.values()), state='readonly', width=34),
                  _('Bit wie beim Tarif und bei Speedtests, Byte wie bei Downloads im Browser oder in Steam. '
                    'Binär zählt wie Windows-Explorer mit 1024.'))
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
        self._check(f, 'taskbar_widget', _('Taskleisten-Anzeige neben der Uhr'))
        ttk.Label(f, text=_('Großverbraucher'), style='Head.TLabel').pack(anchor='w', pady=(12, 2))
        self._check(f, 'top_clients', _('Liste der Geräte mit dem meisten Verkehr anzeigen'),
                    _('Ein Klick auf das Eckchen unten rechts zeigt drei weitere Geräte.'))
        row = ttk.Frame(f)
        row.pack(anchor='w', padx=(24, 0), pady=(4, 0))
        ttk.Label(row, text=_('Flamme ab')).pack(side='left')
        self._spin('heavy_share_pct', 5, 100, 5, 5)(row).pack(side='left', padx=4)
        ttk.Label(row, text=_('% der Leitung und mindestens')).pack(side='left')
        self._spin('heavy_min_mbps', 0, 100000, 5, 6)(row).pack(side='left', padx=4)
        ttk.Label(row, text='Mbit/s').pack(side='left')
        ttk.Label(f, text=_('Unverschlüsselter Verkehr'), style='Head.TLabel').pack(anchor='w', pady=(12, 2))
        self._check(f, 'plaintext_warn', _('Offenes Schloss zeigen, wenn ein Gerät viel unverschlüsselt überträgt'),
                    _('Nutzt die Verkehrserkennung deiner UDM (in UniFi einschalten). Die App sieht keine Inhalte, nur '
                      'das Protokoll, etwa HTTP oder FTP. Signierte Updates wie Windows Update oder Steam zählen nicht.'))
        row = ttk.Frame(f)
        row.pack(anchor='w', padx=(24, 0), pady=(4, 0))
        ttk.Label(row, text=_('Ab')).pack(side='left')
        self._spin('plaintext_min_mb', 10, 100000, 10, 6)(row).pack(side='left', padx=4)
        ttk.Label(row, text=_('MB in 10 Minuten')).pack(side='left')

    def _page_plans(self, f) -> None:
        self._head(f, _('Gebuchter Tarif'), _('Trage ein, was dein Anbieter verspricht. Dann zeigt jede Leitung die Auslastung in Prozent '
                                            'und der Graph eine Tarif-Linie. Normal und Minimum stehen im Produktinformationsblatt '
                                            'und werden nur für den Tarif-Bericht gebraucht. Leer bedeutet keine Angabe.'))
        ttk.Label(f, text=_('alle Werte in Mbit/s, Limit in GB pro Monat'), style='Hint.TLabel').pack(anchor='w', pady=(0, 4))
        grid = ttk.Frame(f)
        grid.pack(fill='x')
        columns = [('down', _('↓ Max')), ('down_normal', _('↓ Normal')), ('down_min', _('↓ Min')),
                   ('up', _('↑ Max')), ('up_normal', _('↑ Normal')), ('up_min', _('↑ Min')), ('volume', _('Limit GB'))]
        for col, (_key, label) in enumerate(columns, start=1):
            # Kopf zweizeilig und Spalten gleich breit, damit alle sieben auch ins kleinste Fenster passen
            ttk.Label(grid, text=label.replace(' ', '\n', 1), justify='center', style='Hint.TLabel').grid(row=0, column=col, padx=2)
            grid.columnconfigure(col, weight=1, uniform='plan')
        self.plan_vars: dict[int, dict[str, tk.StringVar]] = {}
        plans = self.working.get('plans', {})
        limits = self.working.get('volume_limits', {})
        for row, wan in enumerate(self._wan_list(), start=1):
            plan = plans.get(str(wan), {})
            entry = {}
            for col, (key, _label) in enumerate(columns, start=1):
                value = limits.get(str(wan)) if key == 'volume' else plan.get(key)
                var = tk.StringVar(value=f'{value:g}' if value else '')
                entry[key] = var
                ttk.Entry(grid, textvariable=var, width=4).grid(row=row, column=col, sticky='ew', padx=2, pady=2)
            self.plan_vars[wan] = entry
            ttk.Label(grid, text=cfg.wan_name(self.working, wan)).grid(row=row, column=0, sticky='w', padx=(0, 8), pady=2)
        ttk.Label(f, text=_('Ab 70 % wird der Balken gelb, ab 90 % rot.'), style='Hint.TLabel').pack(anchor='w', pady=(8, 0))
        ttk.Label(f, text=_('Datenvolumen'), style='Head.TLabel').pack(anchor='w', pady=(12, 2))
        self._row(f, _('Abrechnung beginnt am'), self._spin('billing_day', 1, 28, 1, 4), _('Tag des Monats, z. B. 1 oder 15.'))
        self._check(f, 'alert_volume', _('Hinweis bei 80 % und 100 % des Limits'),
                    _('Praktisch für LTE- oder 5G-Reserveleitungen, damit ein Failover nicht teuer wird.'))

    def _wan_list(self) -> list[int]:
        known = sorted(set(self.app.known_wans) | {1, 2})
        return known[:MAX_WANS + 2 + 4 * len(self.working.get('routers', []))]

    def _page_quality(self, f) -> None:
        self._head(f, _('Leitungsqualität'), _('Die App pingt einmal pro Sekunde ein Ziel im Internet. Daraus entstehen Jitter und '
                                              'Paketverlust, die bei Rucklern in Spielen und Videocalls meist wichtiger sind als die Bandbreite.'))
        self._check(f, 'quality_enabled', _('Qualität messen'))
        target = self._var('quality_target')
        self._row(f, _('Ziel'), lambda p: ttk.Combobox(p, textvariable=target, values=['1.1.1.1', '8.8.8.8', '9.9.9.9'], width=18),
                  _('IP-Adresse oder Name. Ohne Adminrechte, über das Windows-Programm ping.'))
        self._check(f, 'quality_gateway_check', _('Aussetzer im Heimnetz herausrechnen'),
                    _('Geht ein Ping verloren, fragt die App zusätzlich die UDM im Heimnetz. Schweigt auch sie, lag es am '
                      'WLAN oder Kabel dieses PCs und nicht an der Internetleitung. Das zählt dann nicht als Paketverlust.'))
        self._check(f, 'alert_loss_enabled', _('Hinweis bei Paketverlust'))
        row = ttk.Frame(f)
        row.pack(anchor='w', padx=(24, 0))
        ttk.Label(row, text=_('ab')).pack(side='left')
        self._spin('alert_loss_pct', 0.1, 100, 0.5, 5)(row).pack(side='left', padx=4)
        ttk.Label(row, text=_('% in einer Minute')).pack(side='left')
        self._check(f, 'call_light', _('Ampel „Videocall / Gaming“ anzeigen (optional)'),
                    _('Zeigt in der Karte, ob Ping, Jitter und Verlust gerade für Zoom, Teams oder Online-Spiele reichen.'))
        ttk.Label(f, text=_('Speedtest'), style='Head.TLabel').pack(anchor='w', pady=(14, 2))
        self._wrapped(f, _('Empfohlen und immer aktiv: Bereinigter Speedtest. Die App misst während des Tests den gesamten Verkehr '
                            'am WAN-Anschluss und rechnet Downloads anderer Geräte (Steam, Usenet, Streaming) heraus. So stimmt das '
                            'Ergebnis, auch wenn nebenbei etwas läuft. Dazu misst jeder Test den Bufferbloat (Note A+ bis F).'),
                      style='Hint.TLabel').pack(fill='x')
        every = self._var('speedtest_every_hours', tk.StringVar, str(self.working.get('speedtest_every_hours', 0)))
        labels = {'0': _('aus'), '1': _('stündlich'), '2': _('alle 2 Stunden'), '3': _('alle 3 Stunden'), '4': _('alle 4 Stunden'),
                  '6': _('alle 6 Stunden'), '12': _('alle 12 Stunden'), '24': _('täglich')}
        shown = tk.StringVar(value=labels.get(every.get(), labels['0']))
        shown.trace_add('write', lambda *_a: every.set(next((k for k, v in labels.items() if v == shown.get()), '0')))
        self._row(f, _('Automatisch (empfohlen)'), lambda p: ttk.Combobox(p, textvariable=shown, values=list(labels.values()),
                                                                                   state='readonly', width=18),
                  _('Empfohlen. Startet nur auf der Hauptleitung und erst, wenn höchstens 5 % des Tarifs genutzt werden. '
                    'Ist sie 2 Stunden lang nicht frei, fällt dieser Test aus.'))
        if not winapi.is_packaged():   # Store-Fassung: keine Schreibzugriffe auf den Router
            self._wrapped(f, _('Speedtest-Bremse (experimentell, für Fortgeschrittene)'), style='Head.TLabel').pack(fill='x', pady=(14, 2))
            self._wrapped(f, _('Nicht nötig für genaue Werte, das erledigt der bereinigte Speedtest. Wer andere Geräte trotzdem bremsen will: '
                                'In UniFi eine Traffic-Regel anlegen, die alle Geräte stark drosselt, ausgeschaltet lassen und hier ihren Namen '
                                'eintragen. Die App schaltet sie nur während des Tests ein und spätestens nach 3 Minuten wieder aus. '
                                'Braucht ein Konto mit Schreibrechten für das Netzwerk.'), style='Hint.TLabel').pack(fill='x')
            self._check(f, 'brake_enabled', _('Speedtest-Bremse benutzen'))
            rule = self._var('brake_rule')
            self._row(f, _('Name der Regel'), lambda p: ttk.Entry(p, textvariable=rule, width=24))
        row = ttk.Frame(f)
        row.pack(fill='x', pady=(10, 0))
        FlatButton(row, _('Tarif-Bericht erstellen …'), self.app.save_report, self.app.theme, padx=12, pady=5).pack(side='left')
        hint = self._wrapped(row, _('Vorab-Check nach den Kriterien der Bundesnetzagentur'), style='Hint.TLabel')
        hint.pack(side='left', fill='x', expand=True, padx=10)

    def _page_export(self, f) -> None:
        self._head(f, _('Weitergabe'), _('Für Home Assistant, Grafana und Co. Beides ist aus, bis du es einschaltest.'))
        ttk.Label(f, text='Prometheus', style='Head.TLabel').pack(anchor='w', pady=(4, 2))
        self._check(f, 'prometheus_enabled', _('Werte unter /metrics bereitstellen'))
        self._row(f, _('Port'), self._spin('prometheus_port', 1024, 65535, 1, 7))
        self._check(f, 'prometheus_lan', _('Auch aus dem Netzwerk erreichbar'), _('Sonst nur von diesem PC (127.0.0.1).'))
        ttk.Label(f, text=_('MQTT / Home Assistant'), style='Head.TLabel').pack(anchor='w', pady=(14, 2))
        self._check(f, 'mqtt_enabled', _('An MQTT-Broker senden'), _('Home Assistant legt die Sensoren automatisch an (MQTT-Discovery).'))
        host = self._var('mqtt_host')
        self._row(f, _('Broker'), lambda p: ttk.Entry(p, textvariable=host, width=28), _('z. B. 192.168.1.10 oder homeassistant.local'))
        self._row(f, _('Port'), self._spin('mqtt_port', 1, 65535, 1, 7))
        self._check(f, 'mqtt_tls', _('Verschlüsselt verbinden (TLS)'),
                    _('Empfohlen, sobald ein Passwort gesetzt ist. Port 8883 nutzt TLS automatisch.'))
        user = self._var('mqtt_username')
        self._row(f, _('Benutzer'), lambda p: ttk.Entry(p, textvariable=user, width=20))
        password = self._var('mqtt_password')
        self._row(f, _('Passwort'), lambda p: ttk.Entry(p, textvariable=password, width=20, show='•'))
        prefix = self._var('mqtt_prefix')
        self._row(f, _('Themen-Präfix'), lambda p: ttk.Entry(p, textvariable=prefix, width=20), _('Zustand unter <Präfix>/state'))

    def _page_routers(self, f) -> None:
        self._head(f, _('Weitere Router'), _('Zum Beispiel Zuhause und Büro in einem Fenster. Die Leitungen weiterer Router '
                                            'erscheinen als eigene Karten. Speedtest und Großverbraucher gelten für den Hauptrouter.'))
        self.routers = [dict(r) for r in self.working.get('routers', [])]
        self.router_list = tk.Listbox(f, height=5, bg=self.app.theme.color('card'), fg=self.app.theme.color('text'),
                                      highlightthickness=1, highlightbackground=self.app.theme.color('border'), activestyle='none',
                                      selectbackground=self.app.theme.color('accent'), font=(self.app.theme.font, 10))
        self.router_list.pack(fill='x', pady=(4, 6))
        buttons = ttk.Frame(f)
        buttons.pack(anchor='w')
        t = self.app.theme
        FlatButton(buttons, _('Hinzufügen …'), lambda: self._edit_router(None), t, padx=10, pady=4).pack(side='left')
        FlatButton(buttons, _('Bearbeiten …'), self._edit_selected_router, t, padx=10, pady=4).pack(side='left', padx=6)
        FlatButton(buttons, _('Ein/Aus'), self._toggle_router, t, padx=10, pady=4).pack(side='left', padx=(0, 6))
        FlatButton(buttons, _('Entfernen'), self._remove_router, t, padx=10, pady=4).pack(side='left')
        ttk.Label(f, text=_('Höchstens {n} weitere Router.').format(n=cfg.MAX_ROUTERS), style='Hint.TLabel').pack(anchor='w', pady=(6, 0))
        self._fill_routers()

    def _fill_routers(self) -> None:
        self.router_list.delete(0, 'end')
        for index, router in enumerate(self.routers, start=1):
            mode = _('API-Schlüssel') if router.get('auth_mode') == 'api_key' else router.get('username', '')
            role = _('Ausfall-Router') if router.get('role') == 'standby' else _('Parallel')
            state = '' if cfg.router_enabled(router) else f"  ·  {_('aus')}"
            self.router_list.insert('end', f"{router.get('name') or f'Router {index + 1}'}  ·  {router.get('host')}  ·  {role}  ·  {mode}{state}")

    def _edit_selected_router(self) -> None:
        selection = self.router_list.curselection()
        if selection:
            self._edit_router(selection[0])

    def _toggle_router(self) -> None:
        selection = self.router_list.curselection()
        if selection:
            router = self.routers[selection[0]]
            router['enabled'] = 'off' if cfg.router_enabled(router) else 'on'
            self._fill_routers()
            self.router_list.selection_set(selection[0])

    def _remove_router(self) -> None:
        selection = self.router_list.curselection()
        if selection:
            del self.routers[selection[0]]
            self._fill_routers()

    def _edit_router(self, index: int | None) -> None:
        if index is None and len(self.routers) >= cfg.MAX_ROUTERS:
            return
        RouterDialog(self, self.routers[index] if index is not None else {}, lambda data: self._router_saved(index, data))

    def _router_saved(self, index: int | None, data: dict[str, Any]) -> None:
        if index is None:
            self.routers.append(data)
        else:
            old = self.routers[index]
            if old.get('host') != data.get('host'):
                data['tls_fingerprint'] = ''
            else:
                data['tls_fingerprint'] = old.get('tls_fingerprint', '')
            if 'id' in old:
                data['id'] = old['id']   # feste Kennung behalten, daran haengen Verlauf und Leitungseinstellungen
            self.routers[index] = data
        self._fill_routers()

    def _page_alerts(self, f) -> None:
        self._head(f, _('Benachrichtigungen'), _('Erscheinen als Windows-Benachrichtigung und werden im Ausfall-Protokoll gespeichert.'))
        self._check(f, 'notify_offline', _('Leitung offline oder UDM nicht erreichbar'))
        self._check(f, 'notify_failover', _('Umschaltung auf eine andere Leitung'))
        self._check(f, 'notify_recovered', _('Leitung wieder online'))
        self._check(f, 'notify_ip_change', _('Neue öffentliche IP-Adresse (Zwangstrennung)'))
        self._check(f, 'weekly_report', _('Wochenbericht'), _('Einmal pro Woche als Benachrichtigung und HTML-Datei im Datenordner.'))
        self._check(f, 'notify_new_devices', _('Neues, unbekanntes Gerät im Netz (optional)'),
                    _('Beim ersten Mal lernt die App alle vorhandenen Geräte. Danach meldet sie jedes neue.'))
        self._check(f, 'failover_measure', _('Dauer einer Umschaltung messen (optional)'),
                    _('Wertet den Ping rund um die Umschaltung aus und meldet, wie lange das Internet weg war.'))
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
        def hook_row(parent):
            box = ttk.Frame(parent)
            ttk.Entry(box, textvariable=hook, width=20).pack(side='left', fill='x', expand=True)
            FlatButton(box, _('Testen'), self._test_webhook, self.app.theme, padx=10, pady=2).pack(side='left', padx=(6, 0))
            return box
        self._row(f, _('Webhook (optional)'), hook_row,
                  _('Adresse von ntfy, Discord, Home Assistant o. ä. Bekommt jede Benachrichtigung zusätzlich.'))
        self.webhook_result = ttk.Label(f, text='', style='Hint.TLabel')
        self.webhook_result.pack(anchor='w')
        FlatButton(f, _('Test-Benachrichtigung senden'), self._test_notification, self.app.theme, padx=12, pady=5).pack(anchor='w', pady=8)

    def _test_webhook(self) -> None:
        url = self.vars['webhook_url'].get().strip()
        if not url:
            self.webhook_result.configure(text=_('Bitte zuerst eine Webhook-Adresse eintragen.'), foreground=self.app.theme.color('warning'))
            return
        self.webhook_result.configure(text=_('Sende Test …'), foreground=self.app.theme.color('muted'))
        note = Notification('test', _('Test von UDM WAN Speed Monitor'), _('Der Webhook funktioniert.'), 0, 'info')

        def done(ok: bool, detail: str) -> None:
            def show() -> None:
                if not self.winfo_exists():
                    return
                text = (_('✓ Webhook erreicht ({d}). Prüfe, ob die Nachricht angekommen ist.') if ok
                        else _('✗ Webhook fehlgeschlagen: {d}')).format(d=detail)
                self.webhook_result.configure(text=text, foreground=self.app.theme.color('ok' if ok else 'error'))
            self.app.ui_call(show)   # done kommt aus dem Sende-Thread
        send_webhook(url, note, done)

    def _test_notification(self) -> None:
        note = Notification('test', _('Test von UDM WAN Speed Monitor'), _('Benachrichtigungen funktionieren.'), 0, 'info')
        shown = self.app.tray.notify(note.title, note.message)
        url = self.vars['webhook_url'].get().strip()
        if url:
            send_webhook(url, note, keep=False)   # ein Test wird nicht nachgesendet
        self.message.configure(text=_('Gesendet.') if shown or url else _('Kein Infobereich verfügbar.'))

    def _page_history(self, f) -> None:
        self._head(f, _('Verlauf'), _('Speichert 10-Sekunden-Mittelwerte lokal in SQLite. Grundlage für 1 h bis 30 Tage, '
                                     'Statistik, Verfügbarkeit und CSV-Export. 30 Tage brauchen etwa 30 MB.'))
        self._check(f, 'history_enabled', _('Verlauf speichern'))
        self._check(f, 'router_backfill', _('Lücken aus dem Verlauf des Routers füllen'),
                    _('War der PC aus, holt die App die fehlende Zeit von der UDM: 24 Stunden in 5-Minuten-, 7 Tage in Stundenwerten.'))
        self._row(f, _('Aufbewahren (Tage)'), self._spin('history_days', 1, 365, 1))
        self._buttons(f, [(_('Statistik öffnen'), self.app.open_stats),
                          (_('Messwerte als CSV …'), lambda: self._export_csv('samples')),
                          (_('Ereignisse als CSV …'), lambda: self._export_csv('events'))])

    def _export_csv(self, what: str) -> None:
        if self.app.history is None:
            return
        target = filedialog.asksaveasfilename(parent=self, defaultextension='.csv', initialfile=f'udm-{what}.csv',
                                              filetypes=[('CSV', '*.csv')])
        if target:
            self.app.history.flush()
            count = (self.app.history.export_samples_csv if what == 'samples' else self.app.history.export_events_csv)(Path(target))
            self.message.configure(text=_('{n} Zeilen exportiert.').format(n=count))

    def _page_modules(self, f) -> None:
        self._head(f, _('Module'), _('Alle Zusatzfunktionen auf einen Blick. Schalte ein, was du brauchst.'))
        for module in MODULES:
            title = ttk.Frame(f)
            title.pack(fill='x', pady=(12, 0))
            ttk.Label(title, text=_(module.title), style='Head.TLabel').pack(side='left')
            count = ttk.Label(title, style='Hint.TLabel')
            count.pack(side='left', padx=10)
            self._wrapped(f, _(module.text), style='Hint.TLabel').pack(fill='x', pady=(0, 2))
            switches = [self._feature_row(f, feature) for feature in module.features]

            def refresh(*_a, label=count, switches=switches) -> None:
                label.configure(text=_('{n} von {m} an').format(n=sum(bool(v.get()) for v in switches), m=len(switches)))

            for var in switches:
                var.trace_add('write', refresh)
            refresh()

    def _feature_row(self, f, feature: Feature) -> tk.Variable:
        var = self._var(feature.key, tk.BooleanVar, bool(self.working.get(feature.key)))
        row = ttk.Frame(f)
        row.pack(fill='x', pady=(4, 0))
        row.columnconfigure(1, weight=1)
        # Beschriftung als eigener Text, weil ein ttk.Checkbutton nicht umbrechen kann
        box = ttk.Checkbutton(row, variable=var, command=lambda: self._feature_toggled(feature))
        box.grid(row=0, column=0, sticky='n')
        label = self._wrapped(row, _(feature.label))
        label.grid(row=0, column=1, sticky='ew')
        label.bind('<Button-1>', lambda _e: box.invoke())
        FlatButton(row, _('Einstellen …'), lambda: self.show_page(feature.page), self.app.theme, padx=10, pady=2).grid(
            row=0, column=2, sticky='ne', padx=(8, 0))
        if feature.hint:   # unter dem Knopf durchlaufen lassen, damit in schmalen Fenstern mehr Platz bleibt
            self._wrapped(row, _(feature.hint), style='Hint.TLabel').grid(row=1, column=1, columnspan=2, sticky='ew')
        return var

    def _feature_toggled(self, feature: Feature) -> None:
        """Voraussetzungen mitschalten und sagen, was sich dadurch geaendert hat."""
        on = bool(self.vars[feature.key].get())
        changes = linked_changes(feature.key, on, {key: bool(self.vars[key].get()) for key in FEATURES})
        for key, value in changes.items():
            self.vars[key].set(value)
        names = ', '.join(_(FEATURES[key].label) for key in changes)
        message = ''
        if names:
            message = (_('Mit eingeschaltet: {l}') if on else _('Mit ausgeschaltet: {l}')).format(l=names)
        if on and feature.setup and not str(self.vars[feature.setup].get()).strip():
            self.show_page(feature.page)
            message = _(feature.setup_hint)
        self.message.configure(text=message)

    def _page_system(self, f) -> None:
        self._head(f, _('System'))
        store = winapi.is_packaged()
        if store:
            row = ttk.Frame(f)
            row.pack(anchor='w', pady=(4, 0))
            FlatButton(row, _('Autostart in Windows einstellen …'), winapi.open_startup_settings, self.app.theme,
                       padx=12, pady=5).pack(side='left')
            self._wrapped(f, _('In der Store-Fassung schaltest du den Autostart unter Einstellungen › Apps › Autostart ein. '
                                'Updates kommen über den Microsoft Store.'), style='Hint.TLabel').pack(fill='x')
        else:
            self._check(f, 'autostart', _('Mit Windows starten'), _('Eintrag unter HKCU\\…\\Run, ohne Konsolenfenster.'))
            self._check(f, 'check_updates', _('Beim Start nach neuen Versionen suchen'),
                        _('Fragt nur die öffentliche GitHub-Seite ab. Updates werden erst nach deiner Bestätigung geladen und vor dem '
                          'Austausch per Prüfsumme kontrolliert.'))
        self._check(f, 'power_saver', _('Strom sparen'), _('Im Akkubetrieb oder wenn das Fenster versteckt ist, fragt die App seltener ab.'))
        ttk.Label(f, text=_('Sichern und übertragen'), style='Head.TLabel').pack(anchor='w', pady=(12, 2))
        self._buttons(f, [(_('Einstellungen exportieren …'), self._export_settings),
                          (_('Einstellungen importieren …'), self._import_settings)], pady=0)
        ttk.Label(f, text=_('Das Passwort wird nicht exportiert, es ist an diesen PC gebunden.'), style='Hint.TLabel').pack(anchor='w')
        self._buttons(f, [(_('Diagnose speichern …'), self.app.save_diagnosis), (_('Datenordner öffnen'), self._open_folder)])
        portable = (paths.RUNTIME_DIR / 'portable.flag').exists()
        self._wrapped(f, _('Datenordner: {p}').format(p=paths.data_dir()) + ('  ' + _('(portabel)') if portable else ''),
                      style='Hint.TLabel').pack(fill='x', pady=(6, 0))
        self._wrapped(f, _('Portabel: lege eine leere Datei „portable.flag“ neben die EXE, dann landen alle Daten im Ordner „Daten“.'),
                      style='Hint.TLabel').pack(fill='x')
        ttk.Label(f, text=_('Datenschutz'), style='Head.TLabel').pack(anchor='w', pady=(14, 2))
        if store:
            privacy = _('Alle Messwerte bleiben auf diesem PC. Ins Internet gehen nur: der Ping zum Messziel, der DNS-Check (nur '
                        'wenn du ihn startest) und das, was du selbst einschaltest (Webhook, MQTT, Prometheus). Updates kommen über '
                        'den Microsoft Store. Es gibt keine Telemetrie und kein Konto.')
        else:
            privacy = _('Alle Messwerte bleiben auf diesem PC. Ins Internet gehen nur: der Ping zum Messziel, der Update-Check bei '
                        'GitHub, der DNS-Check (nur wenn du ihn startest) und das, was du selbst einschaltest (Webhook, MQTT, '
                        'Prometheus). Es gibt keine Telemetrie und kein Konto.')
        self._wrapped(f, privacy, style='Hint.TLabel').pack(fill='x')
        ttk.Label(f, text=f'{APP_NAME} {__version__}  ·  {PUBLISHER}  ·  {_("Autor")}: {AUTHOR}', style='Hint.TLabel').pack(anchor='w', pady=(14, 0))
        if not store:   # Store-Fassung: Updates kommen aus dem Store, kein eigener Knopf
            upd = ttk.Frame(f)
            upd.pack(anchor='w', fill='x', pady=(10, 0))
            self._update_button = FlatButton(upd, _('Nach Updates suchen'), self._check_updates, self.app.theme, padx=12, pady=5)
            self._update_button.pack(side='left')
            self._install_button = FlatButton(upd, _('Jetzt aktualisieren'), self._install_update, self.app.theme, padx=12, pady=5)
            self._update_info = ttk.Label(upd, text='', style='Hint.TLabel')
            self._update_info.pack(side='left', padx=(10, 0))
        logout = ttk.Frame(f)
        logout.pack(anchor='w', pady=(10, 0))
        FlatButton(logout, _('Abmelden und Passwort löschen'), self._logout, self.app.theme, padx=12, pady=5).pack(side='left')

    def _check_updates(self) -> None:
        self._update_info.configure(text=_('Suche …'))
        self._install_button.pack_forget()

        def done(state: str, text: str) -> None:
            try:
                self._update_info.configure(text=text)
                if state == 'new':
                    self._install_button.pack(side='left', padx=(10, 0), before=self._update_info)
            except tk.TclError:
                pass   # Fenster inzwischen geschlossen
        self.app.check_updates_now(done)

    def _install_update(self) -> None:
        self.app.install_update()

    def _open_folder(self) -> None:
        import os
        import subprocess
        folder = str(paths.data_dir())
        try:
            if hasattr(os, 'startfile'):
                os.startfile(folder)  # type: ignore[attr-defined]  # noqa: S606 (eigener Datenordner)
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
            sharing = cfg.sharing_changes(self.app.config, Path(source))
            allow = bool(sharing) and messagebox.askyesno(
                APP_NAME, _('Die Datei würde Folgendes einschalten oder umlenken:\n\n{l}\n\n'
                            'Damit gehen Werte an ein anderes Ziel oder die App schreibt auf den Router. '
                            'Nur übernehmen, wenn du der Datei vertraust. Übernehmen?').format(l='\n'.join(sharing)),
                default='no', parent=self)
            imported = cfg.import_settings(self.app.config, Path(source), allow_sharing=allow)
        except (OSError, ValueError) as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)
            return
        self.app.apply_settings(imported, reconnect=True)
        self.destroy()

    def _logout(self) -> None:
        self.app.stop_monitoring()
        cleared = dict(password='', password_encrypted='', api_key='', api_key_encrypted='')
        self.working.update(cleared)
        self.app.config.update(cleared)
        self.app.save_config()
        self.vars['password'].set('')
        self.vars['api_key'].set('')
        self.app.window.set_status(_('Abgemeldet, gespeicherte Zugangsdaten entfernt.'), 'warning')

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
                values[key] = str(value).strip() if key not in ('password', 'api_key', 'mqtt_password') else str(value)
        if hasattr(self, 'wan_vars'):
            # Leitungen, die hier nicht angezeigt werden (z. B. Router gerade aus oder offline), behalten ihre Einstellungen
            before = self.working.get('visible_wans') or []
            shown = [wan for wan, (show, _n) in self.wan_vars.items() if show.get()]
            known_all = set(self.wan_vars) | set(self.app.known_wans) | set(self.app.report_wans())
            others = {w for w in (before or known_all) if w not in self.wan_vars}
            result = set(shown) | others
            # Alles Bekannte sichtbar: "alle" speichern, damit spaeter hinzukommende Leitungen ebenfalls erscheinen
            values['visible_wans'] = [] if known_all <= result else sorted(result)
            names = {k: v for k, v in self.working.get('wan_names', {}).items() if not _shown_here(k, self.wan_vars)}
            names.update({str(wan): name.get().strip() for wan, (_s, name) in self.wan_vars.items() if name.get().strip()})
            values['wan_names'] = names
        if hasattr(self, 'plan_vars'):
            plans = {k: v for k, v in self.working.get('plans', {}).items() if not _shown_here(k, self.plan_vars)}
            limits = {k: v for k, v in self.working.get('volume_limits', {}).items() if not _shown_here(k, self.plan_vars)}
            for wan, entry_vars in self.plan_vars.items():
                entry = {}
                for key, var in entry_vars.items():
                    try:
                        number = float(var.get().replace(',', '.'))
                    except ValueError:
                        continue
                    if number <= 0:
                        continue
                    if key == 'volume':
                        limits[str(wan)] = number
                    else:
                        entry[key] = number
                if entry:
                    plans[str(wan)] = entry
            values['plans'] = plans
            values['volume_limits'] = limits
        values['routers'] = [dict(r) for r in getattr(self, 'routers', values.get('routers', []))]
        return values

    def save(self) -> None:
        values = self._collect()
        # Was hier nicht geaendert wurde, kann die App inzwischen selbst fortgeschrieben haben (Wochenbericht erledigt,
        # neue Geraete gelernt, Fenster verschoben): dann gilt der laufende Stand, nicht der vom Oeffnen
        values.update({key: deepcopy(self.app.config[key]) for key, before in self.opened.items()
                       if key in self.app.config and values.get(key) == before})
        _keep_learned_fingerprints(values['routers'], self.opened.get('routers', []), self.app.config.get('routers', []))
        cfg.ensure_router_ids(values)   # neue Router genau einmal mit Kennung versehen
        extra = any(cfg.has_credentials(r) and cfg.router_enabled(r) for r in values.get('routers', []))
        if not cfg.has_credentials(values) and not self.app.demo and not extra:
            self.show_page('connection')
            self.message.configure(text=_('Router-IP und Zugangsdaten (Passwort oder API-Schlüssel) sind erforderlich.'))
            return
        if not valid_target(str(values.get('quality_target', '')).strip()):
            self.show_page('quality')
            self.message.configure(text=_('Ping-Ziel ungültig. Bitte eine IP-Adresse oder einen Hostnamen eintragen.'))
            return
        old = self.app.config
        reconnect = any(values.get(k) != old.get(k) for k in ('host', 'username', 'password', 'site', 'poll_seconds', 'tls_mode',
                                                              'tls_fingerprint', 'auth_mode', 'api_key', 'routers', 'realtime'))
        if values['host'] != old.get('host'):
            values['tls_fingerprint'] = ''
        normalized = cfg.normalize(values)
        normalized['password'] = values['password']
        normalized['api_key'] = values.get('api_key', '')
        normalized['mqtt_password'] = values.get('mqtt_password', old.get('mqtt_password', ''))
        normalized['routers'] = values.get('routers', [])
        self.app.apply_settings(normalized, reconnect=reconnect or not self.app.monitors)
        self.destroy()


def _keep_learned_fingerprints(edited: list[dict[str, Any]], opened: list[dict[str, Any]], live: list[dict[str, Any]]) -> None:
    """Fingerabdruecke, die bei offenem Fenster gelernt oder bestaetigt wurden, in die bearbeitete Router-Liste uebernehmen.

    Abgleich ueber die feste Kennung. Nur bei gleicher Adresse und wenn der Fingerabdruck im Fenster unveraendert ist;
    geloeschte oder neu bestaetigte bleiben, wie der Nutzer sie gesetzt hat.
    """
    before = {r['id']: r for r in opened if 'id' in r}
    now = {r['id']: r for r in live if 'id' in r}
    for router in edited:
        old, current = before.get(router.get('id')), now.get(router.get('id'))
        if old is None or current is None or not (router.get('host') == old.get('host') == current.get('host')):
            continue
        if router.get('tls_fingerprint', '') == old.get('tls_fingerprint', ''):
            router['tls_fingerprint'] = current.get('tls_fingerprint', '')


def _shown_here(key: Any, shown: dict[int, Any]) -> bool:
    """True, wenn die Leitung mit diesem Schluessel im Dialog steht und dort bearbeitet wird."""
    try:
        return int(key) in shown
    except (TypeError, ValueError):
        return False


class RouterDialog(tk.Toplevel):
    """Zugangsdaten eines weiteren Routers."""

    def __init__(self, parent: SettingsWindow, router: dict[str, Any], on_save) -> None:
        super().__init__(parent)
        self.on_save = on_save
        t = parent.app.theme
        self.title(_('Router'))
        self.configure(bg=t.color('card'))
        self.transient(parent)
        self.resizable(False, False)
        body = ttk.Frame(self)
        body.pack(fill='both', expand=True, padx=16, pady=14)
        self.vars = {key: tk.StringVar(value=str(router.get(key, default))) for key, default in cfg.ROUTER_FIELDS.items()
                     if not key.endswith('_encrypted')}
        self.vars['password'] = tk.StringVar(value=router.get('password', ''))
        self.vars['api_key'] = tk.StringVar(value=router.get('api_key', ''))
        rows = [('name', _('Name'), ''), ('host', _('Router-IP oder URL'), ''), ('site', _('Site'), ''),
                ('username', _('Benutzername'), ''), ('password', _('Passwort'), '•'), ('api_key', _('API-Schlüssel'), '•')]
        for row, (key, label, show) in enumerate(rows):
            ttk.Label(body, text=label).grid(row=row, column=0, sticky='w', pady=3)
            ttk.Entry(body, textvariable=self.vars[key], width=30, show=show).grid(row=row, column=1, sticky='w', padx=8)
        ttk.Label(body, text=_('Anmeldung')).grid(row=len(rows), column=0, sticky='w', pady=3)
        modes = ttk.Frame(body)
        modes.grid(row=len(rows), column=1, sticky='w', padx=8)
        ttk.Radiobutton(modes, text=_('Passwort'), value='password', variable=self.vars['auth_mode']).pack(side='left')
        ttk.Radiobutton(modes, text=_('API-Schlüssel'), value='api_key', variable=self.vars['auth_mode']).pack(side='left', padx=8)
        ttk.Label(body, text=_('Rolle')).grid(row=len(rows) + 1, column=0, sticky='w', pady=3)
        roles = ttk.Frame(body)
        roles.grid(row=len(rows) + 1, column=1, sticky='w', padx=8)
        ttk.Radiobutton(roles, text=_('Parallel'), value='parallel', variable=self.vars['role']).pack(side='left')
        ttk.Radiobutton(roles, text=_('Ausfall-Router'), value='standby', variable=self.vars['role']).pack(side='left', padx=8)
        ttk.Label(body, text=_('Ein Ausfall-Router wartet in Bereitschaft. Übernimmt er den Verkehr, kommt eine Benachrichtigung.'),
                  style='Hint.TLabel', wraplength=380).grid(row=len(rows) + 2, column=0, columnspan=2, sticky='w')
        enabled = tk.BooleanVar(value=self.vars['enabled'].get() != 'off')
        ttk.Checkbutton(body, text=_('Aktiv'), variable=enabled,
                        command=lambda: self.vars['enabled'].set('on' if enabled.get() else 'off')).grid(
            row=len(rows) + 3, column=1, sticky='w', padx=8, pady=3)
        self.message = ttk.Label(body, text='', style='Hint.TLabel')
        self.message.grid(row=len(rows) + 4, column=0, columnspan=2, sticky='w', pady=(8, 0))
        buttons = ttk.Frame(body)
        buttons.grid(row=len(rows) + 5, column=0, columnspan=2, sticky='e', pady=(10, 0))
        FlatButton(buttons, _('Übernehmen'), self._save, t, role='accent', padx=14, pady=5).pack(side='right')
        FlatButton(buttons, _('Abbrechen'), self.destroy, t, padx=12, pady=5).pack(side='right', padx=8)
        self.bind('<Escape>', lambda _e: self.destroy())

    def _save(self) -> None:
        data = {key: var.get().strip() if key not in ('password', 'api_key') else var.get() for key, var in self.vars.items()}
        data['site'] = data.get('site') or 'default'
        if not cfg.has_credentials(data):
            self.message.configure(text=_('Router-IP und Zugangsdaten (Passwort oder API-Schlüssel) sind erforderlich.'))
            return
        self.on_save(data)
        self.destroy()
