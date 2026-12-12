"""Ratgeber gegen Bufferbloat und Live-Stauerkennung.

Smart Queues (fq_codel/CAKE) in UniFi halten den Ping auch bei voller Leitung niedrig, sind aber ab Werk aus.
Gute Startwerte liegen bei etwa 90 % der tatsaechlich gemessenen Leitung. Bei sehr schnellen Anschluessen
koennen Smart Queues je nach Modell Durchsatz kosten, deshalb gibt es nur eine Empfehlung, keinen Eingriff.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass

from .i18n import _

SHAPING_SHARE = 0.9
BAD_GRADES = ('C', 'D', 'F')


@dataclass(slots=True)
class Advice:
    needed: bool
    down_mbps: float
    up_mbps: float
    reason: str


def advise(grade: str | None, line_down_mbps: float, line_up_mbps: float, bloat_ms: float | None = None) -> Advice:
    """Empfehlung aus Note und gemessener Leitung (bereinigte Werte)."""
    down = round(line_down_mbps * SHAPING_SHARE / 5) * 5 if line_down_mbps >= 10 else round(line_down_mbps * SHAPING_SHARE, 1)
    up = round(line_up_mbps * SHAPING_SHARE / 5) * 5 if line_up_mbps >= 10 else round(line_up_mbps * SHAPING_SHARE, 1)
    if grade in BAD_GRADES:
        extra = _(' (+{m} ms unter Last)').format(m=f'{bloat_ms:.0f}') if bloat_ms is not None else ''
        return Advice(True, down, up, _('Note {g}{x}: Der Ping steigt stark, sobald die Leitung voll ist.').format(g=grade, x=extra))
    if grade in ('A+', 'A', 'B'):
        return Advice(False, down, up, _('Note {g}: Kein Handlungsbedarf.').format(g=grade))
    return Advice(False, down, up, _('Noch keine Bufferbloat-Messung. Bitte einen Speedtest starten.'))


@dataclass(slots=True)
class Congestion:
    kind: str           # upload, download, provider
    increase_ms: float


def baseline(rtts: list[float | None]) -> float | None:
    """Ruhe-Ping: das 10-%-Quantil der letzten Minuten, robust gegen Ausreisser."""
    values = sorted(r for r in rtts if r is not None)
    if len(values) < 20:
        return None
    return values[max(0, int(len(values) * 0.1) - 1)]


def diagnose(base: float | None, recent: list[float | None], down_ratio: float, up_ratio: float,
             threshold_ms: float = 60.0) -> Congestion | None:
    """Erkennt Stau: Ping deutlich ueber Ruhe und die Leitung voll (eigener Stau) oder fast leer (Anbieter)."""
    values = [r for r in recent if r is not None]
    if base is None or len(values) < 5:
        return None
    increase = statistics.median(values) - base
    if increase < threshold_ms:
        return None
    if up_ratio >= 0.85 and up_ratio >= down_ratio:
        return Congestion('upload', increase)
    if down_ratio >= 0.85:
        return Congestion('download', increase)
    if max(up_ratio, down_ratio) < 0.3:
        return Congestion('provider', increase)
    return None
