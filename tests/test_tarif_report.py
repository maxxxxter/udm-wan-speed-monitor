"""Tarifbericht zeigt Speedtest allein und bereinigt, keine Entwarnung ohne Vertragswerte (Codex B1, B10)."""
from __future__ import annotations

from datetime import datetime

from wanmonitor import report


def _ts(day, hour):
    return datetime(2026, 12, day, hour).timestamp()


def test_measured_and_corrected_are_both_evaluated():
    # 70 im Test, Spitze 99 am WAN: bereinigt erfuellt, allein nicht
    tests = [{'time': _ts(d, 8), 'down': 70, 'line_down': 99, 'up': 10} for d in (1, 2, 3)]
    plan = {'down': 100}
    assert report.evaluate(tests, plan, 'down').criteria[0].passed is True
    measured = report.evaluate(tests, plan, 'down', corrected=False)
    assert measured.criteria[0].passed is False
    css, text = report.verdict(plan, 'down', measured, report.evaluate(tests, plan, 'down'))
    assert css == 'warn' and 'nur im reinen Speedtest' in text
    html = report.render_html('WAN', tests, plan, _ts(1, 0), _ts(4, 0))
    assert 'Speedtest allein' in html and 'Bereinigt' in html and 'nur im reinen Speedtest' in html


def test_no_contract_values_is_not_an_all_clear():
    tests = [{'time': _ts(d, 8), 'down': 5, 'up': 1} for d in (1, 2, 3)]
    html = report.render_html('WAN', tests, {}, _ts(1, 0), _ts(4, 0))
    assert 'Keine Abweichung erkennbar' not in html
    assert html.count('keine Vertragswerte eingetragen') == 2


def test_verdict_cases():
    plan = {'down': 1000, 'down_normal': 800, 'down_min': 500}
    good = [{'time': _ts(d, h), 'down': 950, 'up': 50} for d in (1, 2, 3) for h in (8, 20)]
    bad = [{'time': _ts(d, h), 'down': 450, 'up': 50} for d in (1, 2, 3) for h in (8, 20)]
    ok = report.evaluate(good, plan, 'down', corrected=False)
    assert report.verdict(plan, 'down', ok, None)[0] == 'ok'
    dev = report.evaluate(bad, plan, 'down', corrected=False)
    assert report.verdict(plan, 'down', dev, report.evaluate(bad, plan, 'down'))[0] == 'bad'
    one_day = [{'time': _ts(1, 8), 'down': 950, 'up': 50}]
    few = report.evaluate(one_day, {'down': 1000}, 'down', corrected=False)
    assert report.verdict({'down': 1000}, 'down', few, None)[1].startswith('Noch nicht prüfbar')


def test_without_corrected_tests_single_column():
    tests = [{'time': _ts(d, 8), 'down': 950, 'up': 50} for d in (1, 2)]
    html = report.render_html('WAN', tests, {'down': 1000}, _ts(1, 0), _ts(3, 0))
    assert '<th>Speedtest allein</th>' not in html and '<th>Ergebnis</th>' in html
