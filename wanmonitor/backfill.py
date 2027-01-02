"""Lücken im Verlauf aus dem Gedächtnis des Routers füllen.

Die UDM hebt selbst 24 Stunden in 5-Minuten-Schritten und 7 Tage in Stunden-Schritten auf. Network 11 liefert das
über ``GET /proxy/network/v2/api/site/<site>/aggregated-dashboard?historySeconds=<s>`` (die Daten der
Dashboard-Seite, nur lesend). Die klassischen Berichte ``stat/report/*`` kommen dort leer zurück.

Aus der Antwort werden zwei Teile genutzt (Form geprueft an einer UDM Pro Max mit Network 11.1.69):

``wan_activity.activity_by_network_group.<Gruppe>.history[]``
    ``timestamp`` (ms, Beginn des Abschnitts), ``avg_rx_rate_bps``, ``avg_tx_rate_bps``, ``avg_latency_ms``,
    ``avg_packet_loss_pct`` u. a. Trotz des Namens sind die Raten **Byte** pro Sekunde: Mittel mal Abschnittslaenge
    ergibt genau ``summary.rx_bytes`` bzw. ``tx_bytes`` (an der echten UDM nachgerechnet). Die App speichert bit/s.
``wan_history.wan_history_details[]`` mit ``network_group`` und ``health_history[]``
    ``timestamp`` (ms) und die Merker ``wan_downtime``, ``failover_wan_active``, ``wan2_failover_active``,
    ``packet_loss``, ``high_latency``. Genutzt wird ``wan_downtime``.

Die Gruppe ``WAN`` ist Leitung 1, ``WAN2`` Leitung 2 usw. Ohne Tk, ohne Netzwerk: nur Auswertung, damit testbar.
"""
from __future__ import annotations

import itertools
import re
import statistics
from dataclasses import dataclass, field
from typing import Any

DAY = 86400
WEEK = 7 * DAY
HISTORY_SPANS = (DAY, WEEK)   # 5-Minuten-Werte zuerst, dann die groeberen Stundenwerte fuer den Rest
_GROUP = re.compile(r'^WAN(\d*)$', re.I)


@dataclass(slots=True)
class RouterPoint:
    ts: float                   # Beginn des Abschnitts, Unix-Sekunden
    down_bps: float
    up_bps: float
    latency_ms: float | None = None
    loss_pct: float | None = None


@dataclass(slots=True)
class RouterHistory:
    """Ausgewertete Antwort: je Leitung (1, 2, ...) die Messpunkte und die Ausfall-/Umschalt-Merker."""
    step: float
    points: dict[int, list[RouterPoint]] = field(default_factory=dict)
    downtime: dict[int, list[float]] = field(default_factory=dict)   # Beginn jedes Abschnitts mit Ausfall

    @property
    def empty(self) -> bool:
        return not any(self.points.values()) and not any(self.downtime.values())


def wan_index(group: Any) -> int | None:
    """``WAN`` -> 1, ``WAN2`` -> 2; alles andere (VPN, unbekannt) -> None."""
    match = _GROUP.match(str(group or '').strip())
    if not match:
        return None
    return int(match.group(1) or 1) or None


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if value >= 0 and value == value and value != float('inf') else None


def _seconds(value: Any) -> float | None:
    number = _number(value)
    if number is None:
        return None
    return number / 1000 if number > 1e11 else number   # Millisekunden (heute) oder Sekunden


def _step(stamps: list[float], fallback: float) -> float:
    gaps = [b - a for a, b in itertools.pairwise(stamps) if b > a]
    return float(statistics.median(gaps)) if gaps else fallback


def parse_dashboard(payload: Any, span: float) -> RouterHistory:
    """Wertet eine Antwort von ``aggregated-dashboard`` aus. Unbekannte oder kaputte Teile werden uebergangen."""
    data = payload.get('data', payload) if isinstance(payload, dict) else {}
    if isinstance(data, list):
        data = data[0] if data and isinstance(data[0], dict) else {}
    result = RouterHistory(step=300.0 if span <= DAY else 3600.0)
    if not isinstance(data, dict):
        return result
    stamps: list[float] = []
    groups = (data.get('wan_activity') or {}).get('activity_by_network_group') if isinstance(data.get('wan_activity'), dict) else None
    for group, block in (groups.items() if isinstance(groups, dict) else ()):
        index = wan_index(group)
        rows = block.get('history') if isinstance(block, dict) else None
        if index is None or not isinstance(rows, list):
            continue
        points: dict[float, RouterPoint] = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            ts = _seconds(row.get('timestamp'))
            down, up = _number(row.get('avg_rx_rate_bps')), _number(row.get('avg_tx_rate_bps'))
            if ts is None or down is None or up is None:
                continue
            points[ts] = RouterPoint(ts, down * 8, up * 8, _number(row.get('avg_latency_ms')), _number(row.get('avg_packet_loss_pct')))
        if points:
            result.points[index] = [points[t] for t in sorted(points)]
            stamps = stamps or sorted(points)
    details = (data.get('wan_history') or {}).get('wan_history_details') if isinstance(data.get('wan_history'), dict) else None
    for detail in details if isinstance(details, list) else ():
        if not isinstance(detail, dict):
            continue
        index = wan_index(detail.get('network_group'))
        rows = detail.get('health_history')
        if index is None or not isinstance(rows, list):
            continue
        for row in rows:
            ts = _seconds(row.get('timestamp')) if isinstance(row, dict) else None
            if ts is None:
                continue
            if row.get('wan_downtime') is True:
                result.downtime.setdefault(index, []).append(ts)
    # Die Merker fuer die Umschaltung (failover_wan_active, wan2_failover_active) werden noch nicht genutzt: an der
    # geprueften UDM gab es keine Umschaltung, die Zuordnung zur Leitung ist daher unbelegt.
    for spans in result.downtime.values():
        spans.sort()
    result.step = _step(stamps, result.step)
    return result


def runs(starts: list[float], step: float) -> list[tuple[float, float]]:
    """Aufeinanderfolgende Abschnitte zu Spannen zusammenfassen: [(Beginn, Ende), ...]."""
    spans: list[tuple[float, float]] = []
    for start in sorted(set(starts)):
        if spans and start <= spans[-1][1] + 1:
            spans[-1] = (spans[-1][0], start + step)
        else:
            spans.append((start, start + step))
    return spans
