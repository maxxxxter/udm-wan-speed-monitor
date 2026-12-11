"""Steuerung der Anwendung: verbindet Abfrage, Verlauf, Alarme, Theme und Fenster."""
from __future__ import annotations

import copy
import dataclasses
import json
import logging
import threading
import time
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any

from unifi_core import CertificateMismatch, Snapshot, UdmClient
from unifi_core.client import short_fp

from . import APP_NAME, AUTHOR, LICENSE_LINE, REPO, __version__, config as cfg, paths, updates
from .alerts import AlertEngine, Notification, send_webhook
from .history import History
from .i18n import _, set_language
from .monitor import Monitor, StateTracker
from .theme import Theme, ThemeLibrary
from .ui.chart import Point
from .ui.main_window import MainWindow
from .ui.widgets import format_rate, resolve_font, set_default_units
from .winapi import set_autostart, show_in_taskbar, style_title_bar, windows_prefers_dark

log = logging.getLogger('wanmon')
LIVE_SECONDS = 330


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
                self.history = History(paths.history_path() if not demo else ':memory:', self.config['history_days'])
                self.history.prune()
            except Exception as exc:
                log.warning('Verlauf nicht verfuegbar: %s', exc)
        self.tracker = StateTracker()
        self.alerts = AlertEngine(self.config, self._names())
        self.live: dict[int, deque[Point]] = {}
        self.snapshot: Snapshot | None = None
        self.known_wans: list[int] = []
        self.open_events: dict[tuple[int, str], int] = {}
        self.monitor: Monitor | None = None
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
        if self.config['check_updates'] and not demo:
            threading.Thread(target=self._check_updates, daemon=True).start()
        if self.has_credentials() or demo:
            self.start_monitoring()
        else:
            self.window.set_status(_('Nicht verbunden. Bitte Router und Zugangsdaten eintragen.'), 'warning')
            root.after(300, lambda: self.open_settings('connection'))

    # --- Hilfen ------------------------------------------------------------------------------
    def _names(self) -> dict[int, str]:
        return {int(k): v for k, v in self.config.get('wan_names', {}).items() if v}

    def wan_label(self, wan: int) -> str:
        return cfg.wan_name(self.config, wan)

    def has_credentials(self) -> bool:
        return bool(self.config['host'] and self.config['username'] and self.config['password'])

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

        return UdmClient(self.config['host'], self.config['username'], self.config['password'], self.config['site'],
                         self.config['tls_mode'], self.config['tls_fingerprint'], on_new_fingerprint=remember)

    def _store_fingerprint(self, fingerprint: str) -> None:
        self.config['tls_fingerprint'] = fingerprint
        self.save_config()
        log.info('Zertifikat der UDM gemerkt: %s', short_fp(fingerprint))

    def start_monitoring(self) -> None:
        if self.monitor is not None:
            self.monitor.stop()
        self.tracker = StateTracker()
        self.alerts = AlertEngine(self.config, self._names())
        self.monitor = Monitor(self._client_factory, float(self.config['poll_seconds']))
        self.monitor.start()
        self.window.set_status(_('Verbinde …'), 'muted')

    def stop_monitoring(self) -> None:
        if self.monitor is not None:
            self.monitor.stop()
            self.monitor = None

    def _drain(self) -> None:
        if self.exiting:
            return
        monitor = self.monitor
        try:
            while monitor is not None and not monitor.results.empty():
                kind, payload = monitor.results.get_nowait()
                if monitor is not self.monitor:
                    break
                handler = getattr(self, f'_on_{kind}', None)
                if handler:
                    handler(payload)
        except Exception:
            log.exception('Fehler beim Verarbeiten der Messwerte')
        if time.time() - self.last_series_refresh > (10 if self.config['chart_range'] != '5m' else 60):
            self.refresh_series()
        self.root.after(200, self._drain)

    def _on_snapshot(self, snapshot: Snapshot) -> None:
        self.snapshot = snapshot
        wans = [r.index for r in snapshot.readings]
        if wans != self.known_wans:
            self.known_wans = wans
            self.window.build(self._visible_wans())
        for reading in snapshot.readings:
            buffer = self.live.setdefault(reading.index, deque())
            buffer.append((snapshot.timestamp, reading.down_bps, reading.up_bps, reading.latency_ms))
            while buffer and buffer[0][0] < snapshot.timestamp - LIVE_SECONDS:
                buffer.popleft()
        if self.history is not None:
            self.history.add(snapshot)
        changes = self.tracker.update(snapshot)
        self._record_changes(changes)
        for note in self.alerts.from_changes(changes) + self.alerts.from_snapshot(snapshot):
            self._notify(note)
        self.window.update_snapshot(snapshot)
        if self.config['chart_range'] == '5m':
            self.refresh_series(live_only=True)
        active = snapshot.get(snapshot.active_index or (wans[0] if wans else 0))
        status = _('Verbunden mit {g}').format(g=snapshot.gateway) if snapshot.gateway else _('Verbunden')
        if self.demo:
            status = _('Demo-Modus: Beispieldaten, kein Router verbunden')
        self.status(f"{status}  ·  {time.strftime('%H:%M:%S')}", 'muted')
        if active is not None:
            units = self.config['units']
            tip = f'{self.wan_label(active.index)}  ↓ {format_rate(active.down_bps, units)}  ↑ {format_rate(active.up_bps, units)}'
            self.tray.update(active.down_bps, active.up_bps, tip)
        if self.mini is not None:
            index = snapshot.active_index or (wans[0] if wans else 1)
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
                self.history.open_event(change.wan, 'failover', change.timestamp, change.detail, end=change.timestamp)

    def _on_error(self, payload) -> None:
        errors, message = payload
        changes = self.tracker.failed(time.time())
        self._record_changes(changes)
        for note in self.alerts.from_changes(changes):
            self._notify(note)
        level = 'error' if errors >= 3 else 'warning'
        self.window.set_status(_('Verbindung unterbrochen, neuer Versuch ({n}) …').format(n=errors) + f'  {message[:90]}', level)

    def _on_auth(self, message: str) -> None:
        self.window.set_status(message, 'error')

    def _on_certificate(self, exc: CertificateMismatch) -> None:
        self.window.set_status(_('Zertifikat der UDM hat sich geändert. Verbindung gestoppt.'), 'error')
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
        self.status(text, 'ok', hold=60)
        if self.history is not None:
            now = time.time()
            self.history.open_event(self.snapshot.active_index or 1 if self.snapshot else 1, 'speedtest', now,
                                    json.dumps({'down': down, 'up': up, 'latency': status.get('latency_ms')}), end=now)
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
        self.config['always_on_top'] = not self.config['always_on_top']
        self.root.attributes('-topmost', self.config['always_on_top'])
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

    def start_speedtest(self) -> None:
        if self.monitor is None:
            return
        self.monitor.request('speedtest')
        self.status(_('Speedtest wird gestartet …'), 'warning', hold=60)

    def apply_settings(self, new_config: dict[str, Any], reconnect: bool) -> None:
        language_changed = new_config.get('language') != self.config.get('language')
        self.config = new_config
        set_language(self.config['language'])
        set_default_units(self.config['units'])
        self.save_config()
        set_autostart(bool(self.config['autostart']))
        self.root.attributes('-topmost', bool(self.config['always_on_top']))
        if self.history is None and self.config['history_enabled']:
            try:
                self.history = History(paths.history_path(), self.config['history_days'])
            except Exception as exc:
                log.warning('Verlauf nicht verfuegbar: %s', exc)
        elif self.history is not None:
            self.history.days = self.config['history_days']
        self.alerts.config = self.config
        self.alerts.names = self._names()
        self.apply_theme(self._configured_theme())
        if language_changed:
            self.tray.stop()
            self.tray.start()
        if reconnect:
            self.start_monitoring()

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
            Path(target).write_text(json.dumps(info, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
            self.root.after(0, lambda: self.status(_('Diagnose gespeichert: {p}').format(p=target), 'ok', hold=15))

        threading.Thread(target=run, daemon=True).start()

    def show_about(self) -> None:
        messagebox.showinfo(APP_NAME, f'{APP_NAME} {__version__}\n{_("Autor")}: {AUTHOR}\n{LICENSE_LINE}\n\n'
                            f'https://github.com/{REPO}\n\n{_("Bruderprojekt")}: NightmareCatcher\nhttps://github.com/maxxxxter/NightmareCatcher',
                            parent=self.root)

    def _check_updates(self) -> None:
        try:
            result = updates.latest_release()
        except Exception as exc:
            log.info('Update-Pruefung nicht moeglich: %s', exc)
            return
        if result and result[0] != self.config.get('skipped_version'):
            version, url = result
            self.root.after(2000, lambda: self.status(
                _('Neue Version {v} verfügbar: {u}').format(v=version, u=url), 'accent', hold=30))
