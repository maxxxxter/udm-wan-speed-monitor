"""Verzeichnis der Module: jede Funktion schaltet eine vorhandene Einstellung, Voraussetzungen gehen mit."""
from wanmonitor import config as cfg
from wanmonitor.modules import FEATURES, MODULES, linked_changes


def test_registry_points_to_real_settings():
    keys = [f.key for m in MODULES for f in m.features]
    assert len(keys) == len(set(keys))
    for f in FEATURES.values():
        assert isinstance(cfg.DEFAULTS[f.key], bool), f.key
        assert not f.needs or f.needs in FEATURES
        assert not f.setup or (isinstance(cfg.DEFAULTS[f.setup], str) and f.setup_hint)


def test_default_settings_have_no_switch_without_its_requirement():
    for f in FEATURES.values():
        if cfg.DEFAULTS[f.key] and f.needs:
            assert cfg.DEFAULTS[f.needs], f.key


def test_linked_changes():
    state = dict.fromkeys(FEATURES, False)
    assert linked_changes('call_light', True, state) == {'quality_enabled': True}
    state.update(quality_enabled=True, call_light=True)
    assert linked_changes('failover_measure', True, state) == {}
    assert linked_changes('quality_enabled', False, state) == {'call_light': False}
    assert linked_changes('call_light', False, state) == {}


def test_feature_pages_exist():
    import pytest
    pytest.importorskip('tkinter')
    from wanmonitor.ui.settings import PAGES
    assert {f.page for f in FEATURES.values()} <= {key for key, _label in PAGES}
