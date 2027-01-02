"""Dialoge: Einstellungen, Themes, Statistik, Updates, Info. Teil von ``App`` (siehe app.py)."""
from __future__ import annotations

import dataclasses
import json
import logging
import threading
import sys
import time
import webbrowser
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any

from unifi_core.client import redact

from .. import APP_NAME, AUTHOR, PUBLISHER, WEBSITE, LICENSE_LINE, REPO, __version__, config as cfg, paths, updates
from ..history import gap_limit, open_history
from ..i18n import _, set_language
from ..ui.widgets import set_default_units
from ..winapi import set_autostart


log = logging.getLogger('wanmon')


class DialogsMixin:
    """Methoden der App; Zustand liegt in ``App.__init__``."""

    # --- Dialoge -----------------------------------------------------------------------------
    def start_demo(self) -> None:
        """Demo als eigenen Prozess starten: eigener leerer Datenordner, die echten Daten bleiben unberuehrt."""
        import subprocess
        command = [sys.executable] if getattr(sys, 'frozen', False) else [sys.executable, '-m', 'wanmonitor']
        try:
            subprocess.Popen([*command, '--demo'], close_fds=True)   # eigene EXE, feste Argumente
        except OSError as exc:
            messagebox.showerror(APP_NAME, _('Demo nicht gestartet: {e}').format(e=exc), parent=self.root)

    def open_settings(self, page: str = 'connection') -> None:
        from ..ui.settings import SettingsWindow
        if self.settings_window is not None and self.settings_window.winfo_exists():
            self.settings_window.show_page(page)
            self.settings_window.lift()
            return
        self.restore()
        self.settings_window = SettingsWindow(self, page)

    def open_theme_editor(self) -> None:
        from ..ui.theme_editor import ThemeEditor
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.lift()
            return
        self.restore()
        self.editor_window = ThemeEditor(self)

    def open_stats(self) -> None:
        from ..ui.stats import StatsWindow
        if self.history is None:
            messagebox.showinfo(APP_NAME, _('Die Statistik braucht den gespeicherten Verlauf. Bitte unter Einstellungen → Verlauf einschalten.'),
                                parent=self.root)
            return
        if self.stats_window is not None and self.stats_window.winfo_exists():
            self.stats_window.lift()
            return
        self.restore()
        self.stats_window = StatsWindow(self)

    def start_speedtest(self, ask: bool = True, min_age: float = 0.0) -> None:
        """``min_age`` > 0 (geplanter Test): nur testen, wenn der letzte Test der UDM, egal von welchem Geraet,
        aelter ist als so viele Sekunden. Das prueft der Abfrage-Thread an der UDM."""
        if self.monitor is None or self.speedtest_started:
            return
        if ask and self.line_busy(0.10):
            others = ', '.join(c['name'] for c in self.clients[:3] if c['down_bps'] + c['up_bps'] > 5e6)
            text = _('Gerade laufen {m} Mbit/s über die Leitung{w}. Der Speedtest misst trotzdem richtig: '
                     'Die App rechnet den fremden Verkehr heraus und zeigt die Kapazität der ganzen Leitung.\n\nJetzt testen?').format(
                m=f'{self.current_load() / 1e6:.0f}', w=f' ({others})' if others else '')
            if not messagebox.askyesno(APP_NAME, text, parent=self.root):
                return
        self.monitor.request(f'speedtest:{int(min_age)}' if min_age > 0 else 'speedtest')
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
        if new_config.get('always_on_top') and new_config.get('main_desktop'):
            new_config['main_desktop'] = False   # vorne halten gewinnt, wie bei der Pin-Nadel
        self.config = new_config
        set_language(self.config['language'])
        set_default_units(self.config['units'])
        self.save_config()
        if not self.demo:
            set_autostart(bool(self.config['autostart']))
        self.root.attributes('-topmost', bool(self.config['always_on_top']))
        self._apply_main_desktop()   # auch nach Import: Keeper und Taskleisten-Eintrag passend
        if bool(self.config.get('taskbar_widget')) != (self.taskbar is not None):
            self.toggle_taskbar()    # Haken in den Einstellungen wirkt sofort, nicht erst nach Neustart
        if self.history is None and self.config['history_enabled']:
            try:
                self.history = open_history(':memory:' if self.demo else paths.history_path(), self.config['history_days'])
                self.history.max_gap = gap_limit(self.config['poll_seconds'])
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
            self._close_open_events(time.time())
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
        else:
            self._apply_brake_setting()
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
                self.ui_call(lambda: self.status(text, 'error', hold=20))
                return
            self.ui_call(lambda: self.status(_('Diagnose gespeichert: {p}').format(p=target), 'ok', hold=15))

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
            self.ui_call(lambda: self.root.after(2000, lambda: self._offer_update(release)))

    def check_updates_now(self, done) -> None:
        """Manuelle Update-Suche (Einstellungen). done(Zustand, Text) laeuft im UI-Thread;
        Zustand ist 'new', 'none' oder 'error'. Eine uebersprungene Version wird hier trotzdem angeboten."""
        def run() -> None:
            try:
                release = updates.latest()
            except Exception as exc:
                log.info('Update-Pruefung nicht moeglich: %s', exc)
                text = _('GitHub nicht erreichbar: {e}').format(e=exc)  # exc gilt nur im except-Block
                self.ui_call(lambda: done('error', text))
                return
            if release is None:
                self.ui_call(lambda: done('none', _('Du hast die neueste Version ({v}).').format(v=__version__)))
                return

            def offer() -> None:
                self._offer_update(release)
                done('new', _('Neue Version {v} verfügbar.').format(v=release.version))
            self.ui_call(offer)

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
                path = updates.download(release, Path(sys.executable).parent, progress=lambda f: self.ui_call(
                    self.status, _('Update wird geladen … {p} %').format(p=f'{f * 100:.0f}'), 'muted'))
            except Exception as exc:
                log.warning('Update fehlgeschlagen: %s', exc)
                text = _('Update fehlgeschlagen: {e}').format(e=exc)  # exc gilt nur im except-Block
                self.ui_call(lambda: self.status(text, 'error', hold=30))
                return
            def finish() -> None:
                updates.apply_on_exit(path)
                self.quit()
            self.ui_call(finish)
        threading.Thread(target=run, daemon=True).start()
