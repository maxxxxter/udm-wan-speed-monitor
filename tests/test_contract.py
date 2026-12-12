"""Formatvertrag fuer spaetere Fassungen (Rust 3.0): jeder Fall unter tests/contract muss genau so herauskommen."""
import json
import time

import pytest

from tools import contract

CASES = contract.case_files()


def test_every_area_has_cases():
    assert {p.parent.name for p in CASES} == set(contract.AREAS)


@pytest.mark.parametrize('path', CASES, ids=lambda p: f'{p.parent.name}/{p.stem}')
def test_case(path):
    if path.parent.name in contract.NEEDS_TZSET and not hasattr(time, 'tzset'):
        pytest.skip('Ortszeit laesst sich hier nicht auf UTC stellen (Windows); laeuft unter Linux')
    case = json.loads(path.read_text(encoding='utf-8'))
    assert set(case) == {'description', 'input', 'expected'}
    diff = contract.differences(case['expected'], contract.run_case(path))
    assert not diff, '\n'.join(diff[:20])


def test_comparison_is_strict_about_types_and_tolerant_about_rounding():
    assert contract.differences({'a': [1.0, True]}, {'a': [1.0 + 1e-12, True]}) == []
    assert contract.differences(True, 1)
    assert contract.differences({'a': 1}, {'a': 1, 'b': 2})
    assert contract.differences([1, 2], [1])


# --- Die Beschreibung in docs/format muss zum Code passen -----------------------------------------
DOCS = contract.ROOT / 'docs' / 'format'


def _doc(name):
    return (DOCS / name).read_text(encoding='utf-8')


def test_every_setting_is_documented():
    from wanmonitor import config as cfg
    text = _doc('einstellungen.md')
    missing = [k for k in [*cfg.DEFAULTS, *cfg.ROUTER_FIELDS] if f'`{k}`' not in text]
    assert not missing, missing


def test_every_theme_field_and_color_is_documented():
    from dataclasses import fields

    from wanmonitor import theme
    text = _doc('themes.md')
    names = [f.name for f in fields(theme.Theme) if f.name != 'builtin'] + [key for key, _, _ in theme.COLOR_TOKENS]
    assert not [n for n in names if f'`{n}`' not in text]
    assert all(f'`{name}`' in text for name in theme.PRESETS)
    assert all(font in text for font in theme.FONTS)


def test_history_schema_is_documented(tmp_path):
    import re

    from wanmonitor.history import History
    history = History(tmp_path / 'h.sqlite')
    text = re.sub(r'\s+', ' ', _doc('verlauf.md'))
    try:
        for (table,) in history.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"):
            assert f'CREATE TABLE {table} (' in text, table
            for column in [r[1] for r in history.db.execute(f'PRAGMA table_info({table})')]:
                assert column in text, (table, column)
    finally:
        history.close()


def test_metrics_and_trusted_keys_are_documented():
    import re

    from wanmonitor import signing
    text = _doc('schnittstellen.md')
    source = (contract.ROOT / 'wanmonitor' / 'exporters.py').read_text(encoding='utf-8')
    for metric in set(re.findall(r"metric\('(\w+)'", source)):
        assert metric in text, metric
    assert all(key in _doc('updates.md') for key in signing.TRUSTED_KEYS)
