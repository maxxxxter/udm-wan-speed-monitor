"""Tarif-Bericht: Vorab-Check nach den Kriterien der Bundesnetzagentur (Festnetz, Allgemeinverfuegung 2021).

Wichtig: Rechtlich zaehlt nur das Messprotokoll der Desktop-App von breitbandmessung.de.
Dieser Bericht nutzt die Speedtests der UDM und zeigt, ob sich eine offizielle Messkampagne lohnt.

Kriterien (je Richtung, Werte aus dem Vertrag):
  1. Maximal: an mindestens 2 Messtagen jeweils einmal 90 % der maximalen Geschwindigkeit erreicht
  2. Normal: in mindestens 90 % der Messungen die normalerweise verfuegbare Geschwindigkeit erreicht
  3. Minimal: an hoechstens einem Messtag die minimale Geschwindigkeit unterschritten

Der Bericht zeigt beide Werte: den reinen Speedtest und den um fremden Verkehr bereinigten Wert (Spitze am
WAN-Anschluss waehrend des Tests). Der bereinigte Wert kann zu hoch liegen, wenn fremder Verkehr und Test sich
nicht einfach addieren; der reine Speedtest zu niedrig, wenn andere Geraete die Leitung belegt haben. Das Urteil
nennt deshalb getrennt, ob eine Abweichung in beiden oder nur im reinen Speedtest auftritt.
"""
from __future__ import annotations

import html
from dataclasses import dataclass, field
from datetime import datetime

from . import APP_NAME, __version__


@dataclass(slots=True)
class Criterion:
    name: str
    target: float | None        # Mbit/s laut Vertrag, None = nicht eingetragen
    passed: bool | None         # None = nicht pruefbar
    detail: str


@dataclass(slots=True)
class DirectionResult:
    direction: str
    criteria: list[Criterion] = field(default_factory=list)

    @property
    def deviation(self) -> bool:
        return any(c.passed is False for c in self.criteria)


def line_value(test: dict, direction: str, corrected: bool = True) -> float:
    """Bereinigter Wert: Kapazitaet der ganzen Leitung (Speedtest plus fremder Verkehr), sonst das Speedtest-Ergebnis.
    ``corrected=False``: nur das Ergebnis des Speedtests."""
    measured = float(test.get(direction) or 0)
    return max(measured, float(test.get(f'line_{direction}') or 0)) if corrected else measured


def has_targets(plan: dict, direction: str) -> bool:
    """Ist fuer diese Richtung mindestens ein Vertragswert eingetragen?"""
    return any(plan.get(key) for key in (direction, f'{direction}_normal', f'{direction}_min'))


def verdict(plan: dict, direction: str, measured: DirectionResult, corrected: DirectionResult | None) -> tuple[str, str]:
    """(Klasse, Text) des Urteils. Ohne Vertragswerte keine Entwarnung; bereinigt und unbereinigt getrennt."""
    if not has_targets(plan, direction):
        return 'na', 'Nicht prüfbar: keine Vertragswerte eingetragen (Einstellungen › Tarif).'
    if all(c.passed is None for c in measured.criteria):
        return 'na', 'Noch nicht prüfbar: zu wenige Speedtests oder Messtage.'
    if corrected is None or corrected.deviation == measured.deviation:
        if measured.deviation:
            return 'bad', 'Abweichung wahrscheinlich. Eine offizielle Messung mit breitbandmessung.de lohnt sich.'
        return 'ok', 'Keine Abweichung erkennbar.'
    if measured.deviation:
        return 'warn', ('Abweichung nur im reinen Speedtest. Während der Tests lief Verkehr anderer Geräte; ob die Leitung '
                        'wirklich zu langsam ist, zeigt eine offizielle Messung, bei der die anderen Geräte pausieren.')
    return 'warn', 'Abweichung nur im bereinigten Wert. Bitte die einzelnen Messungen unten prüfen.'


def evaluate(tests: list[dict], plan: dict, direction: str, corrected: bool = True) -> DirectionResult:
    """``tests``: Speedtests mit ``time`` und ``down``/``up`` in Mbit/s. ``plan``: down, down_normal, down_min, up, ...
    ``corrected=False`` wertet nur das Ergebnis des Speedtests, ohne die Spitze am WAN-Anschluss."""
    result = DirectionResult(direction)
    values = [(datetime.fromtimestamp(t['time']).date(), line_value(t, direction, corrected))
              for t in tests if t.get(direction) is not None]
    days: dict = {}
    for day, value in values:
        days.setdefault(day, []).append(value)
    maximum, normal, minimum = plan.get(direction), plan.get(f'{direction}_normal'), plan.get(f'{direction}_min')

    if maximum:
        good_days = [d for d, v in days.items() if max(v) >= 0.9 * maximum]
        passed = None if len(days) < 2 else len(good_days) >= 2
        result.criteria.append(Criterion('Maximal', maximum, passed,
                                         f'{len(good_days)} von {len(days)} Tagen mit mindestens 90 % ({0.9 * maximum:.0f} Mbit/s)'))
    else:
        result.criteria.append(Criterion('Maximal', None, None, 'nicht eingetragen'))
    if normal:
        reached = sum(1 for _d, v in values if v >= normal)
        share = 100.0 * reached / len(values) if values else 0.0
        result.criteria.append(Criterion('Normal', normal, None if not values else share >= 90.0,
                                         f'{reached} von {len(values)} Messungen erreicht ({share:.0f} %, nötig 90 %)'))
    else:
        result.criteria.append(Criterion('Normal', None, None, 'nicht eingetragen'))
    if minimum:
        bad_days = [d for d, v in days.items() if min(v) < minimum]
        result.criteria.append(Criterion('Minimal', minimum, None if not days else len(bad_days) < 2,
                                         f'an {len(bad_days)} von {len(days)} Tagen unterschritten (erlaubt: höchstens 1)'))
    else:
        result.criteria.append(Criterion('Minimal', None, None, 'nicht eingetragen'))
    return result


def render_html(wan_name: str, all_tests: list[dict], plan: dict, since: float, until: float) -> str:
    """Eigenstaendige HTML-Seite, die sich im Browser als PDF drucken laesst. Belastete Messungen zaehlen nicht."""
    esc = html.escape
    tests = all_tests
    corrected = sum(1 for t in all_tests if t.get('line_down'))
    corrected_note = f', davon {corrected} um fremden Verkehr bereinigt' if corrected else ''
    fmt_day = lambda ts: datetime.fromtimestamp(ts).strftime('%d.%m.%Y')  # noqa: E731
    sections = []
    marks = {True: ('ok', 'erfüllt'), False: ('bad', 'nicht erfüllt'), None: ('na', 'nicht prüfbar')}

    def cell(c: Criterion) -> str:
        css, text = marks[c.passed]
        return f'<td class="{css}">{text}</td>'

    for direction, label in (('down', 'Download'), ('up', 'Upload')):
        measured = evaluate(tests, plan, direction, corrected=False)
        both = any(t.get(f'line_{direction}') for t in tests)
        fixed = evaluate(tests, plan, direction) if both else None
        if fixed is None:
            head = '<tr><th>Kriterium</th><th>Vertrag</th><th>Ergebnis</th><th>Details</th></tr>'
            rows = ''.join(f'<tr><td>{esc(c.name)}</td><td>{"–" if c.target is None else f"{c.target:g} Mbit/s"}</td>'
                           f'{cell(c)}<td>{esc(c.detail)}</td></tr>' for c in measured.criteria)
        else:
            head = ('<tr><th>Kriterium</th><th>Vertrag</th><th>Speedtest allein</th><th>Bereinigt</th>'
                    '<th>Details (Speedtest allein · bereinigt)</th></tr>')
            rows = ''.join(f'<tr><td>{esc(m.name)}</td><td>{"–" if m.target is None else f"{m.target:g} Mbit/s"}</td>'
                           f'{cell(m)}{cell(f)}<td>{esc(m.detail)}<br><small>{esc(f.detail)}</small></td></tr>'
                           for m, f in zip(measured.criteria, fixed.criteria, strict=True))
        css, text = verdict(plan, direction, measured, fixed)
        sections.append(f'<h2>{label}</h2><table>{head}{rows}</table><p class="{css}"><b>{esc(text)}</b></p>')
    def test_row(t: dict) -> str:
        latency = '' if t.get('latency') is None else f"{float(t['latency']):.0f}"
        when = datetime.fromtimestamp(t['time']).strftime('%d.%m.%Y %H:%M')
        line = f"{line_value(t, 'down'):.1f}" if t.get('line_down') else ''
        others = esc(', '.join(t.get('others') or [])) if t.get('line_down') else ''
        return (f"<tr><td>{when}</td><td>{float(t['down']):.1f}</td><td>{line}</td><td>{float(t.get('up') or 0):.1f}</td>"
                f"<td>{latency}</td><td>{esc(str(t.get('grade') or ''))}</td><td>{others}</td></tr>")

    test_rows = ''.join(test_row(t) for t in all_tests)
    return f'''<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><title>Tarif-Bericht {esc(wan_name)}</title>
<style>body{{font:14px/1.5 "Segoe UI",Arial,sans-serif;color:#1b2430;max-width:900px;margin:32px auto;padding:0 20px}}
h1{{font-size:22px;margin:0}}h2{{font-size:17px;margin-top:28px}}table{{border-collapse:collapse;width:100%;margin-top:8px}}
th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid #dde3eb;font-variant-numeric:tabular-nums}}th{{background:#f3f6fa}}
.ok{{color:#0a7d32}}.bad{{color:#c62828}}.warn{{color:#a15c00}}.na{{color:#6b7787}}
.note{{background:#fff8e6;border:1px solid #f2d48a;padding:10px 14px;border-radius:6px}}
small{{color:#6b7787}}@media print{{body{{margin:0}}}}</style></head><body>
<h1>Tarif-Bericht: {esc(wan_name)}</h1>
<small>Zeitraum {fmt_day(since)} bis {fmt_day(until)} · {len(tests)} Speedtests{corrected_note} · erstellt mit {esc(APP_NAME)} {__version__}</small>
<p class="note">Vorab-Check nach den Kriterien der Bundesnetzagentur. Rechtlich verbindlich ist nur ein Messprotokoll der
Desktop-App von <b>breitbandmessung.de</b> (30 Messungen an 3 Tagen, per LAN-Kabel). Die Werte hier stammen vom Speedtest
der UniFi-Konsole und zeigen, ob sich diese offizielle Messung lohnt.</p>
{''.join(sections)}
<h2>Alle Messungen</h2><table><tr><th>Zeit</th><th>Speedtest ↓</th><th>Leitung gesamt ↓</th><th>Upload</th><th>Ping ms</th>
<th>Bufferbloat</th><th>Fremder Verkehr durch</th></tr>{test_rows}</table>
<p><small>Alle Werte in Mbit/s. „Leitung gesamt“ ist die Spitze am WAN-Anschluss der UDM während des Tests: Speedtest plus
Verkehr anderer Geräte. Die Auswertung zeigt beide Werte: „Speedtest allein“ kann zu niedrig liegen, weil andere Geräte
mitgenutzt haben; „bereinigt“ kann zu hoch liegen, weil sich Test und fremder Verkehr nicht einfach addieren.</small></p>
</body></html>'''
