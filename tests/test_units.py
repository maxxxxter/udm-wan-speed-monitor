from wanmonitor import config as cfg
from wanmonitor.i18n import set_language
from wanmonitor.ui import widgets as w


def setup_function():
    set_language('en')


def test_every_unit_is_selectable_and_labeled():
    assert set(cfg.CHOICES['units']) == set(w.UNIT_SPECS) == set(w.UNIT_LABELS)
    for code in w.UNIT_SPECS:
        assert cfg.normalize({'units': code})['units'] == code


def test_formats():
    assert w.format_rate(250e6, 'bits') == '250 Mbit/s'
    assert w.format_rate(1.5e9, 'bps') == '1.50 Gbps'
    assert w.format_rate(1.5e9, 'mbit') == '1,500 Mbit/s'
    assert w.format_rate(250e6, 'gbit') == '0.25 Gbit/s'
    assert w.format_rate(800e6, 'bytes') == '100 MB/s'
    assert w.format_rate(800e6, 'mbyte') == '100 MB/s'
    assert w.format_rate(8 * 1024 * 1024 * 50, 'bytes_bin') == '50.0 MiB/s'
    assert w.format_rate(100e6, 'gbit', 0) == '0.10 Gbit/s'  # kleine Werte nicht auf 0 runden
    assert w.format_rate(1e9, 'gbit', 0) == '1 Gbit/s'
    assert w.format_rate(None, 'bits') == '--'


def test_default_units_drive_volume_and_axis():
    w.set_default_units('bytes_bin')
    assert w.format_rate(8 * 1024) == '1.00 KiB/s'
    assert w.format_bytes(2 * 1024 ** 3) == '2.0 GiB'
    w.set_default_units('nonsense')
    assert w.default_units() == 'bits'
    assert w.format_bytes(2e9) == '2.0 GB'


def teardown_function():
    set_language('de')
    w.set_default_units('bits')
