"""Wochenbericht: Verfuegbarkeit, Ausfaelle, Qualitaet, Speedtests, Datenmenge, Grossverbraucher und Stosszeiten."""
from __future__ import annotations

import html
import statistics
import time
from dataclasses import dataclass, field
from datetime import datetime
from datetime import time as dtime

from . import APP_NAME, __version__
from .extras import weekly_profile, worst_hours
from .i18n import _, number
from .ui.widgets import format_bytes, format_duration

DAY_KEYS = ('Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So')


@dataclass
class WanWeek:
    name: str
    availability: float | None
    outages: int
    longest: float
    volume: float
    tests: int
    down_avg: float | None
    plan_down: float


@dataclass
class Week:
    since: float
    until: float
    wans: list[WanWeek] = field(default_factory=list)
    rtt: float | None = None
    jitter: float | None = None
    loss: float | None = None
    consumers: list[tuple[str, float]] = field(default_factory=list)
    busy: list[tuple[int, int, float]] = field(default_factory=list)

    def summary(self) -> str:
        parts = []
        for w in self.wans:
            avail = '--' if w.availability is None else f'{number(w.availability, 2)} %'
            parts.append(_('{n}: {a} verfügbar, {o} Ausfälle').format(n=w.name, a=avail, o=w.outages))
        if self.rtt is not None:
            parts.append(_('Ping Ø {p} ms, Verlust {l} %').format(p=f'{self.rtt:.0f}', l=number(self.loss or 0, 1)))
        return ' · '.join(parts)


def midnight(ts: float) -> float:
    """Beginn des Kalendertags (Ortszeit), in den `ts` faellt."""
    return datetime.combine(datetime.fromtimestamp(ts).date(), dtime.min).timestamp()


def auto_period(last: float, now: float) -> tuple[float, float] | None:
    """Zeitraum fuer den automatischen Bericht: vom Ende des vorigen Berichts bis heute 0 Uhr, also nur
    abgeschlossene Tage. Faellig, sobald seit dem vorigen Ende sieben Kalendertage um sind. War die App
    laenger aus, wird der naechste Bericht entsprechend laenger; so schliessen die Berichte lueckenlos an."""
    until = midnight(now)
    if (datetime.fromtimestamp(until).date() - datetime.fromtimestamp(last).date()).days < 7:
        return None
    return last, until


def build(history, config: dict, wans: list[int], label, now: float | None = None,
          period: tuple[float, float] | None = None) -> Week:
    """Bericht fuer `period` (automatisch, siehe auto_period) oder, von Hand, fuer heute und die sechs Tage davor
    ab 0 Uhr. Das Volumen gibt es nur je Kalendertag, darum beginnen die Zeitraeume an Tagesgrenzen."""
    if period is not None:
        since, until = period
    else:
        until = now or time.time()
        since = midnight(until) - 6 * 86400
        since = midnight(since + 12 * 3600)   # Zeitumstellung: sicher auf 0 Uhr des richtigen Tages
    first_day = datetime.fromtimestamp(since).date()
    last_day = datetime.fromtimestamp(until - 1).date()
    days = max(1, (last_day - first_day).days + 1)
    week = Week(since, until)
    events = history.events(since, until)
    tests = history.speedtests(since, until)
    for wan in wans:
        outages = [e for e in events if e.wan == wan and e.kind == 'offline']
        mine = [t for t in tests if t['wan'] == wan]
        down = [max(float(t['down']), float(t.get('line_down') or 0)) for t in mine]
        volume = sum(d + u for _day, d, u in history.daily_volume(wan, days, last_day))
        plan = float(config.get('plans', {}).get(str(wan), {}).get('down') or 0)
        week.wans.append(WanWeek(label(wan), history.availability(wan, since, until), len(outages),
                                 max((e.duration or 0 for e in outages), default=0.0), volume, len(mine),
                                 statistics.fmean(down) if down else None, plan))
    quality = history.quality_series(since, until)
    rtts = [r[1] for r in quality if r[1] is not None]
    jit = [r[2] for r in quality if r[2] is not None]
    if rtts:
        week.rtt, week.jitter, week.loss = statistics.fmean(rtts), (statistics.fmean(jit) if jit else None), statistics.fmean(r[3] for r in quality)
    week.consumers = history.top_consumers(since, until=until)
    week.busy = worst_hours(weekly_profile([(r[0], r[1]) for r in quality]))
    return week


def render_html(week: Week) -> str:
    esc = html.escape
    day = lambda ts: datetime.fromtimestamp(ts).strftime('%d.%m.%Y')  # noqa: E731
    rows = ''
    for w in week.wans:
        avail = '–' if w.availability is None else f'{number(w.availability, 2)} %'
        share = f' ({w.down_avg / w.plan_down * 100:.0f} % vom Tarif)' if w.plan_down and w.down_avg is not None else ''
        speed = '–' if w.down_avg is None else f'{w.down_avg:.0f} Mbit/s{share}'
        rows += (f'<tr><td>{esc(w.name)}</td><td>{avail}</td><td>{w.outages}</td><td>{format_duration(w.longest) if w.outages else "–"}</td>'
                 f'<td>{format_bytes(w.volume)}</td><td>{w.tests}</td><td>{esc(speed)}</td></tr>')
    quality = ('<p>Noch keine Qualitätsmessung.</p>' if week.rtt is None else
               f'<p>Ping Ø <b>{week.rtt:.0f} ms</b> · Jitter Ø <b>{(week.jitter or 0):.0f} ms</b> · '
               f'Paketverlust Ø <b>{number(week.loss or 0, 2)} %</b></p>')
    busy = ''.join(f'<li>{_(DAY_KEYS[d])} {h:02d}–{(h + 1) % 24:02d} Uhr: Ping Ø {v:.0f} ms</li>' for d, h, v in week.busy)
    consumers = ''.join(f'<tr><td>{esc(n)}</td><td>{format_bytes(b)}</td></tr>' for n, b in week.consumers)
    return f'''<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><title>Wochenbericht {day(week.until - 1)}</title>
<style>body{{font:14px/1.5 "Segoe UI",Arial,sans-serif;color:#1b2430;max-width:860px;margin:32px auto;padding:0 20px}}
h1{{font-size:22px;margin:0}}h2{{font-size:17px;margin-top:26px}}table{{border-collapse:collapse;width:100%}}
th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid #dde3eb;font-variant-numeric:tabular-nums}}th{{background:#f3f6fa}}
small{{color:#6b7787}}</style></head><body>
<h1>Wochenbericht</h1><small>{day(week.since)} bis {day(week.until - 1)} · {esc(APP_NAME)} {__version__}</small>
<h2>Leitungen</h2><table><tr><th>Leitung</th><th>Verfügbar</th><th>Ausfälle</th><th>Längster</th><th>Datenmenge</th>
<th>Speedtests</th><th>Download Ø</th></tr>{rows}</table>
<h2>Qualität</h2>{quality}
{f"<h2>Stoßzeiten</h2><p>Hier war der Ping am höchsten:</p><ul>{busy}</ul>" if busy else ""}
{f"<h2>Größte Verbraucher</h2><table><tr><th>Gerät</th><th>Datenmenge (geschätzt)</th></tr>{consumers}</table>" if consumers else ""}
<p><small>Gezählt wird, solange die App läuft; Lücken füllt der Verlauf des Routers, falls eingeschaltet.
Datenmengen sind aus Mittelwerten geschätzt.</small></p>
</body></html>'''
