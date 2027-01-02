"""Zusatzfunktionen: Qualitaet, Volumen, Zeitplan, Grossverbraucher, Weitergabe, Berichte, Ratgeber. Teil von ``App`` (siehe app.py)."""
from __future__ import annotations

import logging
import threading
import sys
import time
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any


from .. import APP_NAME, config as cfg, paths
from ..alerts import Notification, flush_webhooks
from ..history import gap_limit
from ..quality import Pinger
from ..shaping import baseline, diagnose
from ..extras import (AUTO_SPEEDTEST_PATIENCE, auto_speedtest_block, call_light, failover_gap, gateway_address, loss_alert_due,
                      quality_minute_ok)
from .. import winapi
from ..i18n import _
from ..ui.widgets import format_bytes


log = logging.getLogger('wanmon')


class FeaturesMixin:
    """Methoden der App; Zustand liegt in ``App.__init__``."""

    # --- Leitungsqualitaet, Volumen, Zeitplan ----------------------------------------------------
    def start_quality(self) -> None:
        enabled = bool(self.config['quality_enabled'])
        target = self.config['quality_target'] or '1.1.1.1'
        gateway = gateway_address(self.config.get('host', '')) if self.config.get('quality_gateway_check', True) else ''
        if self.pinger is not None and (not enabled or self.pinger.target != target or self.pinger.gateway != gateway):
            self.pinger.stop()
            self.pinger = None
        if enabled and self.pinger is None:
            self.pinger = Pinger(target, gateway=gateway)
            if self.demo:
                from ..demo import demo_ping
                self.pinger._probe = demo_ping
            self.pinger.start()

    def _measure_failover(self, change, event_id: int) -> None:
        if self.pinger is None:
            return
        gap = failover_gap(self.pinger.recent(), change.timestamp)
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
        if q.local_loss_pct >= 1:
            # Aussetzer, bei denen auch das Gateway schwieg: liegt am Heimnetz (oft WLAN), nicht an der Leitung
            text += ' · ' + _('Heimnetz {l} %').format(l=f'{q.local_loss_pct:.0f}')
            level = 'warning' if level == 'muted' else level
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
                # Mindestzahl nach Takt: im Stromsparmodus gibt es nur 12 Pings je Minute statt 60
                if self.history is not None and quality_minute_ok(q.samples, self.pinger.interval):
                    self.history.add_quality(now, q.rtt_ms, q.jitter_ms, q.loss_pct)
                if (self.config['alert_loss_enabled'] and loss_alert_due(q, self.pinger.interval, self.config['alert_loss_pct'])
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
            if not self.demo:
                flush_webhooks(self.config.get('webhook_url', ''))   # Meldungen aus einem Ausfall nachsenden
            hours = self.config['speedtest_every_hours']
            if hours and self.monitor is not None and not self.speedtest_started:
                last = self.last_auto_speedtest
                if not last and self.history is not None:
                    tests = self.history.speedtests(now - 86400 * 2)
                    last = tests[-1]['time'] if tests else 0.0
                if now - last >= hours * 3600:
                    self._auto_speedtest(now, hours)
        except Exception:
            log.exception('Fehler im Minuten-Takt')
        self.root.after(60000, self._tick_slow)

    def _auto_speedtest(self, now: float, hours: float) -> None:
        """Geplanten Speedtest starten, wenn es passt. Nie auf der Ersatzleitung (oft mobil mit Volumen), nie mitten
        in fremdem Verkehr: hoechstens 5 % des Tarifs. Ist die Leitung zu lange belegt, faellt dieser Termin aus,
        statt den Test zu erzwingen. Hat ein anderes Geraet (zweiter PC, UniFi-App) gerade getestet, prueft der
        Abfrage-Thread das an der UDM und laesst den Termin aus."""
        self.auto_waiting_since = self.auto_waiting_since or now
        reason = auto_speedtest_block(self.snapshot, self.line_busy(0.05))
        if reason is None:
            self.auto_waiting_since = 0.0
            self.last_auto_speedtest = now
            self.start_speedtest(ask=False, min_age=hours * 3600 * 0.9)
        elif now - self.auto_waiting_since > AUTO_SPEEDTEST_PATIENCE:
            self.auto_waiting_since = 0.0
            self.last_auto_speedtest = now
            log.info('Geplanter Speedtest ausgelassen (%s)', reason)
            self.status(_('Geplanter Speedtest ausgelassen, die Leitung war nicht frei.'), 'muted', hold=10)
        elif reason == 'backup':
            self.status(_('Geplanter Speedtest wartet, bis die Hauptleitung wieder aktiv ist …'), 'muted')
        else:
            self.status(_('Geplanter Speedtest wartet, bis die Leitung ruhig ist …'), 'muted')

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
        from ..ui.top_clients import ROW_HEIGHT, ROWS_COLLAPSED, ROWS_EXPANDED
        rows = ROWS_EXPANDED if self.config['top_expanded'] else ROWS_COLLAPSED
        return rows * ROW_HEIGHT + 24

    def toggle_top_expanded(self) -> None:
        """Eckchen unten rechts: Liste um drei weitere Grossverbraucher verlaengern oder wieder kuerzen."""
        from ..ui.top_clients import ROW_HEIGHT, ROWS_COLLAPSED, ROWS_EXPANDED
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
        from ..ui.taskbar import TaskbarWidget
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
                    self.taskbar.update_values(active.down_or_none, active.up_or_none)
                else:
                    self.taskbar.update_values(None, None)
        self.save_config()

    # --- Weitergabe ----------------------------------------------------------------------------
    def export_state(self) -> dict[str, Any]:
        wans = []
        if self.snapshot is not None:
            for r in self.snapshot.readings:
                stale = self.is_stale(r.index)
                # Ohne frische Werte ist der Zustand unbekannt (None), nicht „offline“: sonst meldete Prometheus
                # bei einem haengenden Router oder einer Messpause einen Ausfall der Leitung.
                wans.append({'index': r.index, 'name': self.wan_label(r.index),
                             'down_bps': None if stale else r.down_or_none, 'up_bps': None if stale else r.up_or_none,
                             'latency_ms': None if stale else r.latency_ms, 'online': None if stale else r.online,
                             'active': None if stale else r.active, 'stale': stale, 'period_bytes': self.period_bytes.get(r.index)})
        quality = {}
        if self.pinger is not None:
            q = self.pinger.quality()
            quality = {'rtt_ms': q.rtt_ms, 'jitter_ms': q.jitter_ms, 'loss_pct': q.loss_pct if q.samples else None}
        return {'gateway': self.snapshot.gateway if self.snapshot else '', 'wans': wans, 'quality': quality}

    def start_exporters(self) -> None:
        from ..exporters import MqttPublisher, PrometheusServer
        self.stop_exporters()
        c = self.config
        if c['prometheus_enabled'] and not self.demo:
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
        from ..report import render_html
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
        if self.history is not None:
            # Lueckengrenze des Verlaufs folgt dem Takt: drei Abfragen, im Stromsparmodus vier Mal so lang
            self.history.max_gap = gap_limit(float(self.config['poll_seconds']) * (4 if saving else 1))
        if saving == self.power_saving:
            return
        self.power_saving = saving
        base = float(self.config['poll_seconds'])
        for monitor in self.monitors.values():
            monitor.interval = base * 4 if saving else base
        if self.pinger is not None:
            self.pinger.interval = 5.0 if saving else 1.0
        log.info('Stromsparmodus %s', 'an' if saving else 'aus')

    def weekly_path(self, auto: bool = False) -> Path:
        folder = paths.data_dir() / 'Berichte'
        folder.mkdir(parents=True, exist_ok=True)
        # eigener Name fuer den automatischen Bericht, damit ein Bericht von Hand ihn nicht ueberschreibt
        return folder / f"woche-{'auto-' if auto else ''}{time.strftime('%Y-%m-%d')}.html"

    def write_weekly(self, period: tuple[float, float] | None = None) -> tuple[Path, str] | None:
        from .. import weekly
        if self.history is None:
            return None
        self.history.flush()
        week = weekly.build(self.history, self.config, self.report_wans(), self.wan_label, period=period)
        target = self.weekly_path(auto=period is not None)
        target.write_text(weekly.render_html(week), encoding='utf-8')
        return target, week.summary()

    def _weekly(self, now: float) -> None:
        if not self.config['weekly_report'] or self.history is None or self.demo:
            return
        from .. import weekly
        last = float(self.config.get('weekly_last') or 0.0)
        if not last or last > now:
            # erste Woche erst sammeln, ab heute 0 Uhr; ebenso nach einer vorgestellten Uhr (Wert in der Zukunft)
            self.config['weekly_last'] = weekly.midnight(now)
            self.save_config()
            return
        period = weekly.auto_period(last, now)
        if period is None:
            return
        result = self.write_weekly(period)
        self.config['weekly_last'] = period[1]   # Ende dieses Berichts = Beginn des naechsten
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
        from ..ui import share_card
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
        from ..extras import DNS_SERVERS, dns_check, router_dns_ip
        router_ip = router_dns_ip(self.config.get('host') or '')
        servers = [(_('Router'), router_ip)] if router_ip else []
        servers += list(DNS_SERVERS)
        self.status(_('DNS-Check läuft …'), 'muted', hold=30)

        def run() -> None:
            try:
                result = dns_check(servers)
            except Exception as exc:   # der Thread darf nie still sterben, sonst bleibt „läuft …“ stehen
                log.warning('DNS-Check fehlgeschlagen: %s', exc)
                text = _('DNS-Check fehlgeschlagen: {e}').format(e=exc)
                self.ui_call(lambda: self.status(text, 'error', hold=20))
                return
            self.ui_call(lambda: self._show_dns(result))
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
        if not reading.rates_known:
            return ''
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
        from ..ui.advisor import AdvisorWindow
        if self.history is None:
            messagebox.showinfo(APP_NAME, _('Der Ratgeber braucht den gespeicherten Verlauf.'), parent=self.root)
            return
        window = getattr(self, 'advisor_window', None)
        if window is not None and window.winfo_exists():
            window.lift()
            return
        self.restore()
        self.advisor_window = AdvisorWindow(self)
