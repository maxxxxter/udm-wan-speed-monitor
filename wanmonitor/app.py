"""Steuerung der Anwendung: verbindet Abfrage, Verlauf, Alarme, Theme und Fenster."""
from __future__ import annotations

import copy
import logging
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox
from collections import deque
from typing import Any

from unifi_core import Snapshot

from . import APP_NAME, config as cfg, paths
from .alerts import AlertEngine
from .history import History, gap_limit, open_history
from .quality import Pinger
from unifi_core.plaintext import PlaintextWatcher
from .extras import DeviceWatcher, IpWatcher
from .i18n import _, set_language
from .monitor import Monitor, StateTracker
from .theme import Theme, ThemeLibrary
from .ui.chart import Point
from .ui.main_window import MainWindow
from .ui.widgets import resolve_font, set_default_units
from .winapi import is_packaged, on_screen, pin_to_desktop, repair_autostart, show_in_taskbar, style_title_bar, windows_prefers_dark

from .app_parts.dialogs import DialogsMixin
from .app_parts.features import FeaturesMixin
from .app_parts.polling import PollingMixin

log = logging.getLogger('wanmon')


class App(PollingMixin, DialogsMixin, FeaturesMixin):
    def __init__(self, root: tk.Tk, demo: bool = False, start_minimized: bool = False) -> None:
        self.root = root
        self.demo = demo
        # Demo: immer Standardwerte, nie die echten Einstellungen (auch keine Uebernahme aelterer Dateien)
        self.config = cfg.normalize({}) if demo else cfg.load()
        set_language(self.config['language'])
        set_default_units(self.config['units'])
        self.themes = ThemeLibrary(paths.themes_dir())
        self.theme: Theme = copy.deepcopy(self._configured_theme())
        self.history: History | None = None
        if self.config['history_enabled']:
            try:
                self.history = open_history(paths.history_path() if not demo else ':memory:', self.config['history_days'])
                self.history.max_gap = gap_limit(self.config['poll_seconds'])
                self.history.prune()
                # Kennungen mit vorhandenem Verlauf (auch von frueher entfernten Routern) nicht neu vergeben
                cfg.reserve_router_ids(self.config, self.history.wan_indexes())
            except Exception as exc:
                log.warning('Verlauf nicht verfuegbar: %s', exc)
                if self.history is not None:
                    self.history.close()
                self.history = None
        self.alerts = AlertEngine(self.config, self._names())
        self.live: dict[int, deque[Point]] = {}
        self.snapshot: Snapshot | None = None
        self.known_wans: list[int] = []
        self._shown_no_data = False
        self.open_events: dict[tuple[int, str], int] = {}
        # Auftraege aus Hintergrund-Threads an die Oberflaeche (Tk darf nur im eigenen Thread angefasst werden)
        self.ui_calls: queue.SimpleQueue = queue.SimpleQueue()
        self.pending_closes: dict[int, float] = {}    # Ereignis -> Ende, noch nicht geschrieben
        self.next_close_retry = 0.0
        self.monitors: dict[int, Monitor] = {}
        self._brake_shown = False   # Hinweis "Bremse aktiv" schon gezeigt
        self.router_snaps: dict[int, Snapshot] = {}
        self.router_seen: dict[int, float] = {}
        self.trackers: dict[int, StateTracker] = {}
        self.integration_only = False
        self.pinger: Pinger | None = None
        self.taskbar = None
        self.exporters: dict[str, Any] = {}
        self.clients: list[dict[str, Any]] = []
        self.speedtest_started = 0.0
        self.last_auto_speedtest = 0.0
        self.auto_waiting_since = 0.0
        self.speedtest_load: dict[str, float] = {}
        self.volume_alerted: set[tuple[int, int, str]] = set()
        self.period_bytes: dict[int, float] = {}
        self.ip_watcher = IpWatcher()
        self.plaintext_watch = PlaintextWatcher()
        self.client_names: dict[str, str] = {}
        self.device_watcher = DeviceWatcher(self.config.get('known_devices'))
        self.clients_seen = 0.0
        self.power_saving = False
        self.mini = None
        self.settings_window = None
        self.editor_window = None
        self.stats_window = None
        self.exiting = False
        self.last_series_refresh = 0.0
        self.speedtest: dict[str, Any] | None = None
        self.status_hold_until = 0.0

        from .ui.tray import Tray
        self.tray = Tray(self)
        root.title(APP_NAME)
        root.overrideredirect(True)
        root.minsize(260, 150)
        c = self.config
        if not on_screen(c['window_x'], c['window_y'], c['window_width'], c['window_height']):
            c['window_x'], c['window_y'] = cfg.DEFAULTS['window_x'], cfg.DEFAULTS['window_y']   # Monitor abgesteckt
        root.geometry(f"{c['window_width']}x{c['window_height']}+{c['window_x']}+{c['window_y']}")
        root.attributes('-topmost', bool(self.config['always_on_top']))
        icon = paths.icon_path()
        if icon:
            try:
                root.iconbitmap(default=str(icon))
            except tk.TclError:
                pass
        self.theme.font = resolve_font(root, self.theme.font)
        self.window = MainWindow(self, root)
        self.window.build(self._visible_wans())
        self._desktop_keeper: str | None = None
        root.after(50, lambda: show_in_taskbar(root))
        if self.config.get('main_desktop'):
            root.after(200, self._apply_main_desktop)
        root.protocol('WM_DELETE_WINDOW', self.on_close_button)
        self.tray.start()
        if self.config['mini_window']:
            root.after(300, self.toggle_mini)
        if start_minimized or self.config['start_minimized']:
            root.after(400, self.minimize)
        root.after(200, self._drain)
        root.after(15000, self._export_tick)
        if self.config['autostart'] and not demo:
            repair_autostart()   # nur reparieren, wenn der Eintrag fehlt oder ins Leere zeigt
        if self.config['check_updates'] and not demo and not is_packaged():   # Store-Fassung: Updates kommen aus dem Store
            threading.Thread(target=self._check_updates, daemon=True).start()
        if self.config['taskbar_widget']:
            root.after(500, self.toggle_taskbar)
        self.start_quality()
        self.start_exporters()
        root.after(5000, self._tick_fast)
        root.after(20000, self._tick_slow)
        if not demo:
            root.after(1500, self._show_migration_note)
        if self.has_credentials() or demo or self._extra_routers():
            self.start_monitoring()
        else:
            self.window.set_status(_('Nicht verbunden. Bitte Router und Zugangsdaten eintragen.'), 'warning')
            root.after(300, lambda: self.open_settings('connection'))

    @property
    def monitor(self) -> Monitor | None:
        """Der Hauptrouter (Speedtest, Grossverbraucher)."""
        return self.monitors.get(0)

    # --- Hilfen ------------------------------------------------------------------------------
    def _names(self) -> dict[int, str]:
        return {int(k): v for k, v in self.config.get('wan_names', {}).items() if v}

    def _show_migration_note(self) -> None:
        """Einmaliger Hinweis, wenn bei der Uebernahme aus der EXE/MSI-Fassung etwas nur als Kopie abgelegt wurde."""
        note = paths.data_dir() / paths.MIGRATION_NOTE
        if not note.exists():
            return
        try:
            note.unlink()
        except OSError:
            return
        messagebox.showinfo(APP_NAME, _('Diese Fassung hatte schon eigene Daten. Verlauf bzw. Einstellungen der vorher '
                                        'installierten Version wurden deshalb nicht zusammengeführt, sondern als Kopie '
                                        'im Datenordner abgelegt (history-classic.sqlite, config-classic.json). '
                                        'Das Original ist unverändert.'), parent=self.root)

    def wan_label(self, wan: int) -> str:
        return cfg.wan_name(self.config, wan)

    def has_credentials(self) -> bool:
        return cfg.has_credentials(self.config)

    def _extra_routers(self) -> list[int]:
        """Kennungen der weiteren Router, die eingeschaltet sind und Zugangsdaten haben."""
        if self.demo:
            return []
        return [entry['id'] for entry in self.config['routers'][:cfg.MAX_ROUTERS]
                if isinstance(entry.get('id'), int) and cfg.has_credentials(entry) and cfg.router_enabled(entry)]

    def _stale_limit(self) -> float:
        """Ab diesem Alter in Sekunden gelten die Werte eines Routers als veraltet."""
        return max(30.0, 5 * float(self.config['poll_seconds']))

    def report_wans(self) -> list[int]:
        """Leitungen fuer Statistik und Wochenbericht: bekannte plus alle mit gespeicherten Daten."""
        wans = set(self.known_wans)
        if self.history is not None:
            wans.update(self.history.wan_indexes())
        # Seit 2.0.2 haben Router feste Kennungen: Leitungen entfernter Router sicher ausblenden
        current = {0, *cfg.router_ids(self.config)}
        return sorted({w for w in wans if w // cfg.ROUTER_OFFSET in current} or {1})

    def display_index(self, snapshot: Snapshot) -> int:
        """Leitung fuer Tray, Taskleiste und Mini-Fenster: die aktive, sonst die erste mit frischen Werten."""
        if snapshot.active_index:
            return snapshot.active_index
        for reading in snapshot.readings:
            if not self.is_stale(reading.index) and reading.online is not False:
                return reading.index
        return snapshot.readings[0].index if snapshot.readings else 1

    def is_stale(self, wan: int) -> bool:
        """True, wenn der Router dieser Leitung seit einer Weile keine Werte geliefert hat."""
        router = wan // cfg.ROUTER_OFFSET
        return time.time() - self.router_seen.get(router, 0.0) > self._stale_limit()

    def _configured_theme(self) -> Theme:
        name = self.config['theme']
        if self.config['follow_windows_theme'] and not windows_prefers_dark():
            name = self.config['theme_light']
        return self.themes.get(name)

    def _visible_wans(self) -> list[int]:
        chosen = self.config.get('visible_wans') or []
        wans = [w for w in self.known_wans if not chosen or w in chosen]
        if not wans and not self.known_wans:
            return chosen or [1]
        return wans

    def save_config(self) -> None:
        if self.demo:
            return
        try:
            cfg.save(self.config)
        except OSError as exc:
            log.warning('Einstellungen nicht gespeichert: %s', exc)

    def remember_geometry(self) -> None:
        if self.root.state() != 'normal':
            return
        self.config.update(window_width=self.root.winfo_width(), window_height=self.root.winfo_height(),
                           window_x=self.root.winfo_x(), window_y=self.root.winfo_y())
        self.save_config()

    def status(self, text: str, level: str = 'muted', hold: float = 0.0) -> None:
        """Statuszeile setzen. Mit ``hold`` bleibt die Meldung stehen und wird nicht vom naechsten Messwert ueberschrieben."""
        if hold:
            self.status_hold_until = time.time() + hold
        elif time.time() < self.status_hold_until:
            return
        self.window.set_status(text, level)

    # --- Theme -------------------------------------------------------------------------------
    def apply_theme(self, theme: Theme) -> None:
        """Wendet ein Theme sofort an (auch fuer die Live-Vorschau im Editor)."""
        theme = copy.deepcopy(theme)
        theme.font = resolve_font(self.root, theme.font)
        self.theme = theme
        self.window.build(self._visible_wans())
        if self.snapshot:
            self.window.update_snapshot(self.snapshot)
        self.refresh_series(force=True)
        if self.mini is not None:
            self.mini.build()
            self.mini.resize()
        if self.taskbar is not None:
            self.taskbar.place_on_taskbar()  # Einheit oder Schrift kann sich geaendert haben
        style_title_bar(self.root, theme.dark, theme.color('title_bar'), theme.color('text'))

    def select_theme(self, name: str) -> None:
        theme = self.themes.get(name)
        if theme.dark or not self.config['follow_windows_theme']:
            self.config['theme'] = theme.name
        else:
            self.config['theme_light'] = theme.name
        self.save_config()
        self.apply_theme(theme)


    # --- Fenster -----------------------------------------------------------------------------
    def minimize(self) -> None:
        if self.config['minimize_to_tray'] and self.tray.icon is not None:
            self.root.withdraw()
        else:
            self.root.overrideredirect(False)
            self.root.iconify()
            self.root.bind('<Map>', self._on_map_after_iconify)

    def _on_map_after_iconify(self, _event=None) -> None:
        self.root.unbind('<Map>')
        self.root.overrideredirect(True)

    def restore(self) -> None:
        self.root.deiconify()
        self.root.overrideredirect(True)
        self.root.lift()
        self.root.attributes('-topmost', True)
        self.root.after(200, lambda: self.root.attributes('-topmost', bool(self.config['always_on_top'])))
        self.root.focus_force()

    def toggle_topmost(self) -> None:
        """Pin-Nadel: anheften haelt das Fenster vorne, loesen schickt es hinter die anderen Fenster."""
        pinned = not self.config['always_on_top']
        self.config['always_on_top'] = pinned
        if pinned and self.config.get('main_desktop'):
            self.config['main_desktop'] = False   # vorne halten löst das Festpinnen am Desktop
            self._apply_main_desktop()
        self.root.attributes('-topmost', pinned)
        if pinned:
            self.root.lift()
        else:
            self.root.lower()
        pin = getattr(self.window, 'pin', None)
        if pin is not None:
            pin.set_pinned(pinned)
        self.save_config()

    def toggle_mini(self) -> None:
        from .ui.mini import MiniWindow
        if self.mini is not None:
            self.mini.destroy()
            self.mini = None
            self.config['mini_window'] = False
        else:
            self.mini = MiniWindow(self)
            self.config['mini_window'] = True
            if self.snapshot is not None and self.is_stale(self.display_index(self.snapshot)):
                self.mini.show_no_data()   # sonst bliebe bis zu neuen Werten der Ausgangstext stehen
        self.save_config()

    def toggle_main_desktop(self) -> None:
        """Hauptfenster am Desktop festpinnen: ganz hinten über dem Hintergrundbild, ohne Taskleisten-Eintrag,
        frei in der Größe und mit allen Infos. Nochmal wählen löst es wieder."""
        self.config['main_desktop'] = not self.config.get('main_desktop')
        if self.config['main_desktop'] and self.config.get('always_on_top'):
            self.toggle_topmost()   # vorne halten und hinten festpinnen schließen sich aus
        self.save_config()
        self._apply_main_desktop()

    def _apply_main_desktop(self) -> None:
        was_pinned = self._desktop_keeper is not None
        if was_pinned:
            self.root.after_cancel(self._desktop_keeper)
            self._desktop_keeper = None
        if self.config.get('main_desktop'):
            self.root.attributes('-topmost', False)
            self.root.update_idletasks()
            self._keep_main_behind()
        elif was_pinned:   # nur beim Lösen zurück in die Taskleiste, sonst flackert jedes Speichern
            pin_to_desktop(self.root, False)
            show_in_taskbar(self.root)

    def _keep_main_behind(self) -> None:
        # Solange ein eigenes Fenster (Einstellungen, Statistik, Assistent …) offen ist, nicht nach hinten
        # schieben: sonst verschwindet es mit hinter allen anderen Fenstern. Das Hauptfenster nimmt
        # Tastatureingaben an (kein NOACTIVATE), ein Klick holt es kurz nach vorn, der nächste Takt legt es zurück.
        if not self._own_dialog_open():
            pin_to_desktop(self.root, True, no_activate=False)
        self._desktop_keeper = self.root.after(2000, self._keep_main_behind)

    def _own_dialog_open(self) -> bool:
        skip = {self.mini, getattr(self, 'taskbar', None)}
        for child in self.root.winfo_children():
            if isinstance(child, tk.Toplevel) and child not in skip:
                try:
                    if child.winfo_viewable():
                        return True
                except tk.TclError:
                    continue
        return False

    def toggle_desktop_widget(self) -> None:
        """Mini-Fenster als Desktop-Widget: ein, oder wieder aus, wenn es schon als Widget laeuft."""
        if self.mini is not None and self.config.get('mini_desktop'):
            self.toggle_mini()
            return
        self.config['mini_desktop'] = True
        if self.mini is None:
            self.toggle_mini()
        else:
            self.mini.apply_mode()
            self.save_config()

    def on_close_button(self) -> None:
        if self.config['close_to_tray'] and self.tray.icon is not None:
            self.root.withdraw()
        else:
            self.quit()

    def quit(self) -> None:
        if self.exiting:
            return
        self.exiting = True
        try:
            self.remember_geometry()
        except tk.TclError:
            pass
        try:
            self.root.withdraw()   # Fenster sofort weg, waehrend eine aktive Bremse noch geloest wird
        except tk.TclError:
            pass
        # Einschalten und Loesen koennen je bis zum HTTP-Timeout dauern. Laenger warten wir nicht: Was dann noch
        # aktiv ist, merkt sich die Konfiguration, und der naechste Start loest es (brake_off).
        # Was dann noch aktiv ist, steht in der Marke der Bremse; der naechste Start loest es (brake_off).
        self.stop_monitoring(wait=13.0)
        if self.pinger is not None:
            self.pinger.stop()
        self.stop_exporters()
        if self.history is not None:
            self.history.close()
        self.tray.stop()
        self.root.after(50, self.root.destroy)


