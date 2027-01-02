"""Abfrage der Router, Live-Werte, Verlauf und Alarme. Teil von ``App`` (siehe app.py)."""
from __future__ import annotations

import dataclasses
import json
import logging
import queue
import time
from collections import deque
from tkinter import messagebox
from typing import Any

from unifi_core import CertificateMismatch, Snapshot, UdmClient
from unifi_core.client import full_fp, short_fp

from .. import APP_NAME, config as cfg, paths
from ..alerts import AlertEngine, Notification, send_webhook
from ..extras import sum_by_name
from ..quality import bufferbloat_grade, summarize
from ..shaping import BAD_GRADES
from unifi_core.plaintext import names_missing, plaintext_usage
from ..backfill import RouterHistory, runs
from ..i18n import _, error_text, number
from ..monitor import Monitor, StateTracker
from ..ui.chart import Point
from ..ui.widgets import format_bytes, format_rate
from ..winapi import is_packaged


log = logging.getLogger('wanmon')
LIVE_SECONDS = 330
BRAKE_MARKER = 'brake-pending.json'   # Marke der Speedtest-Bremse (siehe Monitor.brake_marker)


def tls_mode(entry: dict[str, Any]) -> str:
    """Pruefart des Zertifikats. Die Store-Fassung prueft immer (kein "aus")."""
    mode = entry.get('tls_mode', 'pin')
    return 'pin' if mode == 'off' and is_packaged() else mode


def trust_question(label: str, exc: CertificateMismatch) -> str:
    """Text der Rueckfrage: erstes Verbinden (noch nichts gemerkt) oder geaendertes Zertifikat."""
    if not exc.expected:
        return _('Erstes Verbinden mit {r}.\n\nFingerabdruck des Zertifikats (SHA-256):\n{fp}\n\n'
                 'Vergleiche ihn mit dem Zertifikat der UniFi-Oberfläche (im Browser über das Schloss-Symbol). '
                 'Erst nach deiner Bestätigung sendet die App Zugangsdaten.\n\nDiesem Zertifikat vertrauen?').format(
            r=label, fp=full_fp(exc.actual))
    return _('Das Zertifikat von {r} ist nicht mehr dasselbe wie beim ersten Verbinden.\n\n'
             'Bekannt: {old}\nJetzt: {new}\n\nDas passiert nach einem Firmware-Update oder einem neuen Zertifikat. '
             'Es kann aber auch ein Angriff im Netz sein.\n\nNeues Zertifikat vertrauen?').format(
        r=label, old=short_fp(exc.expected), new=short_fp(exc.actual))


def make_client(entry: dict[str, Any], on_new_fingerprint=None) -> UdmClient:
    """Client fuer einen Router-Eintrag (Hauptrouter oder Eintrag aus ``routers``)."""
    use_key = entry.get('auth_mode') == 'api_key'
    return UdmClient(entry.get('host', ''), '' if use_key else entry.get('username', ''), '' if use_key else entry.get('password', ''),
                     entry.get('site') or 'default', tls_mode(entry), entry.get('tls_fingerprint', ''),
                     on_new_fingerprint=on_new_fingerprint, api_key=entry.get('api_key', '') if use_key else '')


class PollingMixin:
    """Methoden der App; Zustand liegt in ``App.__init__``."""

    # --- Abfrage -----------------------------------------------------------------------------
    def _client_factory(self):
        if self.demo:
            from ..demo import DemoClient
            return DemoClient()

        def remember(fingerprint: str) -> None:
            self.ui_call(self._store_fingerprint, fingerprint)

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
            self.ui_call(store)

        return lambda: make_client(entry, remember)

    def start_monitoring(self) -> None:
        self.stop_monitoring()
        # ein laufender Test des alten Abfrage-Threads meldet sich nie mehr: sonst bliebe der Knopf bis zum Neustart gesperrt
        self.speedtest_started = 0.0
        self.alerts = AlertEngine(self.config, self._names())
        # neue Zustandsverfolgung: offene Ausfaelle jetzt abschliessen, sonst blieben sie fuer immer offen
        self._close_open_events(time.time())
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
        self._apply_brake_setting()
        if main is not None and not self.demo:
            main.brake_marker = paths.data_dir() / BRAKE_MARKER
            if main.adopt_marker():
                # letzte Sitzung endete mit (vielleicht) aktiver Bremse: genau diese Regel auf genau diesem Router loesen
                main.request('brake_off')
            elif self.config.get('brake_active'):
                # Zustand aus 2.0.8 oder aelter: nur der Name ist bekannt, nicht Router und Regel-Kennung. Eine
                # gleichnamige Regel auf einem anderen Router darf nie abgeschaltet werden, also nur ein Hinweis.
                rule = self.config.get('brake_active_rule') or self.config['brake_rule']
                self.status(_('Speedtest-Bremse: Regel „{r}“ bitte in UniFi prüfen und ggf. ausschalten.').format(r=rule),
                            'warning', hold=60)
                self.config['brake_active'] = False
                self.config['brake_active_rule'] = ''
                self.save_config()
        if self.monitors:
            self.window.set_status(_('Verbinde …'), 'muted')
        else:
            self.window.set_status(_('Nicht verbunden. Bitte Router und Zugangsdaten eintragen.'), 'warning')

    def stop_monitoring(self, wait: float = 0.0) -> None:
        """``wait``: beim Beenden insgesamt hoechstens so lange auf das Loesen einer Speedtest-Bremse warten."""
        deadline = time.monotonic() + wait
        for monitor in self.monitors.values():
            monitor.stop(max(0.0, deadline - time.monotonic()) if wait else 0.0)
        self.monitors = {}

    def _drain(self) -> None:
        if self.exiting:
            return
        try:
            self._drain_once()
        finally:
            # immer neu einplanen: ein Fehler (z. B. SQLite) darf die Verarbeitung nicht dauerhaft beenden
            if not self.exiting:
                self.root.after(200, self._drain)

    def ui_call(self, fn, *args) -> None:
        """Aus jedem Thread aufrufbar: ``fn`` laeuft beim naechsten Durchlauf im Tk-Thread. Nach dem Beenden
        werden keine Auftraege mehr angenommen (die Oberflaeche gibt es dann nicht mehr)."""
        if not self.exiting:
            self.ui_calls.put((fn, args))

    def _run_ui_calls(self) -> None:
        while not self.exiting:
            try:
                fn, args = self.ui_calls.get_nowait()
            except queue.Empty:
                return
            try:
                fn(*args)
            except Exception:
                log.exception('Fehler in einem Oberflaechen-Auftrag')

    def _drain_once(self) -> None:
        self._run_ui_calls()
        for router, monitor in list(self.monitors.items()):
            try:
                while not monitor.results.empty():
                    kind, payload = monitor.results.get_nowait()
                    if self.monitors.get(router) is not monitor:
                        break
                    if kind == 'snapshot':
                        self._on_router_snapshot(router, payload)
                    elif kind == 'backfill':
                        self._on_backfill(router, payload)
                    elif router == 0 and kind in ('brake', 'brake_error'):
                        self._on_brake(kind, payload)
                    elif router == 0 or kind in ('error', 'certificate', 'auth'):
                        handler = getattr(self, f'_on_{kind}', None)
                        if handler:
                            handler(payload) if router == 0 else self._on_router_problem(router, kind, payload)
            except Exception:
                log.exception('Fehler beim Verarbeiten der Messwerte')
        try:
            self._retry_closes()
        except Exception:
            log.exception('Ereignisse nicht abschliessbar')
        if time.time() - self.last_series_refresh > (10 if self.config['chart_range'] != '5m' else 60):
            try:
                self.refresh_series()
            except Exception:
                log.exception('Verlauf fuer die Kurve nicht lesbar')
                self.last_series_refresh = time.time()   # nicht jede 200 ms erneut versuchen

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
        self._record_changes(changes, router)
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
                readings.append(dataclasses.replace(r, down_bps=0.0, up_bps=0.0, latency_ms=None, online=None, active=False, rates_known=False)
                                if stale else r)
        merged = Snapshot(snapshot.timestamp, readings, main.gateway if main else snapshot.gateway)
        self._on_snapshot(merged, fresh=snapshot)

    def _on_backfill(self, router: int, data: RouterHistory) -> None:
        """Verlauf des Routers in die Luecken des eigenen Verlaufs eintragen (nur, wo die App nicht gemessen hat)."""
        if self.history is None or not self.config['router_backfill']:
            return
        filled = 0.0
        outages = 0
        for index, points in data.points.items():
            filled += self.history.fill_from_router(router * cfg.ROUTER_OFFSET + index, points, data.step)
        for index, starts in data.downtime.items():
            outages += self.history.add_router_outages(router * cfg.ROUTER_OFFSET + index, runs(starts, data.step),
                                                       _('laut Verlauf des Routers'))
        if filled < 600 and not outages:
            return
        hours = filled / 3600 / max(1, len(data.points))
        text = _('{h} h aus dem Verlauf des Routers nachgetragen').format(h=number(hours, 1 if hours < 10 else 0))
        if outages:
            text += ' · ' + (_('1 Ausfall nachgetragen') if outages == 1 else _('{n} Ausfälle nachgetragen').format(n=outages))
        log.info(text)
        self.status(text, 'muted', hold=8)
        self.refresh_series(force=True)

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
            self._record_changes(changes, router)
            for change in changes:
                if change.kind == 'unreachable' and self.config.get('notify_offline', True):
                    self._notify(Notification(f'unreachable:{router}', _('{r} nicht erreichbar').format(r=label),
                                              _('Die App bekommt keine Antwort mehr vom Router.'), router * cfg.ROUTER_OFFSET, 'error'))
            self.status(_('{r}: Verbindung unterbrochen').format(r=label), 'warning')
        elif kind == 'certificate':
            self._push_offline(router)
            if payload.expected:
                self.status(_('{r}: Zertifikat hat sich geändert, bitte in den Einstellungen prüfen.').format(r=label), 'error', hold=30)
            accept = messagebox.askyesno(APP_NAME, trust_question(label, payload), parent=self.root)
            target = cfg.router_entry(self.config, router)
            if accept and target is not None:
                target['tls_fingerprint'] = payload.actual
                self.save_config()
                self.start_monitoring()
        else:
            self._push_offline(router)
            self.status(f'{label}: {error_text(payload)}', 'error', hold=15)

    def _on_snapshot(self, snapshot: Snapshot, fresh: Snapshot | None = None) -> None:
        fresh = fresh or snapshot
        self.snapshot = snapshot
        wans = [r.index for r in snapshot.readings]
        if wans != self.known_wans:
            self.known_wans = wans
            self.window.build(self._visible_wans())
        for reading in fresh.readings:
            buffer = self.live.setdefault(reading.index, deque())
            if reading.rates_known:
                buffer.append((fresh.timestamp, reading.down_bps, reading.up_bps, reading.latency_ms))
            while buffer and buffer[0][0] < fresh.timestamp - LIVE_SECONDS:
                buffer.popleft()
        if self.history is not None:
            self.history.add(fresh)
        for note in self.alerts.from_snapshot(snapshot):
            self._notify(note)
        if self.speedtest_started and fresh is not None:
            tested = fresh.get(fresh.active_index or 1)
            # nur der Hauptrouter testet; Werte weiterer Router duerfen die Spitze nicht verfaelschen
            if tested is not None and tested.rates_known and tested.index < cfg.ROUTER_OFFSET and fresh.timestamp >= self.speedtest_started:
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
            tip = f'{self.wan_label(active.index)}  ↓ {format_rate(active.down_or_none, units)}  ↑ {format_rate(active.up_or_none, units)}'
            if not self.is_stale(active.index):
                self.tray.update(active.down_or_none, active.up_or_none, tip)
                self._shown_no_data = False   # Tray zeigt wieder echte Werte; "keine Daten" darf erneut erscheinen
        shown_stale = active is None or self.is_stale(active.index)
        if self.taskbar is not None:
            if shown_stale:
                self.taskbar.update_values(None, None)
            else:
                self.taskbar.update_values(active.down_or_none, active.up_or_none)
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

    def _apply_brake_setting(self) -> None:
        """Regel der Speedtest-Bremse an die laufende Abfrage geben (auch nach Aenderung ohne Neuverbindung)."""
        main = self.monitors.get(0)
        if main is not None:
            allowed = self.config['brake_enabled'] and not self.demo and not is_packaged()   # Store-Fassung: nie
            main.brake_rule = self.config['brake_rule'] if allowed else ''

    def _close_open_events(self, now: float) -> None:
        if self.history is None:
            self.open_events.clear()
            self.pending_closes.clear()
            return
        for key in list(self.open_events):
            self.pending_closes[self.open_events.pop(key)] = now
        self._retry_closes(force=True)

    def _retry_closes(self, force: bool = False) -> None:
        """Vermerkte Abschluesse schreiben. Scheitert es (Datenbank gesperrt), bleiben sie vermerkt und werden
        beim naechsten Ereignis oder spaetestens nach 10 s erneut versucht."""
        if not self.pending_closes or self.history is None:
            return
        if not force and time.time() < self.next_close_retry:
            return
        for event_id, end in list(self.pending_closes.items()):
            try:
                self.history.close_event(event_id, end)
            except Exception as exc:
                log.warning('Ereignis nicht abgeschlossen, neuer Versuch folgt: %s', exc)
                self.next_close_retry = time.time() + 10
                return
            self.pending_closes.pop(event_id, None)

    def _record_changes(self, changes, router: int = 0) -> None:
        if self.history is None:
            return
        self._retry_closes(force=True)
        for change in changes:
            # Erreichbarkeit gilt je Router: Router 0 unter Leitung 0, weitere unter 100, 200, ...
            wan = router * cfg.ROUTER_OFFSET if change.kind in ('unreachable', 'reachable') else change.wan
            if change.kind in ('offline', 'unreachable'):
                key = (wan, change.kind)
                if change.kind == 'unreachable':
                    self.history.break_continuity(wan)
                if key not in self.open_events:
                    self.open_events[key] = self.history.open_event(wan, change.kind, change.timestamp, change.detail)
            elif change.kind in ('recovered', 'reachable'):
                key = (wan, 'offline' if change.kind == 'recovered' else 'unreachable')
                event_id = self.open_events.pop(key, None)
                if event_id:
                    # vermerken und schreiben; scheitert es, holt _retry_closes es nach
                    self.pending_closes[event_id] = change.timestamp
                    self._retry_closes(force=True)
            elif change.kind == 'failover':
                event_id = self.history.open_event(change.wan, 'failover', change.timestamp, change.detail, end=change.timestamp)
                if self.config['failover_measure'] and self.pinger is not None:
                    self.root.after(60000, lambda c=change, e=event_id: self._measure_failover(c, e))

    def _on_brake(self, kind: str, payload) -> None:
        if kind == 'brake':
            # Den Zustand fuer einen Neustart haelt die Marke auf der Platte, nicht die Einstellungen
            was = self._brake_shown
            self._brake_shown = bool(payload)
            if payload and not was:
                self.status(_('Speedtest-Bremse aktiv: andere Geräte sind kurz gedrosselt.'), 'warning', hold=30)
        else:
            self.status(_('Speedtest-Bremse: {e}').format(e=error_text(payload)), 'warning', hold=20)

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
        monitor.want_backfill = bool(self.config['router_backfill'] and self.config['history_enabled']) and not self.demo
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
            self.history.add_consumers(now, sum_by_name(clients[:20], lambda c: (c['down_bps'] + c['up_bps']) / 8 * dt))
        self.clients_seen = now
        # nur vollstaendige Listen auswerten (kleine Netze eingeschlossen); eine gekuerzte Top-Liste
        # wuerde sonst spaeter Geraete als neu melden, die nur nicht unter den Top 6 waren
        if self.config['notify_new_devices'] and getattr(clients, 'complete', False):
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
            for name, load in sum_by_name(clients, lambda c: c['down_bps'] + c['up_bps']).items():
                self.speedtest_others[name] = max(self.speedtest_others.get(name, 0.0), load)
        top = getattr(self.window, 'top', None)
        if top is not None:
            top.set_clients(clients, top.reference_bps())

    def _on_error(self, payload) -> None:
        errors, message = payload
        message = error_text(message)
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
        message = error_text(message)
        monitor = self.monitors.get(0)
        retry = getattr(monitor, 'auth_retry_at', 0.0) - time.time()
        if retry > 0:
            message = f"{message} {_('Nächster Versuch in {m} Min.').format(m=max(1, round(retry / 60)))}"
        self.window.set_status(message, 'error')
        self._push_offline()

    def _on_certificate(self, exc: CertificateMismatch) -> None:
        if exc.expected:
            self.window.set_status(_('Zertifikat der UDM hat sich geändert. Verbindung gestoppt.'), 'error')
        else:
            self.window.set_status(_('Bitte das Zertifikat der UDM bestätigen.'), 'warning')
        self._push_offline()
        accept = messagebox.askyesno(APP_NAME, trust_question(self._router_label(0), exc), parent=self.root)
        if accept:
            self.config['tls_fingerprint'] = exc.actual
            self.save_config()
            self.start_monitoring()

    def _on_speedtest(self, status: dict[str, Any]) -> None:
        self.speedtest = status
        if status.get('running'):
            self.status(_('Speedtest läuft …'), 'warning', hold=60)
            return
        if status.get('skipped'):
            # geplanter Test entfaellt: ein anderes Geraet hat gerade getestet
            self.speedtest_started = 0.0
            self.status(_('Geplanter Speedtest ausgelassen, die UDM hat gerade schon getestet.'), 'muted', hold=10)
            return
        down, up = status.get('down_mbps'), status.get('up_mbps')
        if down is None:
            # fehlgeschlagen oder ohne Ergebnis: Sperre aufheben, sonst bleibt der Speedtest bis zum Neustart blockiert
            self.speedtest_started = 0.0
            if status.get('error'):
                self.status(_('Speedtest nicht gestartet: {e}').format(e=error_text(status['error'])), 'error', hold=20)
            else:
                self.status(_('Speedtest: kein Ergebnis von der UDM.'), 'warning', hold=20)
            return
        text = _('Speedtest: ↓ {d} Mbit/s  ↑ {u} Mbit/s').format(d=f'{float(down):.0f}', u=f'{float(up or 0):.0f}')
        result: dict[str, Any] = {'down': down, 'up': up, 'latency': status.get('latency_ms')}
        if self.pinger is not None and self.speedtest_started:
            start = self.speedtest_started
            idle = [r for ts, r in self.pinger.recent() if start - 30 <= ts < start]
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
