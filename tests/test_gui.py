"""Oberflaechen-Tests mit echtem Tk im Demo-Modus. Ohne Bildschirm (z. B. CI ohne Xvfb) werden sie uebersprungen."""
import pytest


@pytest.fixture
def demo_app(tmp_path, monkeypatch):
    tk = pytest.importorskip('tkinter')
    monkeypatch.setenv('WANMON_DATA_DIR', str(tmp_path))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('kein Bildschirm')
    root.withdraw()
    from wanmonitor.app import App
    app = App(root, demo=True)
    root.update()
    yield app
    app.exiting = True
    app.stop_monitoring()
    if app.pinger is not None:
        app.pinger.stop()
    app.tray.stop()
    root.destroy()


def test_language_switch_in_settings(demo_app):
    demo_app.open_settings()
    window = demo_app.settings_window
    window.language_display.set('English')
    assert window.vars['language'].get() == 'en'


def test_module_page_shares_switches_and_requirements(demo_app):
    """Seite „Module“: gleiche Variable wie die Detailseite, Voraussetzungen schalten mit, Speichern uebernimmt."""
    from wanmonitor.modules import FEATURES
    demo_app.open_settings('modules')
    window = demo_app.settings_window
    window.vars['quality_enabled'].set(False)
    window.vars['call_light'].set(True)
    window._feature_toggled(FEATURES['call_light'])
    assert window.vars['quality_enabled'].get() is True
    window.vars['mqtt_enabled'].set(True)   # ohne Broker: auf die Seite mit dem Feld
    window._feature_toggled(FEATURES['mqtt_enabled'])
    assert window.pages['export'].winfo_manager() == 'pack'
    window.vars['mqtt_enabled'].set(False)
    window.vars['quality_enabled'].set(False)
    window._feature_toggled(FEATURES['quality_enabled'])
    window.save()
    assert demo_app.config['quality_enabled'] is False
    assert demo_app.config['call_light'] is False
    assert demo_app.pinger is None


def _box(window, page, key):
    """Kaestchen einer Einstellung auf einer bestimmten Seite."""
    widgets = [window.pages[page]]
    while widgets:
        widget = widgets.pop()
        widgets += widget.winfo_children()
        if widget.winfo_class() == 'TCheckbutton' and str(widget.cget('variable')) == str(window.vars[key]):
            return widget
    raise AssertionError((page, key))


@pytest.mark.parametrize('page, key, needs', [('quality', 'call_light', 'quality_enabled'), ('alerts', 'failover_measure', 'quality_enabled'),
                                              ('alerts', 'weekly_report', 'history_enabled')])
def test_requirements_also_apply_on_the_detail_pages(demo_app, page, key, needs):
    demo_app.open_settings(page)
    window = demo_app.settings_window
    window.vars[key].set(False)
    window.vars[needs].set(False)
    _box(window, page, key).invoke()
    assert window.vars[key].get() is True
    assert window.vars[needs].get() is True
    _box(window, 'quality' if needs == 'quality_enabled' else 'history', needs).invoke()
    assert window.vars[key].get() is False


def test_save_keeps_what_the_app_wrote_while_settings_were_open(demo_app):
    demo_app.config['known_devices'] = ['aa:bb:cc:00:00:01']
    demo_app.open_settings('alerts')
    window = demo_app.settings_window
    demo_app.config['weekly_last'] = 1234567.0
    demo_app.config['known_devices'].append('aa:bb:cc:00:00:02')
    window.vars['alert_low_enabled'].set(True)
    window.save()
    assert demo_app.config['weekly_last'] == 1234567.0
    assert demo_app.config['known_devices'] == ['aa:bb:cc:00:00:01', 'aa:bb:cc:00:00:02']
    assert demo_app.config['alert_low_enabled'] is True


def _router(rid, fingerprint='', host=None):
    return {'id': rid, 'name': f'R{rid}', 'host': host or f'10.0.{rid}.1', 'username': 'u', 'tls_fingerprint': fingerprint}


def test_router_changes_keep_fingerprints_learned_meanwhile(demo_app, monkeypatch):
    """Umsortieren, Entfernen und Hinzufuegen verlieren keinen inzwischen gelernten Fingerabdruck."""
    saved = {}
    monkeypatch.setattr(demo_app, 'apply_settings', lambda config, reconnect: saved.update(config))
    demo_app.config['routers'] = [_router(1), _router(2, 'alt'), _router(3, 'c')]
    demo_app.config['router_next_id'] = 4
    demo_app.open_settings('routers')
    window = demo_app.settings_window
    demo_app.config['routers'][0]['tls_fingerprint'] = 'gelernt'
    demo_app.config['routers'][1]['tls_fingerprint'] = 'neu'
    first, second, _removed = window.routers
    window.routers = [second, first]
    window._router_saved(None, {'name': 'R4', 'host': '10.0.4.1', 'username': 'u'})
    window.save()
    assert [(r['id'], r.get('tls_fingerprint', '')) for r in saved['routers']] == [(2, 'neu'), (1, 'gelernt'), (4, '')]


def test_router_fingerprint_set_in_the_window_wins(demo_app, monkeypatch):
    saved = {}
    monkeypatch.setattr(demo_app, 'apply_settings', lambda config, reconnect: saved.update(config))
    demo_app.config['routers'] = [_router(1, 'a'), _router(2, 'b'), _router(3, 'c')]
    demo_app.open_settings('routers')
    window = demo_app.settings_window
    for router in demo_app.config['routers']:
        router['tls_fingerprint'] = 'laufend'
    window._router_saved(0, _router(1, host='10.9.9.9'))   # andere Adresse: neu lernen
    window.routers[1]['tls_fingerprint'] = ''              # geloescht
    window.routers[2]['tls_fingerprint'] = 'bestaetigt'    # neu bestaetigt
    window.save()
    assert [r['tls_fingerprint'] for r in saved['routers']] == ['', '', 'bestaetigt']


@pytest.mark.parametrize('language', ['de', 'en', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt', 'zh'])
def test_module_page_fits_the_smallest_window(demo_app, language):
    """In der kleinsten Fensterbreite ist in keiner Sprache Text abgeschnitten."""
    from wanmonitor import i18n
    i18n.set_language(language)
    try:
        demo_app.root.deiconify()
        demo_app.open_settings('modules')
        window = demo_app.settings_window
        window.geometry('640x460')
        for _i in range(5):
            window.update()
        widgets, texts = [window.pages['modules']], []
        while widgets:
            widget = widgets.pop()
            widgets += widget.winfo_children()
            if widget.winfo_class() == 'TLabel':
                texts.append(widget)
        assert window.winfo_width() == 640
        assert len(texts) > 20
        cut = [w.cget('text') for w in texts if w.winfo_reqwidth() > w.winfo_width() + 1 or w.winfo_reqheight() > w.winfo_height() + 1]
        assert not cut
    finally:
        i18n.set_language('de')


def test_background_threads_reach_tk_only_through_the_queue(demo_app):
    """Audit 33: Hintergrund-Threads rufen Tk nie direkt; ihre Auftraege laufen im Tk-Thread."""
    import threading

    seen = []
    worker = threading.Thread(target=lambda: demo_app.ui_call(lambda: seen.append(threading.current_thread())))
    worker.start()
    worker.join()
    assert seen == []
    demo_app._drain_once()
    assert seen == [threading.main_thread()]
    # nach dem Beenden nimmt die Warteschlange nichts mehr an
    demo_app.exiting = True
    try:
        demo_app.ui_call(lambda: seen.append('spaet'))
        assert demo_app.ui_calls.empty()
    finally:
        demo_app.exiting = False


def test_settings_wheel_binding_is_removed_on_close(demo_app):
    """Audit 27: das Mausrad ist am Einstellungsfenster gebunden, nicht global, und verschwindet mit ihm."""
    root = demo_app.root

    def wheel_commands() -> int:
        return sum('_on_wheel' in name for name in root.tk.call('info', 'commands'))

    for _ in range(5):
        demo_app.open_settings()
        root.update()
        window = demo_app.settings_window
        assert not root.bind_all('<MouseWheel>')
        assert window.bind('<MouseWheel>').count('_on_wheel') == 1
        window.destroy()
        root.update()
    assert wheel_commands() == 0   # keine liegengebliebenen Tcl-Befehle geschlossener Fenster


def test_taskbar_checkbox_applies_without_restart(demo_app):
    """Audit 37: der Haken fuer die Taskleisten-Anzeige wirkt beim Speichern sofort."""
    from copy import deepcopy
    assert demo_app.taskbar is None
    config = deepcopy(demo_app.config)
    config['taskbar_widget'] = True
    demo_app.apply_settings(config, reconnect=False)
    assert demo_app.taskbar is not None
    config = deepcopy(demo_app.config)
    config['taskbar_widget'] = False
    demo_app.apply_settings(config, reconnect=False)
    assert demo_app.taskbar is None and demo_app.config['taskbar_widget'] is False


def test_context_menus_do_not_pile_up(demo_app):
    """Audit 38: jedes neue Kontextmenue ersetzt das vorige desselben Fensters."""
    import tkinter as tk

    from wanmonitor.ui.widgets import popup_menu
    root = demo_app.root
    owner = type('Owner', (), {})()
    before = len([w for w in root.winfo_children() if isinstance(w, tk.Menu)])
    first = popup_menu(owner, root)
    second = popup_menu(owner, root)
    assert not first.winfo_exists() and second.winfo_exists()
    assert len([w for w in root.winfo_children() if isinstance(w, tk.Menu)]) == before + 1


def test_router_backfill_fills_history_and_reports(demo_app):
    """Verlauf des Routers kommt im Tk-Thread an: Luecken werden gefuellt, Ausfaelle eingetragen, Statuszeile meldet es."""
    import time

    from wanmonitor.backfill import RouterHistory, RouterPoint
    assert demo_app.history is not None
    start = (time.time() - 6 * 3600) // 300 * 300
    data = RouterHistory(step=300.0, points={1: [RouterPoint(start + i * 300, 5e7, 5e6, 8.0) for i in range(12)]},
                         downtime={1: [start + 600]})
    demo_app._on_backfill(0, data)
    rows = demo_app.history.db.execute('SELECT COUNT(*) FROM samples WHERE wan = 1 AND src = 1').fetchone()[0]
    assert rows == 12
    assert any(e.kind == 'offline' and e.start == start + 600 for e in demo_app.history.events(start, start + 3600))
    for monitor in demo_app.monitors.values():
        assert monitor.want_backfill is False      # Demo fragt nie einen Router
    demo_app.config['router_backfill'] = False
    demo_app._on_backfill(0, RouterHistory(step=300.0, points={2: [RouterPoint(start, 1, 1)]}))
    assert demo_app.history.db.execute('SELECT COUNT(*) FROM samples WHERE wan = 2 AND src = 1').fetchone()[0] == 0


@pytest.mark.parametrize('language', ['de', 'en', 'es', 'fr', 'it', 'nl', 'pl', 'pt'])
def test_settings_texts_are_not_cut_off(demo_app, language):
    """In der Anfangsgroesse ist auf keiner Seite Text abgeschnitten und ragt nichts rechts hinaus."""
    from wanmonitor.i18n import set_language
    set_language(language)
    try:
        demo_app.open_settings()
        window = demo_app.settings_window
        cut = []
        for page, outer in window.pages.items():
            window.show_page(page)
            for _round in range(3):
                window.update()
            edge = outer.winfo_rootx() + outer.winfo_width()
            widgets = [outer]
            while widgets:
                widget = widgets.pop()
                widgets += widget.winfo_children()
                if not widget.winfo_ismapped() or widget.winfo_class() in ('Frame', 'TFrame', 'Canvas'):
                    continue
                text = str(widget.cget('text')) if 'text' in widget.configure() else ''
                if widget.winfo_rootx() + widget.winfo_width() > edge + 1 or (text and widget.winfo_reqwidth() > widget.winfo_width() + 1):
                    cut.append((page, text))
        assert not cut
    finally:
        set_language('de')
