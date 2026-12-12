"""Steuerung der Anwendung: verbindet Abfrage, Verlauf, Alarme, Theme und Fenster."""
from __future__ import annotations

import copy
import dataclasses
import json
import logging
import threading
import sys
import time
import webbrowser
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any

from unifi_core import CertificateMismatch, Snapshot, UdmClient
from unifi_core.client import redact, short_fp

from . import APP_NAME, AUTHOR, PUBLISHER, WEBSITE, LICENSE_LINE, REPO, __version__, config as cfg, paths, updates
from .alerts import AlertEngine, Notification, send_webhook
from .history import History, open_history
from .quality import Pinger, bufferbloat_grade, summarize
from .shaping import BAD_GRADES, baseline, diagnose
from unifi_core.plaintext import PlaintextWatcher, names_missing, plaintext_usage
from .extras import DeviceWatcher, IpWatcher, call_light, failover_gap
from . import winapi
from .i18n import _, set_language
from .monitor import Monitor, StateTracker
from .theme import Theme, ThemeLibrary
from .ui.chart import Point
from .ui.main_window import MainWindow
from .ui.widgets import format_bytes, format_rate, resolve_font, set_default_units
from .winapi import repair_autostart, set_autostart, show_in_taskbar, style_title_bar, windows_prefers_dark

log = logging.getLogger('wanmon')
LIVE_SECONDS = 330


def make_client(entry: dict[str, Any], on_new_fingerprint=None) -> UdmClient:
    """Client fuer einen Router-Eintrag (Hauptrouter oder Eintrag aus ``routers``)."""
    use_key = entry.get('auth_mode') == 'api_key'
    return UdmClient(entry.get('host', ''), '' if use_key else entry.get('username', ''), '' if use_key else entry.get('password', ''),
                     entry.get('site') or 'default', entry.get('tls_mode', 'pin'), entry.get('tls_fingerprint', ''),
                     on_new_fingerprint=on_new_fingerprint, api_key=entry.get('api_key', '') if use_key else '')


class App:
    def __init__(self, root: tk.Tk, demo: bool = False, start_minimized: bool = False) -> None:
        self.root = root
        self.demo = demo
        self.config = cfg.load()
        set_language(self.config['language'])
        set_default_units(self.config['units'])
        self.themes = ThemeLibrary(paths.themes_dir())
        self.theme: Theme = copy.deepcopy(self._configured_theme())
        self.history: History | None = None
        if self.config['history_enabled']:
            try:
                self.history = open_history(paths.history_path() if not demo else ':memory:', self.config['history_days'])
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
        self.monitors: dict[int, Monitor] = {}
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
        root.geometry(f"{self.config['window_width']}x{self.config['window_height']}+{self.config['window_x']}+{self.config['window_y']}")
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
        root.after(50, lambda: show_in_taskbar(root))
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
        if self.config['check_updates'] and not demo:
            threading.Thread(target=self._check_updates, daemon=True).start()
        if self.config['taskbar_widget']:
            root.after(500, self.toggle_taskbar)
        self.start_quality()
        self.start_exporters()
        root.after(5000, self._tick_fast)
        root.after(20000, self._tick_slow)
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

    # --- Abfrage -----------------------------------------------------------------------------
    def _client_factory(self):
        if self.demo:
            from .demo import DemoClient
            return DemoClient()

        def remember(fingerprint: str) -> None:
            self.root.after(0, self._store_fingerprint, fingerprint)

        return make_client(self.config, remember)

    def _store_fingerprint(self, fingerprint: str) -> None:
        self.config['tls_fingerprint'] = fingerprint
        self.save_config()
        log.info('Zertifikat der UDM gemerkt: %s', short_fp(fingerprint))

    def _router_factory(self, rid: int):
        entry = cfg.router_entry(self.config, rid) or {}

        def remember(fingerprint: str) -> None:
            def store() -> None:
                target = cfg.router_entry(self.config, rid)
                if target is not None:
                    target['tls_fingerprint'] = fingerprint
                    self.save_config()
            self.root.after(0, store)

        return lambda: make_client(entry, remember)

    def start_monitoring(self) -> None:
        self.stop_monitoring()
        self.alerts = AlertEngine(self.config, self._names())
        self.trackers = {}
        self.router_snaps = {}
        self.standby_live = {}
        interval = float(self.config['poll_seconds'])
        realtime = bool(self.config['realtime']) and not self.demo
        if self.has_credentials() or self.demo:
            self.monitors[0] = Monitor(self._client_factory, interval, realtime, router=0)
        for index in self._extra_routers():
            self.monitors[index] = Monitor(self._router_factory(index), max(interval, 3.0), realtime, router=index)
        for monitor in self.monitors.values():
            self._configure_clients(monitor)
        for monitor in self.monitors.values():
            monitor.start()
        main = self.monitors.get(0)
        if main is not None:
            main.brake_rule = self.config['brake_rule'] if self.config['brake_enabled'] and not self.demo else ''
            if self.config['brake_active'] and not self.demo:
                main.request('brake_off')   # letzte Sitzung endete mit aktiver Bremse: sofort loesen
        if self.monitors:
            self.window.set_status(_('Verbinde …'), 'muted')
        else:
            self.window.set_status(_('Nicht verbunden. Bitte Router und Zugangsdaten eintragen.'), 'warning')

    def stop_monitoring(self) -> None:
        for monitor in self.monitors.values():
            monitor.stop()
        self.monitors = {}

    def _drain(self) -> None:
        if self.exiting:
            return
        for router, monitor in list(self.monitors.items()):
            try:
                while not monitor.results.empty():
                    kind, payload = monitor.results.get_nowait()
                    if self.monitors.get(router) is not monitor:
                        break
                    if kind == 'snapshot':
                        self._on_router_snapshot(router, payload)
                    elif router == 0 and kind in ('brake', 'brake_error'):
                        self._on_brake(kind, payload)
                    elif router == 0 or kind in ('error', 'certificate', 'auth'):
                        handler = getattr(self, f'_on_{kind}', None)
                        if handler:
                            handler(payload) if router == 0 else self._on_router_problem(router, kind, payload)
            except Exception:
                log.exception('Fehler beim Verarbeiten der Messwerte')
        if time.time() - self.last_series_refresh > (10 if self.config['chart_range'] != '5m' else 60):
            self.refresh_series()
        self.root.after(200, self._drain)

    def _on_router_snapshot(self, router: int, snapshot: Snapshot) -> None:
        """Fuehrt die Werte aller Router zusammen. WANs weiterer Router bekommen Nummern ab 101, 201, ..."""
        if router:
            snapshot = Snapshot(snapshot.timestamp, [dataclasses.replace(r, index=router * cfg.ROUTER_OFFSET + r.index)
                                                     for r in snapshot.readings], snapshot.gateway)
        else:
            self.integration_only = any(r.source == 'integration' for r in snapshot.readings)
        tracker = self.trackers.setdefault(router, StateTracker())
        changes = tracker.update(snapshot)
        if cfg.router_is_standby(self.config, router):
            self._check_standby(router, snapshot)
        self._check_ip(snapshot)
        self._record_changes(changes)
        for note in self.alerts.from_changes(changes):
            self._notify(note)
        self.router_snaps[router] = snapshot
        self.router_seen[router] = time.time()
        main = self.router_snaps.get(0)
        # Werte eines Routers, der seit einer Weile nichts geliefert hat, nicht als aktuell weiterreichen:
        # sonst wuerden Anzeige, Tray und Alarme alte Zahlen unter einem frischen Zeitstempel bewerten.
        # Die Leitungen bleiben sichtbar, aber ohne Messwerte, Zustand unbekannt und nicht aktiv.
        now, limit = time.time(), self._stale_limit()
        readings = []
        for key in sorted(self.router_snaps):
            stale = key != router and now - self.router_seen.get(key, 0.0) > limit
            for r in self.router_snaps[key].readings:
                readings.append(dataclasses.replace(r, down_bps=0.0, up_bps=0.0, latency_ms=None, online=None, active=False)
                                if stale else r)
        merged = Snapshot(snapshot.timestamp, readings, main.gateway if main else snapshot.gateway)
        self._on_snapshot(merged, fresh=snapshot)

    def _router_label(self, router: int) -> str:
        return cfg.router_label(self.config, router)

    def _check_standby(self, router: int, snapshot: Snapshot) -> None:
        """Ein Ausfall-Router leitet normalerweise nichts. Fuehrt eine seiner Leitungen Verkehr, hat er uebernommen."""
        carrying = any(r.active and r.online and (r.down_bps or 0) > 50_000 for r in snapshot.readings)
        before = self.standby_live.get(router)
        self.standby_live[router] = carrying
        if before is None or before == carrying or not self.config.get('notify_failover', True):
            return
        label = self._router_label(router)
        if carrying:
            self._notify(Notification(f'standby:{router}', _('{r} hat übernommen').format(r=label),
                                      _('Der Ausfall-Router leitet jetzt den Verkehr.'), router * cfg.ROUTER_OFFSET + 1, 'warning'), force=True)
        else:
            self._notify(Notification(f'standby:{router}', _('{r} wieder in Bereitschaft').format(r=label),
                                      _('Der Hauptrouter leitet den Verkehr wieder.'), router * cfg.ROUTER_OFFSET + 1, 'info'), force=True)

    def _on_router_problem(self, router: int, kind: str, payload) -> None:
        label = self._router_label(router)
        if kind == 'error':
            changes = self.trackers.setdefault(router, StateTracker()).failed(time.time())
            self._record_changes(changes)
            self.status(_('{r}: Verbindung unterbrochen').format(r=label), 'warning')
        elif kind == 'certificate':
            self._push_offline(router)
            self.status(_('{r}: Zertifikat hat sich geändert, bitte in den Einstellungen prüfen.').format(r=label), 'error', hold=30)
            accept = messagebox.askyesno(
                APP_NAME,
                _('Das Zertifikat von {r} ist nicht mehr dasselbe wie beim ersten Verbinden.\n\n'
                  'Bekannt: {old}\nJetzt: {new}\n\nDas passiert nach einem Firmware-Update oder einem neuen Zertifikat. '
                  'Es kann aber auch ein Angriff im Netz sein.\n\nNeues Zertifikat vertrauen?').format(
                    r=label, old=short_fp(payload.expected), new=short_fp(payload.actual)), parent=self.root)
            target = cfg.router_entry(self.config, router)
            if accept and target is not None:
                target['tls_fingerprint'] = payload.actual
                self.save_config()
                self.start_monitoring()
        else:
            self._push_offline(router)
            self.status(f'{label}: {payload}', 'error', hold=15)

    def _on_snapshot(self, snapshot: Snapshot, fresh: Snapshot | None = None) -> None:
        fresh = fresh or snapshot
        self.snapshot = snapshot
        wans = [r.index for r in snapshot.readings]
        if wans != self.known_wans:
            self.known_wans = wans
            self.window.build(self._visible_wans())
        for reading in fresh.readings:
            buffer = self.live.setdefault(reading.index, deque())
            buffer.append((fresh.timestamp, reading.down_bps, reading.up_bps, reading.latency_ms))
            while buffer and buffer[0][0] < fresh.timestamp - LIVE_SECONDS:
                buffer.popleft()
        if self.history is not None:
            self.history.add(fresh)
        for note in self.alerts.from_snapshot(snapshot):
            self._notify(note)
        if self.speedtest_started and fresh is not None:
            tested = fresh.get(fresh.active_index or 1)
            if tested is not None and fresh.timestamp >= self.speedtest_started:
                load = self.speedtest_load
                load['wan_down'] = max(load.get('wan_down', 0.0), tested.down_bps)
                load['wan_up'] = max(load.get('wan_up', 0.0), tested.up_bps)
        self.window.update_snapshot(snapshot)
        if self.config['chart_range'] == '5m':
            self.refresh_series(live_only=True)
        active = snapshot.get(self.display_index(snapshot))
        status = _('Verbunden mit {g}').format(g=snapshot.gateway) if snapshot.gateway else _('Verbunden')
        if self.demo:
            status = _('Demo-Modus: Beispieldaten, kein Router verbunden')
        self.status(f"{status}  ·  {time.strftime('%H:%M:%S')}", 'muted')
        if active is not None:
            units = self.config['units']
            tip = f'{self.wan_label(active.index)}  ↓ {format_rate(active.down_bps, units)}  ↑ {format_rate(active.up_bps, units)}'
            if not self.is_stale(active.index):
                self.tray.update(active.down_bps, active.up_bps, tip)
                self._shown_no_data = False   # Tray zeigt wieder echte Werte; "keine Daten" darf erneut erscheinen
        shown_stale = active is None or self.is_stale(active.index)
        if self.taskbar is not None:
            if shown_stale:
                self.taskbar.update_values(None, None)
            else:
                self.taskbar.update_values(active.down_bps, active.up_bps)
        mqtt = self.exporters.get('mqtt')
        if mqtt is not None:
            mqtt.publish(self.export_state())
        if self.mini is not None:
            if shown_stale:
                self.mini.show_no_data()
            else:
                index = self.display_index(snapshot)
                buffer = list(self.live.get(index, []))
                self.mini.update_values(snapshot, [p for p in buffer if p[0] >= snapshot.timestamp - 120], 120, snapshot.timestamp)

    def _record_changes(self, changes) -> None:
        if self.history is None:
            return
        for change in changes:
            if change.kind in ('offline', 'unreachable'):
                self.open_events[(change.wan, change.kind)] = self.history.open_event(change.wan, change.kind, change.timestamp)
            elif change.kind == 'recovered':
                event_id = self.open_events.pop((change.wan, 'offline'), None)
                if event_id:
                    self.history.close_event(event_id, change.timestamp)
            elif change.kind == 'reachable':
                event_id = self.open_events.pop((0, 'unreachable'), None)
                if event_id:
                    self.history.close_event(event_id, change.timestamp)
            elif change.kind == 'failover':
                event_id = self.history.open_event(change.wan, 'failover', change.timestamp, change.detail, end=change.timestamp)
                if self.config['failover_measure'] and self.pinger is not None:
                    self.root.after(60000, lambda c=change, e=event_id: self._measure_failover(c, e))

    def _on_brake(self, kind: str, payload) -> None:
        if kind == 'brake':
            self.config['brake_active'] = bool(payload)
            self.save_config()
            if payload:
                self.status(_('Speedtest-Bremse aktiv: andere Geräte sind kurz gedrosselt.'), 'warning', hold=30)
        else:
            self.status(_('Speedtest-Bremse: {e}').format(e=payload), 'warning', hold=20)

    def current_load(self) -> float:
        """Verkehr der aktiven Leitung gerade jetzt (bit/s, beide Richtungen)."""
        if self.snapshot is None:
            return 0.0
        active = self.snapshot.get(self.snapshot.active_index or 1)
        return (active.down_bps + active.up_bps) if active else 0.0

    def line_busy(self, share: float) -> bool:
        """Ist mehr als ``share`` des Tarifs (oder ohne Tarif: 5 Mbit/s je 5 %) auf der Leitung los?"""
        wan = (self.snapshot.active_index if self.snapshot else None) or 1
        plan = cfg.plan_for(self.config, wan, 'down') or 100e6
        return self.current_load() > plan * share

    def _configure_clients(self, monitor) -> None:
        devices = bool(self.config['notify_new_devices'])
        plaintext = bool(self.config['plaintext_warn'])
        monitor.want_clients = (bool(self.config['top_clients']) or devices or plaintext) and monitor.router == 0
        monitor.want_plaintext = plaintext and monitor.router == 0
        monitor.clients_limit = 500 if devices or plaintext else 6
        if not plaintext:
            self.plaintext_watch.active.clear()

    def _on_plaintext(self, payload) -> None:
        self.plaintext_watch.threshold = float(self.config['plaintext_min_mb']) * 1e6
        self.plaintext_watch.update(plaintext_usage(payload), time.time())
        if names_missing(payload) and not getattr(self, 'plaintext_hint_shown', False):
            self.plaintext_hint_shown = True
            log.warning('DPI liefert nur Nummern ohne Namen, Klartext-Warnung kann nichts erkennen')
            self.status(_('Offenes Schloss: Der Router nennt keine App-Namen. Bitte Diagnose exportieren und melden.'), 'warning', hold=20)
        top = getattr(self.window, 'top', None)
        if top is not None:
            top.draw()
        self.window.update_plaintext()

    def plaintext_finding(self, mac: str):
        if not mac or not self.config['plaintext_warn']:
            return None
        return self.plaintext_watch.active.get(mac.lower())

    def plaintext_lines(self) -> list[str]:
        if not self.config['plaintext_warn']:
            return []
        lines = []
        for mac, finding in sorted(self.plaintext_watch.active.items(), key=lambda kv: -kv[1].amount):
            name = self.client_names.get(mac, mac)
            lines.append(_('{device}: {amount} über {protocol} in den letzten Minuten').format(
                device=name, amount=format_bytes(finding.amount), protocol=finding.protocol))
        return lines[:5]

    def _check_ip(self, snapshot: Snapshot) -> None:
        for wan, old, new in self.ip_watcher.update(snapshot.readings):
            if self.history is not None:
                self.history.open_event(wan, 'ipchange', snapshot.timestamp, f'{old} → {new}', end=snapshot.timestamp)
            if self.config['notify_ip_change']:
                self._notify(Notification(f'ip:{wan}', _('Neue IP-Adresse auf {n}').format(n=self.wan_label(wan)),
                                          _('{old} → {new}. Der Anbieter hat neu verbunden (Zwangstrennung).').format(old=old, new=new),
                                          wan, 'info'), force=True)

    def _on_clients(self, clients: list[dict[str, Any]]) -> None:
        now = time.time()
        if self.history is not None and self.clients_seen and now - self.clients_seen < 60:
            dt = now - self.clients_seen
            self.history.add_consumers(now, {c['name']: (c['down_bps'] + c['up_bps']) / 8 * dt for c in clients[:20]})
        self.clients_seen = now
        if self.config['notify_new_devices'] and len(clients) > 6:
            fresh = self.device_watcher.update(clients)
            self.config['known_devices'] = sorted(self.device_watcher.known)
            if fresh:
                self.save_config()
            for client in fresh[:3]:
                self._notify(Notification(f"dev:{client.get('mac')}", _('Neues Gerät im Netz'),
                                          f"{client['name']} · {client.get('ip') or '?'} · {client.get('mac')}", 0, 'info'), force=True)
                if self.history is not None:
                    self.history.open_event(0, 'newdevice', now, f"{client['name']} {client.get('ip') or ''} {client.get('mac')}", end=now)
        for client in clients:
            if client.get('mac'):
                self.client_names[str(client['mac']).lower()] = client['name']
        clients = clients[:6]
        self.clients = clients
        if self.speedtest_started:
            # Geraete-Verkehr zaehlt den Speedtest der UDM nicht mit: alles hier ist fremde Last
            others = sum(c['down_bps'] for c in clients)
            self.speedtest_load['others'] = max(self.speedtest_load.get('others', 0.0), others)
            for c in clients:
                self.speedtest_others[c['name']] = max(self.speedtest_others.get(c['name'], 0.0), c['down_bps'] + c['up_bps'])
        top = getattr(self.window, 'top', None)
        if top is not None:
            top.set_clients(clients, top.reference_bps())

    def _on_error(self, payload) -> None:
        errors, message = payload
        changes = self.trackers.setdefault(0, StateTracker()).failed(time.time())
        self._record_changes(changes)
        for note in self.alerts.from_changes(changes):
            self._notify(note)
        mqtt = self.exporters.get('mqtt')
        if mqtt is not None and errors >= 3:
            mqtt.publish(self.export_state())
        level = 'error' if errors >= 3 else 'warning'
        self.window.set_status(_('Verbindung unterbrochen, neuer Versuch ({n}) …').format(n=errors) + f'  {message[:90]}', level)

    def _push_offline(self, router: int = 0) -> None:
        """Sofort an MQTT melden, dass die Werte dieses Routers nicht mehr aktuell sind (Anmeldefehler, gestoppte Verbindung)."""
        self.router_seen.pop(router, None)
        mqtt = self.exporters.get('mqtt')
        if mqtt is not None and self.snapshot is not None:
            mqtt.publish(self.export_state(), force=True)

    def _export_tick(self) -> None:
        """Alle 15 s den Zustand an MQTT geben, auch ohne neue Messwerte, damit veraltete Werte als offline ankommen."""
        mqtt = self.exporters.get('mqtt')
        if mqtt is not None and self.snapshot is not None:
            mqtt.publish(self.export_state())
        self.root.after(15000, self._export_tick)

    def _on_auth(self, message: str) -> None:
        self.window.set_status(message, 'error')
        self._push_offline()

    def _on_certificate(self, exc: CertificateMismatch) -> None:
        self.window.set_status(_('Zertifikat der UDM hat sich geändert. Verbindung gestoppt.'), 'error')
        self._push_offline()
        accept = messagebox.askyesno(
            APP_NAME,
            _('Das Zertifikat der UDM ist nicht mehr dasselbe wie beim ersten Verbinden.\n\n'
              'Bekannt: {old}\nJetzt: {new}\n\nDas passiert nach einem Firmware-Update oder einem neuen Zertifikat. '
              'Es kann aber auch ein Angriff im Netz sein.\n\nNeues Zertifikat vertrauen?').format(
                old=short_fp(exc.expected), new=short_fp(exc.actual)), parent=self.root)
        if accept:
            self.config['tls_fingerprint'] = exc.actual
            self.save_config()
            self.start_monitoring()

    def _on_speedtest(self, status: dict[str, Any]) -> None:
        self.speedtest = status
        if status.get('running'):
            self.status(_('Speedtest läuft …'), 'warning', hold=60)
            return
        down, up = status.get('down_mbps'), status.get('up_mbps')
        if down is None:
            self.status(_('Speedtest: kein Ergebnis von der UDM.'), 'warning', hold=20)
            return
        text = _('Speedtest: ↓ {d} Mbit/s  ↑ {u} Mbit/s').format(d=f'{float(down):.0f}', u=f'{float(up or 0):.0f}')
        result: dict[str, Any] = {'down': down, 'up': up, 'latency': status.get('latency_ms')}
        if self.pinger is not None and self.speedtest_started:
            start = self.speedtest_started
            idle = [r for ts, r in list(self.pinger.samples) if start - 30 <= ts < start]
            loaded = self.pinger.since(start + 3)
            grade, bloat = bufferbloat_grade(summarize(idle).rtt_ms, summarize(loaded).rtt_ms)
            if bloat is not None:
                result.update(grade=grade, bloat_ms=round(bloat, 1))
                text += '  ·  ' + _('Bufferbloat {g} (+{b} ms)').format(g=grade, b=f'{bloat:.0f}')
        # Bereinigter Speedtest: die Spitze am WAN-Anschluss enthaelt Test plus fremden Verkehr = Kapazitaet der Leitung
        load = self.speedtest_load
        line_down = max(float(down), load.get('wan_down', 0.0) / 1e6)
        line_up = max(float(up or 0), load.get('wan_up', 0.0) / 1e6)
        # fremder Verkehr: Differenz am WAN-Anschluss; nur ohne WAN-Werte die Summe der Geraete
        foreign = (line_down - float(down)) if load.get('wan_down') else load.get('others', 0.0) / 1e6
        if foreign >= max(5.0, 0.05 * float(down)):
            top = sorted(self.speedtest_others.items(), key=lambda kv: kv[1], reverse=True)
            names = [name for name, bps in top[:3] if bps > 5e6]
            line_down = max(line_down, float(down) + foreign)
            result.update(busy=True, other_mbps=round(foreign, 1), line_down=round(line_down, 1),
                          line_up=round(line_up, 1), others=names)
            text += '  ·  ' + _('Leitung gesamt ↓ {d} Mbit/s, davon {o} Mbit/s durch andere Geräte').format(
                d=f'{line_down:.0f}', o=f'{foreign:.0f}')
        self.speedtest_started = 0.0
        self.status(text, 'ok', hold=60)
        if result.get('grade') in BAD_GRADES:
            self._notify(Notification('bloat', _('Bufferbloat {g}').format(g=result['grade']),
                                      _('Der Ping steigt unter Last stark. Der Ratgeber im Menü zeigt, wie Smart Queues helfen.'), 0),
                         force=True)
        advisor = getattr(self, 'advisor_window', None)
        if advisor is not None and advisor.winfo_exists():
            self.root.after(500, advisor.refresh)
        if self.history is not None:
            now = time.time()
            self.history.open_event(self.snapshot.active_index or 1 if self.snapshot else 1, 'speedtest', now,
                                    json.dumps(result), end=now)
        self._notify(Notification('speedtest', _('Speedtest fertig'), text.split(': ', 1)[-1], 0, 'info'), force=True)

    def _notify(self, note: Notification, force: bool = False) -> None:
        log.info('Hinweis: %s – %s', note.title, note.message)
        if self.history is not None and note.key.startswith(('low:', 'lat:')):
            self.history.open_event(note.wan, 'alert', time.time(), f'{note.title}: {note.message}', end=time.time())
        self.tray.notify(note.title, note.message)
        url = self.config.get('webhook_url', '')
        if url and not self.demo:
            send_webhook(url, note)

    def refresh_series(self, force: bool = False, live_only: bool = False) -> None:
        key = self.config['chart_range']
        span, step = cfg.RANGES[key]
        now = time.time()
        series: dict[int, list[Point]] = {}
        if key == '5m' or self.history is None:
            for wan, buffer in self.live.items():
                series[wan] = [p for p in buffer if p[0] >= now - span]
        elif live_only:
            return
        else:
            self.history.commit()
            for wan in self.window.cards:
                series[wan] = self.history.series(wan, now - span, step)
        self.window.update_series(series, span, now)
        self.last_series_refresh = now

    def set_range(self, key: str) -> None:
        if key != '5m' and self.history is None:
            self.status(_('Längere Zeiträume brauchen den gespeicherten Verlauf (Einstellungen → Verlauf).'), 'warning', hold=8)
            return
        self.config['chart_range'] = key
        self.save_config()
        self.window._mark_range()
        self.refresh_series(force=True)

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
        self.stop_monitoring()
        if self.pinger is not None:
            self.pinger.stop()
        self.stop_exporters()
        if self.history is not None:
            self.history.close()
        self.tray.stop()
        self.root.after(50, self.root.destroy)

    # --- Dialoge -----------------------------------------------------------------------------
    def open_settings(self, page: str = 'connection') -> None:
        from .ui.settings import SettingsWindow
        if self.settings_window is not None and self.settings_window.winfo_exists():
            self.settings_window.show_page(page)
            self.settings_window.lift()
            return
        self.restore()
        self.settings_window = SettingsWindow(self, page)

    def open_theme_editor(self) -> None:
        from .ui.theme_editor import ThemeEditor
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.lift()
            return
        self.restore()
        self.editor_window = ThemeEditor(self)

    def open_stats(self) -> None:
        from .ui.stats import StatsWindow
        if self.history is None:
            messagebox.showinfo(APP_NAME, _('Die Statistik braucht den gespeicherten Verlauf. Bitte unter Einstellungen → Verlauf einschalten.'),
                                parent=self.root)
            return
        if self.stats_window is not None and self.stats_window.winfo_exists():
            self.stats_window.lift()
            return
        self.restore()
        self.stats_window = StatsWindow(self)

    def start_speedtest(self, ask: bool = True) -> None:
        if self.monitor is None or self.speedtest_started:
            return
        if ask and self.line_busy(0.10):
            others = ', '.join(c['name'] for c in self.clients[:3] if c['down_bps'] + c['up_bps'] > 5e6)
            text = _('Gerade laufen {m} Mbit/s über die Leitung{w}. Der Speedtest misst trotzdem richtig: '
                     'Die App rechnet den fremden Verkehr heraus und zeigt die Kapazität der ganzen Leitung.\n\nJetzt testen?').format(
                m=f'{self.current_load() / 1e6:.0f}', w=f' ({others})' if others else '')
            if not messagebox.askyesno(APP_NAME, text, parent=self.root):
                return
        self.monitor.request('speedtest')
        self.speedtest_started = time.time()
        self.speedtest_load = {'before': self.current_load(), 'others': 0.0, 'wan_down': 0.0, 'wan_up': 0.0}
        self.speedtest_others: dict[str, float] = {}
        self.status(_('Speedtest wird gestartet …'), 'warning', hold=60)

    def apply_settings(self, new_config: dict[str, Any], reconnect: bool) -> None:
        language_changed = new_config.get('language') != self.config.get('language')
        old_ids = set(cfg.router_ids(self.config))
        cfg.ensure_router_ids(new_config)
        # Einstellungen der Leitungen entfernter Router nicht an einen spaeteren Router vererben
        cfg.prune_router_wans(new_config, old_ids - set(cfg.router_ids(new_config)))
        self.config = new_config
        set_language(self.config['language'])
        set_default_units(self.config['units'])
        self.save_config()
        set_autostart(bool(self.config['autostart']))
        self.root.attributes('-topmost', bool(self.config['always_on_top']))
        if self.history is None and self.config['history_enabled']:
            try:
                self.history = open_history(paths.history_path(), self.config['history_days'])
            except Exception as exc:
                log.warning('Verlauf nicht verfuegbar: %s', exc)
        elif self.history is not None and not self.config['history_enabled']:
            if self.stats_window is not None:
                try:
                    if self.stats_window.winfo_exists():
                        self.stats_window.destroy()
                except tk.TclError:
                    pass
                self.stats_window = None
            now = time.time()
            for event_id in list(self.open_events.values()):
                try:
                    self.history.close_event(event_id, now)
                except Exception:
                    pass
            self.open_events.clear()
            try:
                self.history.close()
            except Exception:
                pass
            self.history = None
        elif self.history is not None:
            self.history.days = self.config['history_days']
        self.alerts.config = self.config
        self.alerts.names = self._names()
        self.apply_theme(self._configured_theme())
        if language_changed:
            self.tray.stop()
            self.tray.start()
        self.start_quality()
        self.start_exporters()
        if reconnect:
            self.start_monitoring()
        for monitor in self.monitors.values():
            self._configure_clients(monitor)

    def save_diagnosis(self) -> None:
        target = filedialog.asksaveasfilename(parent=self.root, defaultextension='.json', initialfile='udm-diagnose.json',
                                              filetypes=[('JSON', '*.json')])
        if not target:
            return

        def run() -> None:
            info: dict[str, Any] = {'version': __version__, 'time': time.strftime('%Y-%m-%d %H:%M:%S'),
                                    'note': 'Enthält Rohdaten der UDM inklusive IP-Adressen deines Netzes.'}
            try:
                client = self._client_factory()
                info['raw'] = client.raw()
                snapshot = client.snapshot()
                info["parsed"] = [dataclasses.asdict(r) for r in snapshot.readings]
                client.logout()
            except Exception as exc:
                info['error'] = str(exc)
            info = redact(info, cfg.known_secrets(self.config))   # auch Geheimnisse, die nur im Fehlertext stehen
            try:
                Path(target).write_text(json.dumps(info, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
            except OSError as exc:   # Platte voll, keine Rechte, Ordner weg
                log.warning('Diagnose nicht gespeichert: %s', exc)
                text = _('Diagnose nicht gespeichert: {e}').format(e=exc)
                self.root.after(0, lambda: self.status(text, 'error', hold=20))
                return
            self.root.after(0, lambda: self.status(_('Diagnose gespeichert: {p}').format(p=target), 'ok', hold=15))

        threading.Thread(target=run, daemon=True).start()

    def show_about(self) -> None:
        messagebox.showinfo(APP_NAME, f'{APP_NAME} {__version__}\n{PUBLISHER} · {WEBSITE}\n{_("Autor")}: {AUTHOR}\n{LICENSE_LINE}\n\n'
                            f'https://github.com/{REPO}\n\n{_("Bruderprojekt")}: NightmareCatcher\nhttps://github.com/maxxxxter/NightmareCatcher',
                            parent=self.root)

    def _check_updates(self) -> None:
        try:
            release = updates.latest()
        except Exception as exc:
            log.info('Update-Pruefung nicht moeglich: %s', exc)
            return
        if release and release.version != self.config.get('skipped_version'):
            self.root.after(2000, lambda: self._offer_update(release))

    def check_updates_now(self, done) -> None:
        """Manuelle Update-Suche (Einstellungen). done(Zustand, Text) laeuft im UI-Thread;
        Zustand ist 'new', 'none' oder 'error'. Eine uebersprungene Version wird hier trotzdem angeboten."""
        def run() -> None:
            try:
                release = updates.latest()
            except Exception as exc:
                log.info('Update-Pruefung nicht moeglich: %s', exc)
                text = _('GitHub nicht erreichbar: {e}').format(e=exc)  # exc gilt nur im except-Block
                self.root.after(0, lambda: done('error', text))
                return
            if release is None:
                self.root.after(0, lambda: done('none', _('Du hast die neueste Version ({v}).').format(v=__version__)))
                return

            def offer() -> None:
                self._offer_update(release)
                done('new', _('Neue Version {v} verfügbar.').format(v=release.version))
            self.root.after(0, offer)

        threading.Thread(target=run, daemon=True).start()

    def _offer_update(self, release) -> None:
        self.pending_release = release
        if not updates.can_self_update() or not release.exe_url:
            self.status(_('Neue Version {v} verfügbar: {u}').format(v=release.version, u=release.url), 'accent', hold=30)
            return
        self.status(_('Neue Version {v} verfügbar. Menü › Jetzt aktualisieren').format(v=release.version), 'accent', hold=60)

    def install_update(self) -> None:
        release = getattr(self, 'pending_release', None)
        if release is None:
            return
        if not updates.can_self_update() or not release.exe_url:
            webbrowser.open(release.url)
            return
        if not messagebox.askyesno(APP_NAME, _('Version {v} herunterladen, prüfen und die App danach neu starten?').format(
                v=release.version), parent=self.root):
            return

        def run() -> None:
            try:
                path = updates.download(release, Path(sys.executable).parent, progress=lambda f: self.root.after(
                    0, lambda: self.status(_('Update wird geladen … {p} %').format(p=f'{f * 100:.0f}'), 'muted')))
            except Exception as exc:
                log.warning('Update fehlgeschlagen: %s', exc)
                text = _('Update fehlgeschlagen: {e}').format(e=exc)  # exc gilt nur im except-Block
                self.root.after(0, lambda: self.status(text, 'error', hold=30))
                return
            def finish() -> None:
                updates.apply_on_exit(path)
                self.quit()
            self.root.after(0, finish)
        threading.Thread(target=run, daemon=True).start()

    # --- Leitungsqualitaet, Volumen, Zeitplan ----------------------------------------------------
    def start_quality(self) -> None:
        enabled = bool(self.config['quality_enabled'])
        target = self.config['quality_target'] or '1.1.1.1'
        if self.pinger is not None and (not enabled or self.pinger.target != target):
            self.pinger.stop()
            self.pinger = None
        if enabled and self.pinger is None:
            self.pinger = Pinger(target)
            if self.demo:
                from .demo import demo_ping
                self.pinger._probe = demo_ping
            self.pinger.start()

    def _measure_failover(self, change, event_id: int) -> None:
        if self.pinger is None:
            return
        gap = failover_gap(list(self.pinger.samples), change.timestamp)
        if gap is None:
            return
        text = _('{s} s ohne Internet').format(s=f'{gap:.0f}')
        if self.history is not None:
            self.history.set_detail(event_id, f'{change.detail} {text}')
        self._notify(Notification('failover-gap', _('Umschaltung auf {n}').format(n=self.wan_label(change.wan)),
                                  _('Die Umschaltung hat {s} s gedauert.').format(s=f'{gap:.0f}'), change.wan, 'info'), force=True)

    def quality_text(self) -> tuple[str, str]:
        if self.pinger is None:
            return '', 'muted'
        q = self.pinger.quality()
        if q.samples < 5:
            return _('Messe Qualität …'), 'muted'
        jitter = '--' if q.jitter_ms is None else f'{q.jitter_ms:.0f}'
        level = 'error' if q.loss_pct >= 5 else 'warning' if q.loss_pct >= 1 or (q.jitter_ms or 0) >= 30 else 'muted'
        text = _('Jitter {j} ms · Verlust {l} %').format(j=jitter, l=f'{q.loss_pct:.0f}')
        if self.config['call_light']:
            light, light_level = call_light(q)
            if light:
                text, level = f'{light} · {text}', light_level if level == 'muted' or light_level == 'error' else level
        return text, level

    def _tick_fast(self) -> None:
        """Alle 5 Sekunden: Zusatzzeile der Karten (Qualitaet, Monatsvolumen)."""
        if self.exiting:
            return
        try:
            if self.snapshot is not None:
                # Auch wenn gar kein Router mehr meldet, sollen die Karten veraltete Werte als "keine Daten" zeigen.
                self.window.update_snapshot(self.snapshot)
                shown = self.display_index(self.snapshot)
                if self.is_stale(shown):
                    # Kein Router meldet mehr: kleine Anzeigen nicht mit der letzten Rate stehen lassen (nur einmal zeichnen)
                    if not self._shown_no_data:
                        self._shown_no_data = True
                        self.tray.update(0.0, 0.0, f"{self.wan_label(shown)}  ·  {_('keine Daten')}")
                        if self.taskbar is not None:
                            self.taskbar.update_values(None, None)
                        if self.mini is not None:
                            self.mini.show_no_data()
                else:
                    self._shown_no_data = False
            active = self.snapshot.active_index if self.snapshot else None
            quality, q_level = self.quality_text()
            congestion = self.congestion_text()
            if congestion:
                quality, q_level = congestion, 'warning'
            for wan, card in self.window.cards.items():
                parts, level = [], 'muted'
                if wan == (active or 1) and quality:
                    parts.append(quality)
                    level = q_level
                limit = cfg.volume_limit(self.config, wan)
                used = self.period_bytes.get(wan)
                if limit and used is not None:
                    ratio = used / limit
                    parts.append(_('Monat {u} von {l}').format(u=format_bytes(used), l=format_bytes(limit)))
                    if ratio >= 1:
                        level = 'error'
                    elif ratio >= 0.8 and level == 'muted':
                        level = 'warning'
                card.set_extra('  ·  '.join(parts), level)
        except Exception:
            log.exception('Fehler beim Aktualisieren der Zusatzwerte')
        self.root.after(5000, self._tick_fast)

    def _tick_slow(self) -> None:
        """Jede Minute: Qualitaet speichern, Paketverlust- und Volumen-Alarme, geplante Speedtests."""
        if self.exiting:
            return
        try:
            now = time.time()
            if self.pinger is not None:
                q = self.pinger.quality()
                if self.history is not None and q.samples >= 30:
                    self.history.add_quality(now, q.rtt_ms, q.jitter_ms, q.loss_pct)
                if (self.config['alert_loss_enabled'] and q.samples >= 30 and q.loss_pct >= self.config['alert_loss_pct']
                        and self.alerts._cooldown_ok('loss', now)):
                    self._notify(Notification('loss:0', _('Paketverlust'), _('{l} % der Pakete gehen verloren (letzte Minute).').format(
                        l=f'{q.loss_pct:.0f}'), 0))
            if self.history is not None:
                self.history.flush()
                for wan in self.known_wans:
                    limit = cfg.volume_limit(self.config, wan)
                    if not limit:
                        continue
                    used, start = self.history.period_volume(wan, self.config['billing_day'])
                    self.period_bytes[wan] = used
                    for level in (80, 100):
                        key = (wan, level, start.isoformat())
                        if used >= limit * level / 100 and key not in self.volume_alerted and self.config['alert_volume']:
                            self.volume_alerted.add(key)
                            self._notify(Notification(f'vol:{wan}', _('Datenvolumen {n}').format(n=self.wan_label(wan)),
                                                      _('{p} % des Monatslimits verbraucht ({u} von {l}).').format(
                                                          p=level, u=format_bytes(used), l=format_bytes(limit)), wan), force=True)
            self._power_saver()
            self._weekly(now)
            hours = self.config['speedtest_every_hours']
            if hours and self.monitor is not None and not self.speedtest_started:
                last = self.last_auto_speedtest
                if not last and self.history is not None:
                    tests = self.history.speedtests(now - 86400 * 2)
                    last = tests[-1]['time'] if tests else 0.0
                if now - last >= hours * 3600:
                    # auf Ruhe warten: hoechstens 5 % des Tarifs Verkehr, aber nicht laenger als 30 Minuten
                    self.auto_waiting_since = self.auto_waiting_since or now
                    if not self.line_busy(0.05) or now - self.auto_waiting_since > 1800:
                        self.auto_waiting_since = 0.0
                        self.last_auto_speedtest = now
                        self.start_speedtest(ask=False)
                    else:
                        self.status(_('Geplanter Speedtest wartet, bis die Leitung ruhig ist …'), 'muted')
        except Exception:
            log.exception('Fehler im Minuten-Takt')
        self.root.after(60000, self._tick_slow)

    # --- Grossverbraucher, Taskleiste ------------------------------------------------------------
    def toggle_top_clients(self) -> None:
        self.config['top_clients'] = not self.config['top_clients']
        delta = self._top_height()
        self.save_config()
        self.window.build(self._visible_wans())
        if self.snapshot:
            self.window.update_snapshot(self.snapshot)
        self.refresh_series(force=True)
        self._grow(delta if self.config['top_clients'] else -delta)
        for monitor in self.monitors.values():
            self._configure_clients(monitor)
        if self.config['top_clients'] and self.clients:
            self._on_clients(self.clients)

    def _top_height(self) -> int:
        from .ui.top_clients import ROW_HEIGHT, ROWS_COLLAPSED, ROWS_EXPANDED
        rows = ROWS_EXPANDED if self.config['top_expanded'] else ROWS_COLLAPSED
        return rows * ROW_HEIGHT + 24

    def toggle_top_expanded(self) -> None:
        """Eckchen unten rechts: Liste um drei weitere Grossverbraucher verlaengern oder wieder kuerzen."""
        from .ui.top_clients import ROW_HEIGHT, ROWS_COLLAPSED, ROWS_EXPANDED
        self.config['top_expanded'] = not self.config['top_expanded']
        delta = (ROWS_EXPANDED - ROWS_COLLAPSED) * ROW_HEIGHT
        top = getattr(self.window, 'top', None)
        if top is not None:
            top.relayout()
        self._grow(delta if self.config['top_expanded'] else -delta)

    def _grow(self, delta: int) -> None:
        width, height = self.root.winfo_width(), self.root.winfo_height()
        self.root.geometry(f'{width}x{max(150, height + delta)}')
        self.root.after(100, self.remember_geometry)

    def toggle_taskbar(self) -> None:
        from .ui.taskbar import TaskbarWidget
        if self.taskbar is not None:
            self.taskbar.destroy()
            self.taskbar = None
            self.config['taskbar_widget'] = False
        else:
            self.taskbar = TaskbarWidget(self)
            self.config['taskbar_widget'] = True
            if self.snapshot:
                active = self.snapshot.get(self.display_index(self.snapshot))
                if active and not self.is_stale(active.index):
                    self.taskbar.update_values(active.down_bps, active.up_bps)
                else:
                    self.taskbar.update_values(None, None)
        self.save_config()

    # --- Weitergabe ----------------------------------------------------------------------------
    def export_state(self) -> dict[str, Any]:
        wans = []
        if self.snapshot is not None:
            for r in self.snapshot.readings:
                stale = self.is_stale(r.index)
                wans.append({'index': r.index, 'name': self.wan_label(r.index),
                             'down_bps': 0.0 if stale else r.down_bps, 'up_bps': 0.0 if stale else r.up_bps,
                             'latency_ms': None if stale else r.latency_ms, 'online': False if stale else r.online,
                             'active': False if stale else r.active, 'stale': stale, 'period_bytes': self.period_bytes.get(r.index)})
        quality = {}
        if self.pinger is not None:
            q = self.pinger.quality()
            quality = {'rtt_ms': q.rtt_ms, 'jitter_ms': q.jitter_ms, 'loss_pct': q.loss_pct if q.samples else None}
        return {'gateway': self.snapshot.gateway if self.snapshot else '', 'wans': wans, 'quality': quality}

    def start_exporters(self) -> None:
        from .exporters import MqttPublisher, PrometheusServer
        self.stop_exporters()
        c = self.config
        if c['prometheus_enabled']:
            try:
                self.exporters['prometheus'] = PrometheusServer(c['prometheus_port'], self.export_state,
                                                                '0.0.0.0' if c['prometheus_lan'] else '127.0.0.1')  # noqa: S104 (nur mit Schalter „im LAN“)
            except OSError as exc:
                self.status(_('Prometheus-Port {p} nicht verfügbar: {e}').format(p=c['prometheus_port'], e=exc), 'warning', hold=15)
        if c['mqtt_enabled'] and c['mqtt_host'] and not self.demo:
            self.exporters['mqtt'] = MqttPublisher(c['mqtt_host'], c['mqtt_port'], c['mqtt_username'], c.get('mqtt_password', ''),
                                                   c['mqtt_prefix'], tls=bool(c['mqtt_tls']))

    def stop_exporters(self) -> None:
        for exporter in self.exporters.values():
            try:
                exporter.stop()
            except Exception:
                pass
        self.exporters = {}

    # --- Tarif-Bericht -------------------------------------------------------------------------
    def save_report(self) -> None:
        from .report import render_html
        if self.history is None:
            messagebox.showinfo(APP_NAME, _('Der Tarif-Bericht braucht den gespeicherten Verlauf.'), parent=self.root)
            return
        wan = (self.snapshot.active_index if self.snapshot else None) or 1
        until = time.time()
        since = until - 30 * 86400
        tests = [t for t in self.history.speedtests(since, until) if t['wan'] == wan]
        if not tests:
            messagebox.showinfo(APP_NAME, _('Noch keine Speedtests gespeichert. Tipp: Unter Einstellungen › Qualität '
                                            'regelmäßige Speedtests einschalten, dann füllt sich der Bericht von allein.'),
                                parent=self.root)
            return
        target = filedialog.asksaveasfilename(parent=self.root, defaultextension='.html', initialfile='tarif-bericht.html',
                                              filetypes=[('HTML', '*.html')])
        if not target:
            return
        plan = self.config.get('plans', {}).get(str(wan), {})
        Path(target).write_text(render_html(self.wan_label(wan), tests, plan, since, until), encoding='utf-8')

        webbrowser.open(Path(target).as_uri())
        self.status(_('Tarif-Bericht gespeichert und im Browser geöffnet.'), 'ok', hold=10)

    # --- Strom sparen, Wochenbericht, Teilen, DNS ------------------------------------------------
    def _power_saver(self) -> None:
        """Im Akkubetrieb oder bei verstecktem Fenster seltener abfragen und den Ping drosseln."""
        hidden = self.root.state() in ('withdrawn', 'iconic') and self.mini is None and self.taskbar is None
        saving = bool(self.config['power_saver']) and (winapi.on_battery() or hidden)
        if saving == self.power_saving:
            return
        self.power_saving = saving
        base = float(self.config['poll_seconds'])
        for monitor in self.monitors.values():
            monitor.interval = base * 4 if saving else base
        if self.pinger is not None:
            self.pinger.interval = 5.0 if saving else 1.0
        log.info('Stromsparmodus %s', 'an' if saving else 'aus')

    def weekly_path(self) -> Path:
        folder = paths.data_dir() / 'Berichte'
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"woche-{time.strftime('%Y-%m-%d')}.html"

    def write_weekly(self) -> tuple[Path, str] | None:
        from . import weekly
        if self.history is None:
            return None
        self.history.flush()
        week = weekly.build(self.history, self.config, self.report_wans(), self.wan_label)
        target = self.weekly_path()
        target.write_text(weekly.render_html(week), encoding='utf-8')
        return target, week.summary()

    def _weekly(self, now: float) -> None:
        if not self.config['weekly_report'] or self.history is None or self.demo:
            return
        last = float(self.config.get('weekly_last') or 0.0)
        if not last:
            self.config['weekly_last'] = now   # erste Woche erst sammeln
            self.save_config()
            return
        if now - last < 7 * 86400:
            return
        result = self.write_weekly()
        self.config['weekly_last'] = now
        self.save_config()
        if result:
            self._notify(Notification('weekly', _('Wochenbericht'), result[1] or _('Bericht gespeichert.'), 0, 'info'), force=True)
            self.status(_('Wochenbericht gespeichert: {p}').format(p=result[0]), 'ok', hold=20)

    def open_weekly(self) -> None:
        result = self.write_weekly()
        if result is None:
            messagebox.showinfo(APP_NAME, _('Der Wochenbericht braucht den gespeicherten Verlauf.'), parent=self.root)
            return

        webbrowser.open(result[0].as_uri())

    def share_result(self) -> None:
        from .ui import share_card
        tests = self.history.speedtests(0) if self.history is not None else []
        if not tests:
            messagebox.showinfo(APP_NAME, _('Noch kein Speedtest gespeichert. Starte zuerst einen Speedtest.'), parent=self.root)
            return
        test = tests[-1]
        target = filedialog.asksaveasfilename(parent=self.root, defaultextension='.png', initialfile='speedtest.png',
                                              filetypes=[('PNG', '*.png')])
        if not target:
            return
        try:
            share_card.save(test, self.theme, self.wan_label(test['wan']), Path(target), cfg.plan_for(self.config, test['wan'], 'down') / 1e6)
        except OSError as exc:
            self.status(_('Bild nicht gespeichert: {e}').format(e=exc), 'error', hold=20)
            return
        self.status(_('Bild gespeichert: {p}').format(p=target), 'ok', hold=15)
        if sys.platform == 'win32':
            import os
            os.startfile(target)  # noqa: S606 - eigene Datei im Standardprogramm zeigen

    def dns_check(self) -> None:
        from .extras import DNS_SERVERS, dns_check
        servers = [(_('Router'), self.config['host'])] if self.config.get('host') else []
        servers += list(DNS_SERVERS)
        self.status(_('DNS-Check läuft …'), 'muted', hold=30)

        def run() -> None:
            try:
                result = dns_check(servers)
            except Exception as exc:   # der Thread darf nie still sterben, sonst bleibt „läuft …“ stehen
                log.warning('DNS-Check fehlgeschlagen: %s', exc)
                text = _('DNS-Check fehlgeschlagen: {e}').format(e=exc)
                self.root.after(0, lambda: self.status(text, 'error', hold=20))
                return
            self.root.after(0, lambda: self._show_dns(result))
        threading.Thread(target=run, daemon=True).start()

    def _show_dns(self, result) -> None:
        lines = []
        for label, server, ms, failed in result:
            value = _('keine Antwort') if ms is None else f'{ms:.0f} ms'
            extra = _(' ({n} Fehler)').format(n=failed) if failed and ms is not None else ''
            lines.append(f'{label} ({server}): {value}{extra}')
        best = next((r for r in result if r[2] is not None), None)
        advice = _('Am schnellsten: {n}. Eintragen in UniFi unter Einstellungen › Internet › DNS-Server.').format(n=best[0]) if best else ''
        self.status(_('DNS-Check fertig.'), 'ok', hold=5)
        messagebox.showinfo(_('DNS-Check'), _('Mittlere Antwortzeit:') + '\n\n' + '\n'.join(lines) + '\n\n' + advice, parent=self.root)

    # --- Stau und Ratgeber -----------------------------------------------------------------------
    def congestion_text(self) -> str:
        """Live-Stauwarnung mit Ursache: eigene Leitung voll (wer?) oder Engpass beim Anbieter."""
        if self.pinger is None or self.snapshot is None or self.speedtest_started:
            return ''
        now = time.time()
        base = baseline(self.pinger.since(now - 600))
        recent = self.pinger.since(now - 10)
        wan = self.snapshot.active_index or 1
        reading = self.snapshot.get(wan)
        if reading is None:
            return ''
        plan_down = cfg.plan_for(self.config, wan, 'down')
        plan_up = cfg.plan_for(self.config, wan, 'up')
        down_ratio = reading.down_bps / plan_down if plan_down else 0.0
        up_ratio = reading.up_bps / plan_up if plan_up else 0.0
        found = diagnose(base, recent, down_ratio, up_ratio)
        if found is None:
            return ''
        if found.kind == 'provider':
            return _('Ping +{m} ms ohne eigene Last: Engpass beim Anbieter').format(m=f'{found.increase_ms:.0f}')
        key = 'up_bps' if found.kind == 'upload' else 'down_bps'
        culprits = [c['name'] for c in sorted(self.clients, key=lambda c: c[key], reverse=True)[:2] if c[key] > 5e6]
        who = f" ({', '.join(culprits)})" if culprits else ''
        text = _('Upload voll{w}, Ping +{m} ms') if found.kind == 'upload' else _('Download voll{w}, Ping +{m} ms')
        return text.format(w=who, m=f'{found.increase_ms:.0f}')

    def open_advisor(self) -> None:
        from .ui.advisor import AdvisorWindow
        if self.history is None:
            messagebox.showinfo(APP_NAME, _('Der Ratgeber braucht den gespeicherten Verlauf.'), parent=self.root)
            return
        window = getattr(self, 'advisor_window', None)
        if window is not None and window.winfo_exists():
            window.lift()
            return
        self.restore()
        self.advisor_window = AdvisorWindow(self)
