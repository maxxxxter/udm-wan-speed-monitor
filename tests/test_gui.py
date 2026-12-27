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
