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
