"""Formatvertrag: Testfaelle unter ``tests/contract`` gegen die Python-Fassung ausfuehren.

Jeder Fall ist eine JSON-Datei ``{"description", "input", "expected"}``. ``expected`` ist das, was jede Fassung der App
(heute Python, spaeter Rust) aus ``input`` machen muss. Die Regeln dazu stehen in ``docs/format``.

    python tools/contract.py            pruefen (wie tests/test_contract.py)
    python tools/contract.py --write    ``expected`` aus dem aktuellen Python-Code neu schreiben

``--write`` nur nach einer bewussten Formataenderung benutzen und die Aenderung in ``docs/format`` nachtragen.
"""
from __future__ import annotations

import base64
import json
import math
import os
import sqlite3
import sys
import tempfile
import time
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
CASES = ROOT / 'tests' / 'contract'
REL_TOL = 1e-9
ABS_TOL = 1e-6


# --- Bereiche -----------------------------------------------------------------------------------
def run_settings(data: dict[str, Any]) -> Any:
    from wanmonitor import config as cfg
    mode = data.get('mode', 'normalize')
    if mode == 'normalize':
        return cfg.normalize(data['raw'])
    if mode == 'export':
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'export.json'
            cfg.export_settings(data['config'], target)
            return json.loads(target.read_text(encoding='utf-8'))
    if mode == 'load_file':
        return _load_file(data)
    if mode == 'import':
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'import.json'
            source.write_text(json.dumps(data['file']), encoding='utf-8')
            result = cfg.import_settings(data['current'], source, allow_sharing=data.get('allow_sharing', True))
            return {k: result[k] for k in data['keys']}
    raise ValueError(mode)


def _load_file(data: dict[str, Any]) -> Any:
    """config.json mit genau diesen Bytes laden: Ergebnis und welche Dateien danach im Datenordner liegen."""
    import re

    from wanmonitor import config as cfg
    with tempfile.TemporaryDirectory() as folder:
        saved = os.environ.get('WANMON_DATA_DIR')
        os.environ['WANMON_DATA_DIR'] = folder
        try:
            (Path(folder) / 'config.json').write_bytes(base64.b64decode(data['file_b64']))
            loaded = cfg.load()
            files = sorted(re.sub(r'\d{8}-\d{6}(-\d+)?', 'ZEIT', p.name) for p in Path(folder).iterdir())
        finally:
            cfg._unread_config = False
            if saved is None:
                os.environ.pop('WANMON_DATA_DIR', None)
            else:
                os.environ['WANMON_DATA_DIR'] = saved
        return {'config': {k: loaded[k] for k in data['keys']}, 'files': files}


def run_theme(data: dict[str, Any]) -> Any:
    from wanmonitor import theme
    if 'builtin' in data:
        return theme.builtin(data['builtin']).to_dict()
    return theme.from_dict(data['raw'], data.get('fallback', 'UniFi')).to_dict()


def run_unifi(data: dict[str, Any]) -> Any:
    from unifi_core.client import UdmError, parse_integration_stats, pick_gateway, top_clients
    from unifi_core.parser import parse
    from unifi_core.stream import gateway_devices
    kind = data.get('kind', 'classic')
    if kind == 'classic':
        snapshot = parse(data['device'], data['health'], now=data['now'])
        return None if snapshot is None else asdict(snapshot)
    if kind == 'stream':
        return [gateway_devices(message) for message in data['messages']]
    if kind == 'integration':
        gateway = pick_gateway(data['devices'])
        try:
            snapshot = asdict(parse_integration_stats(data['statistics'], str(gateway.get('name') or '') if gateway else '', data['now']))
        except UdmError:
            snapshot = None
        return {'gateway_id': gateway.get('id') if gateway else None, 'snapshot': snapshot}
    if kind == 'clients':
        return top_clients(data['stat_sta'], data.get('limit', 10))
    raise ValueError(kind)


def run_updates(data: dict[str, Any]) -> Any:
    from wanmonitor import signing, updates
    kind = data['kind']
    if kind == 'parse_version':
        return [list(updates.parse_version(text)) for text in data['texts']]
    if kind == 'expected_hash':
        return {name: updates.expected_hash(data['sums'], name) for name in data['names']}
    if kind == 'release':
        saved = updates.__version__
        updates.__version__ = data['running_version']
        try:
            release = updates.parse_release(data['release'])
        finally:
            updates.__version__ = saved
        return None if release is None else asdict(release)
    if kind == 'signature':
        message = base64.b64decode(data['message_b64'])
        if data.get('trusted'):
            return signing.verify_trusted(message, data['signature_b64'])
        if 'keys' in data:   # wie der Updater (Signaturtext mit Rand-Leerraum), aber mit Testschluesseln
            return signing.verify_trusted(message, base64.b64decode(data['signature_file_b64']).decode('ascii'), tuple(data['keys']))
        return signing.verify(base64.b64decode(data['public_key_b64']), message, base64.b64decode(data['signature_b64']))
    raise ValueError(kind)


def run_logic(data: dict[str, Any]) -> Any:
    from wanmonitor.history import period_start
    from wanmonitor.i18n import set_language
    from wanmonitor.quality import bufferbloat_grade
    from wanmonitor.ui import widgets
    from wanmonitor.ui.top_clients import classify
    kind = data['kind']
    if kind == 'format':
        set_language(data['language'])
        try:
            out = {}
            for units in data['units']:
                out[units] = {'rate': [widgets.format_rate(v, units) for v in data['rates']],
                              'bytes': [widgets.format_bytes(v, units) for v in data['bytes']]}
            out['short'] = [widgets.format_short(v) for v in data['rates']]
            return out
        finally:
            set_language('de')
    if kind == 'bufferbloat':
        return [list(bufferbloat_grade(idle, loaded)) for idle, loaded in data['pairs']]
    if kind == 'period_start':
        return [period_start(day, date.fromisoformat(today)).isoformat() for day, today in data['pairs']]
    if kind == 'classify':
        return classify(data['clients'], data['reference_bps'], data['heavy_share'], data['heavy_min_bps'])
    if kind == 'tarif_report':
        from wanmonitor.report import evaluate
        with _tz(data['tz']):
            return {d: asdict(evaluate(data['tests'], data['plan'], d)) for d in ('down', 'up')}
    raise ValueError(kind)


def run_exporters(data: dict[str, Any]) -> Any:
    from wanmonitor import exporters
    return {'prometheus': exporters.prometheus_text(data['state']).splitlines(),
            'mqtt_state': json.loads(exporters.state_payload(data['state'])),
            'mqtt_discovery': [[topic, json.loads(payload)] for topic, payload in
                               exporters.discovery_messages(data['prefix'], data['state']['wans'])]}


def run_history(data: dict[str, Any]) -> Any:
    """Ablauf auf einer frischen Datenbank nachspielen. Tage zaehlen in Ortszeit; der Vertrag legt UTC fest."""
    from unifi_core.model import Snapshot, WanReading
    from wanmonitor.history import History
    with tempfile.TemporaryDirectory() as folder, _tz(data.get('tz', 'UTC')):
        path = Path(folder) / 'history.sqlite'
        if data.get('setup_sql'):
            db = sqlite3.connect(path)
            db.executescript(';'.join(data['setup_sql']))
            db.commit()
            db.close()
        history = History(path, days=data.get('days', 36500))
        results: dict[str, Any] = {}
        try:
            for step in data.get('steps', []):
                op = step['op']
                if op == 'add':
                    history.add(Snapshot(step['t'], [WanReading(**r) for r in step['readings']]))
                elif op == 'add_series':
                    for t in range(step['from'], step['to'], step['every']):
                        history.add(Snapshot(float(t), [WanReading(**r) for r in step['readings']]))
                elif op == 'open_event':
                    results.setdefault('event_ids', []).append(
                        history.open_event(step['wan'], step['kind'], step['start'], step.get('detail', ''), step.get('end')))
                elif op == 'close_event':
                    history.close_event(step['id'], step['end'])
                elif op == 'break_continuity':
                    history.break_continuity(step['router_key'])
                elif op == 'add_quality':
                    history.add_quality(step['t'], step.get('rtt'), step.get('jitter'), step['loss'])
                elif op == 'add_consumers':
                    history.add_consumers(step['t'], step['amounts'])
                elif op == 'flush':
                    history.flush()
                else:
                    raise ValueError(op)
            history.flush()
            queries = {}
            for name, q in data.get('queries', {}).items():
                kind = q['query']
                if kind == 'availability':
                    queries[name] = history.availability(q['wan'], q['since'], q['until'])
                elif kind == 'series':
                    queries[name] = [list(r) for r in history.series(q['wan'], q['since'], q['step'])]
                elif kind == 'peaks':
                    queries[name] = list(history.peaks(q['wan'], q['since']))
                elif kind == 'period_volume':
                    total, start = history.period_volume(q['wan'], q['billing_day'], date.fromisoformat(q['today']))
                    queries[name] = [total, start.isoformat()]
                elif kind == 'speedtests':
                    queries[name] = history.speedtests(q['since'], q['until'])
                elif kind == 'events':
                    queries[name] = [list(asdict(e).values()) for e in history.events(q['since'], q['until'])]
                elif kind == 'top_consumers':
                    queries[name] = [list(r) for r in history.top_consumers(q['since'], q.get('limit', 5))]
                elif kind == 'quality_series':
                    queries[name] = [list(r) for r in history.quality_series(q['since'])]
                elif kind == 'wan_indexes':
                    queries[name] = history.wan_indexes()
                elif kind in ('export_samples_csv', 'export_events_csv'):
                    target = Path(folder) / 'export.csv'
                    getattr(history, kind)(target)
                    queries[name] = target.read_bytes().decode('utf-8')
                else:
                    raise ValueError(kind)
            results['queries'] = queries
            results['tables'] = _dump(history.db)
        finally:
            history.close()
        return results


def _dump(db: sqlite3.Connection) -> dict[str, list[list[Any]]]:
    order = {'samples': 'wan, ts', 'events': 'id', 'observed': 'day, wan', 'volume': 'day, wan',
             'quality': 'ts', 'consumers': 'day, name'}
    out = {}
    for table, key in order.items():
        columns = [r[1] for r in db.execute(f'PRAGMA table_info({table})')]
        rows = db.execute(f'SELECT {", ".join(chr(34) + c + chr(34) for c in columns)} FROM {table} ORDER BY {key}').fetchall()  # noqa: S608
        out[table] = [columns, *[list(r) for r in rows]]
    return out


class _tz:
    """Ortszeit fuer die Dauer eines Falls festlegen (nur wo time.tzset existiert, also nicht unter Windows)."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __enter__(self):
        self.saved = os.environ.get('TZ')
        os.environ['TZ'] = self.name
        time.tzset()

    def __exit__(self, *exc):
        if self.saved is None:
            os.environ.pop('TZ', None)
        else:
            os.environ['TZ'] = self.saved
        time.tzset()


AREAS = {'settings': run_settings, 'theme': run_theme, 'unifi': run_unifi, 'updates': run_updates,
         'logic': run_logic, 'exporters': run_exporters, 'history': run_history}
def needs_tzset(path: Path) -> bool:
    """Faelle mit Kalendertagen in Ortszeit: der Verlauf und alles mit ``tz`` in der Eingabe."""
    if path.parent.name == 'history':
        return True
    return 'tz' in json.loads(path.read_text(encoding='utf-8'))['input']


# --- Vergleich ----------------------------------------------------------------------------------
def normalize_json(value: Any) -> Any:
    """Wie JSON es speichert: Tupel werden Listen, Schluessel Text."""
    return json.loads(json.dumps(value, ensure_ascii=False))


def differences(expected: Any, actual: Any, path: str = '$') -> list[str]:
    if isinstance(expected, bool) or isinstance(actual, bool):
        return [] if expected is actual else [f'{path}: erwartet {expected!r}, bekommen {actual!r}']
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if math.isclose(expected, actual, rel_tol=REL_TOL, abs_tol=ABS_TOL):
            return []
        return [f'{path}: erwartet {expected!r}, bekommen {actual!r}']
    if isinstance(expected, dict) and isinstance(actual, dict):
        out = [f'{path}: Schluessel {k!r} fehlt' for k in expected if k not in actual]
        out += [f'{path}: Schluessel {k!r} zu viel' for k in actual if k not in expected]
        for key in expected:
            if key in actual:
                out += differences(expected[key], actual[key], f'{path}.{key}')
        return out
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            return [f'{path}: Laenge {len(expected)} erwartet, {len(actual)} bekommen']
        out = []
        for i, (e, a) in enumerate(zip(expected, actual, strict=True)):
            out += differences(e, a, f'{path}[{i}]')
        return out
    return [] if expected == actual else [f'{path}: erwartet {expected!r}, bekommen {actual!r}']


def case_files() -> list[Path]:
    return sorted(CASES.glob('*/*.json'))


def run_case(path: Path) -> Any:
    case = json.loads(path.read_text(encoding='utf-8'))
    return normalize_json(AREAS[path.parent.name](case['input']))


def main(argv: list[str]) -> int:
    write = '--write' in argv
    failed = 0
    for path in case_files():
        if needs_tzset(path) and not hasattr(time, 'tzset'):
            print(f'uebersprungen (kein tzset): {path.relative_to(ROOT)}')
            continue
        case = json.loads(path.read_text(encoding='utf-8'))
        actual = run_case(path)
        if write:
            case['expected'] = actual
            path.write_text(json.dumps(case, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
            continue
        diff = differences(case.get('expected'), actual)
        if diff:
            failed += 1
            print(f'FEHLER {path.relative_to(ROOT)}')
            for line in diff[:20]:
                print('   ', line)
    print(f'{len(case_files())} Faelle, {failed} Fehler' + (' (expected neu geschrieben)' if write else ''))
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
