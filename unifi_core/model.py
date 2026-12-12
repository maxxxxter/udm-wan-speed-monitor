"""Datenmodell: Messwerte je WAN und eine Momentaufnahme aller WANs."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class WanReading:
    index: int                      # 1, 2, 3 ...
    down_bps: float = 0.0
    up_bps: float = 0.0
    latency_ms: float | None = None
    online: bool | None = None      # None = unbekannt
    active: bool | None = None      # traegt gerade den Internetverkehr
    ip: str = ''
    isp: str = ''
    source: str = ''

    @property
    def name(self) -> str:
        return f'WAN {self.index}'


@dataclass(slots=True)
class Snapshot:
    timestamp: float
    readings: list[WanReading] = field(default_factory=list)
    gateway: str = ''

    def get(self, index: int) -> WanReading | None:
        for reading in self.readings:
            if reading.index == index:
                return reading
        return None

    @property
    def active_index(self) -> int | None:
        for reading in self.readings:
            if reading.active:
                return reading.index
        return None
