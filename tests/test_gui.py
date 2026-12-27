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
    """Audit 27: das globale Mausrad gehoert nur zum offenen Einstellungsfenster."""
    root = demo_app.root
    demo_app.open_settings()
    root.update()
    assert root.bind_all('<MouseWheel>')
    demo_app.settings_window.destroy()
    root.update()
    assert not root.bind_all('<MouseWheel>')
    demo_app.open_settings()          # zweites Fenster bekommt wieder genau eine Bindung
    root.update()
    assert root.bind_all('<MouseWheel>').count('_on_wheel') == 1
    demo_app.settings_window.destroy()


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
