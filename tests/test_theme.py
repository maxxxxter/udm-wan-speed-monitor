import json

from wanmonitor import theme as th


def test_presets_are_complete_and_readable():
    for name in th.PRESETS:
        t = th.builtin(name)
        for key, _, _ in th.COLOR_TOKENS:
            assert th.HEX.match(t.color(key)), (name, key)
        assert th.contrast(t.color('text'), t.color('card')) >= 4.5, name


def test_roundtrip():
    t = th.builtin('Terminal')
    t.radius = 3
    again = th.from_json(t.to_json())
    assert again.to_dict() == t.to_dict()


def test_hostile_import_is_sanitized():
    data = {'name': '../../evil<script>', 'colors': {'text': 'red; rm -rf', 'down': '#ABCDEF', 'unknown': '#000000'},
            'radius': 9999, 'opacity': -1, 'font': 'Comic Sans; x', 'graph_style': 'explode', '__class__': 'x'}
    t = th.from_dict(data)
    assert '/' not in t.name and '<' not in t.name
    assert t.color('text') == th.builtin(th.DEFAULT_THEME).color('text')
    assert t.color('down') == '#abcdef'
    assert 'unknown' not in t.colors
    assert t.radius == 24 and t.opacity == 0.5
    assert t.font in th.FONTS and t.graph_style in th.GRAPH_STYLES


def test_contrast_warning():
    t = th.builtin('Neon')
    t.colors['text'] = t.colors['card']
    assert th.contrast_warnings(t)


def test_library_save_import_export_delete(tmp_path):
    lib = th.ThemeLibrary(tmp_path)
    t = th.builtin('Neon')
    t.name = 'Mein Theme'
    lib.save(t)
    assert 'Mein Theme' in lib.names()
    out = tmp_path / 'export.udmtheme'
    lib.export_file(t, out)
    assert json.loads(out.read_text())['schema'] == 1
    lib.delete('Mein Theme')
    assert 'Mein Theme' not in lib.names()
    imported = lib.import_file(out)
    assert imported.name == 'Mein Theme'
    preset_copy = th.builtin('Hell')
    lib.save(preset_copy)
    assert preset_copy.name == 'Hell (eigen)'        # Presets werden nie ueberschrieben
    assert lib.get('Hell').builtin


def test_blend():
    assert th.blend('#ffffff', '#000000', 0.5) == '#808080'


def test_default_theme_is_unifi():
    from wanmonitor import config as cfg
    assert th.DEFAULT_THEME == 'UniFi' and cfg.DEFAULTS['theme'] == 'UniFi'
    assert next(iter(th.PRESETS)) == 'UniFi'


def test_user_theme_named_like_new_preset(tmp_path):
    old = th.builtin('Neon')
    old.name, old.radius = 'Radler Labs', 5
    (tmp_path / 'Radler Labs.udmtheme').write_text(old.to_json(), encoding='utf-8')
    lib = th.ThemeLibrary(tmp_path)
    mine = lib.get('Radler Labs (eigen)')
    assert mine.radius == 5 and lib.get('Radler Labs').builtin
    mine.radius = 13
    lib.save(mine)
    lib.reload()
    assert lib.get('Radler Labs (eigen)').radius == 13
