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
