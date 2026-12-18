"""Windows-Anbindung: DPAPI, Autostart, dunkle Titelleiste, Hell/Dunkel-Erkennung.

Ausserhalb von Windows gibt es harmlose Ersatzfunktionen, damit Tests und Entwicklung unter
Linux/macOS laufen. Ein dort "verschluesseltes" Passwort ist nur hex-kodiert und wird markiert.
"""
from __future__ import annotations

import ctypes
import logging
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == 'win32'
log = logging.getLogger('wanmon')
DPAPI_DESCRIPTION = 'UDM WAN Speed Monitor'  # wie in 1.x, damit gespeicherte Passwoerter lesbar bleiben
RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
RUN_VALUE = 'UDM WAN Speed Monitor'
DEV_PREFIX = 'dev:'

if IS_WINDOWS:
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32


def encrypt_secret(text: str) -> str:
    if not text:
        return ''
    raw = text.encode('utf-8')
    if not IS_WINDOWS:
        return DEV_PREFIX + raw.hex()
    buffer = ctypes.create_string_buffer(raw, len(raw))
    blob_in = _Blob(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    blob_out = _Blob()
    if not _crypt32.CryptProtectData(ctypes.byref(blob_in), DPAPI_DESCRIPTION, None, None, None, 0x01, ctypes.byref(blob_out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData).hex()
    finally:
        _kernel32.LocalFree(blob_out.pbData)


def decrypt_secret(value: str) -> str:
    if not value:
        return ''
    if value.startswith(DEV_PREFIX):
        try:
            return bytes.fromhex(value[len(DEV_PREFIX):]).decode('utf-8')
        except ValueError:
            return ''
    if not IS_WINDOWS:
        return ''
    try:
        data = bytes.fromhex(value)
    except ValueError:
        return ''
    buffer = ctypes.create_string_buffer(data, len(data))
    blob_in = _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    blob_out = _Blob()
    if not _crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out)):
        return ''
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData).decode('utf-8', errors='ignore')
    finally:
        _kernel32.LocalFree(blob_out.pbData)


APPMODEL_ERROR_NO_PACKAGE = 15700
ERROR_INSUFFICIENT_BUFFER = 122   # Antwort mit Paket: der (leere) Puffer ist zu klein fuer den Namen


def is_packaged() -> bool:
    """True, wenn die App als MSIX-Paket laeuft (Microsoft Store). Dann gibt es keinen Run-Eintrag und keinen
    eigenen Updater: Autostart steuert Windows ueber die StartupTask im Manifest, Updates kommen aus dem Store."""
    if not IS_WINDOWS:
        return False
    length = wintypes.UINT(0)
    try:
        result = _kernel32.GetCurrentPackageFullName(ctypes.byref(length), None)
    except AttributeError:   # Windows ohne Paket-API
        return False
    return result == ERROR_INSUFFICIENT_BUFFER   # jeder andere Fehler: lieber als normale Fassung behandeln


def package_family_name() -> str:
    """Paketfamilienname der Store-Fassung (z. B. ``RadlerLabs.UDMWANSpeedMonitor_abc123``), sonst leer."""
    if not IS_WINDOWS:
        return ''
    length = wintypes.UINT(0)
    try:
        if _kernel32.GetCurrentPackageFamilyName(ctypes.byref(length), None) == APPMODEL_ERROR_NO_PACKAGE:
            return ''
        buffer = ctypes.create_unicode_buffer(length.value)
        if _kernel32.GetCurrentPackageFamilyName(ctypes.byref(length), buffer) != 0:
            return ''
    except AttributeError:
        return ''
    return buffer.value


def open_startup_settings() -> None:
    """Windows-Einstellungen › Apps › Autostart oeffnen (Store-Fassung)."""
    if IS_WINDOWS:
        import os
        os.startfile('ms-settings:startupapps')  # type: ignore[attr-defined]  # noqa: S606 (feste Windows-Einstellungsseite)


def autostart_command() -> str:
    if getattr(sys, 'frozen', False):
        return f'"{sys.executable}" --minimized'
    pythonw = Path(sys.executable).with_name('pythonw.exe')
    interpreter = pythonw if pythonw.exists() else Path(sys.executable)
    return f'"{interpreter}" -m wanmonitor --minimized'


def repair_autostart() -> None:
    """Fuer die gebaute EXE: Autostart neu schreiben, wenn der Eintrag fehlt oder auf eine geloeschte Datei zeigt
    (z. B. nach einem Update mit anderem Dateinamen). Ein gueltiger Eintrag einer anderen Kopie bleibt unangetastet."""
    if not IS_WINDOWS or not getattr(sys, 'frozen', False) or is_packaged():
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            value, _kind = winreg.QueryValueEx(key, RUN_VALUE)
    except OSError:
        value = ''
    target = str(value).strip()
    target = target[1:].split('"', 1)[0] if target.startswith('"') else target.split(' ', 1)[0]
    if not target or not Path(target).exists():
        set_autostart(True)


def set_autostart(enabled: bool) -> None:
    """Autostart ueber HKCU\\...\\Run statt einer .bat im Autostart-Ordner (kein Konsolenfenster). Im MSIX-Paket
    wuerde der Eintrag nur in der virtuellen Registry landen; dort regelt Windows den Autostart selbst."""
    if not IS_WINDOWS or is_packaged():
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, RUN_VALUE)
                except FileNotFoundError:
                    pass
    except OSError as exc:
        log.warning('Autostart konnte nicht gesetzt werden: %s', exc)
    legacy = Path.home() / 'AppData' / 'Roaming' / 'Microsoft' / 'Windows' / 'Start Menu' / 'Programs' / 'Startup' / 'UDM WAN Speed Monitor.bat'
    if legacy.exists():
        try:
            legacy.unlink()  # Starter aus Version 1.x aufraeumen
        except OSError:
            pass


def windows_prefers_dark() -> bool:
    if not IS_WINDOWS:
        return True
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as key:
            value, _ = winreg.QueryValueEx(key, 'AppsUseLightTheme')
            return int(value) == 0
    except OSError:
        return True


def style_title_bar(window, dark: bool, caption: str | None = None, text: str | None = None) -> None:
    if not IS_WINDOWS:
        return
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        dwm = ctypes.windll.dwmapi
        flag = ctypes.c_int(1 if dark else 0)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(flag), ctypes.sizeof(flag))
        for attribute, color in ((35, caption), (36, text)):
            if color:
                r, g, b = int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)
                value = ctypes.c_int(r | (g << 8) | (b << 16))
                dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:  # rein kosmetisch
        pass


def enable_dpi_awareness() -> None:
    if not IS_WINDOWS:
        return
    try:
        # Per-Monitor V2 (-4), wie im EXE-Manifest; ab Windows 10 1703. Sonst Per-Monitor V1.
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def pin_to_desktop(window, enabled: bool = True, no_activate: bool = True) -> None:
    """Desktop-Widget: Fenster ganz nach hinten (ueber dem Hintergrundbild), ohne Taskleisten-Eintrag
    und (mit no_activate) ohne beim Anklicken nach vorn zu springen. Mit enabled=False wieder normal."""
    if not IS_WINDOWS:
        return
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(window.winfo_id()) or window.winfo_id()
        style = user32.GetWindowLongW(hwnd, -20)
        if enabled:
            style = (style | 0x00000080) & ~0x00040000   # TOOLWINDOW, ohne APPWINDOW
            style = style | 0x08000000 if no_activate else style & ~0x08000000   # NOACTIVATE
        else:
            style &= ~0x08000000
        user32.SetWindowLongW(hwnd, -20, style)
        if enabled:
            # HWND_BOTTOM; SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
            user32.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
    except Exception:
        pass


def show_in_taskbar(window) -> None:
    """Randlose Fenster (overrideredirect) erscheinen unter Windows sonst nicht in der Taskleiste."""
    if not IS_WINDOWS:
        return
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(window.winfo_id())
        style = user32.GetWindowLongW(hwnd, -20)
        style = (style & ~0x00000080) | 0x00040000   # ohne WS_EX_TOOLWINDOW, mit WS_EX_APPWINDOW
        user32.SetWindowLongW(hwnd, -20, style)
        window.withdraw()
        window.after(10, window.deiconify)
    except Exception:
        pass


def virtual_screen() -> tuple[int, int, int, int] | None:
    """Flaeche aller Monitore zusammen (links, oben, rechts, unten) oder None."""
    if not IS_WINDOWS:
        return None
    try:
        metric = ctypes.windll.user32.GetSystemMetrics
        left, top = metric(76), metric(77)  # SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN
        width, height = metric(78), metric(79)  # SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN
        return (left, top, left + width, top + height) if width > 0 and height > 0 else None
    except (OSError, AttributeError):
        return None


def taskbar_rect() -> tuple[int, int, int, int] | None:
    """Position der Windows-Taskleiste (links, oben, rechts, unten) oder None."""
    if not IS_WINDOWS:
        return None
    try:
        class APPBARDATA(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('hWnd', wintypes.HWND), ('uCallbackMessage', wintypes.UINT),
                        ('uEdge', wintypes.UINT), ('rc', wintypes.RECT), ('lParam', wintypes.LPARAM)]

        data = APPBARDATA()
        data.cbSize = ctypes.sizeof(APPBARDATA)
        if not ctypes.windll.shell32.SHAppBarMessage(0x00000005, ctypes.byref(data)):  # ABM_GETTASKBARPOS
            return None
        return data.rc.left, data.rc.top, data.rc.right, data.rc.bottom
    except (OSError, AttributeError):
        return None


def hide_from_taskbar(window) -> None:
    """Toolwindow-Stil: das Fenster bekommt keinen eigenen Taskleisten-Knopf und kein Alt-Tab-Eintrag."""
    if not IS_WINDOWS:
        return
    try:
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, (style | 0x00000080) & ~0x00040000)  # WS_EX_TOOLWINDOW, ohne APPWINDOW
    except (OSError, AttributeError):
        pass


def on_battery() -> bool:
    """True, wenn der PC gerade ohne Netzteil laeuft (Laptop im Akkubetrieb)."""
    if sys.platform != 'win32':
        return False
    class PowerStatus(ctypes.Structure):
        _fields_ = [('ACLineStatus', ctypes.c_ubyte), ('BatteryFlag', ctypes.c_ubyte), ('BatteryLifePercent', ctypes.c_ubyte),
                    ('SystemStatusFlag', ctypes.c_ubyte), ('BatteryLifeTime', ctypes.c_ulong), ('BatteryFullLifeTime', ctypes.c_ulong)]
    status = PowerStatus()
    try:
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return False
    except (AttributeError, OSError):
        return False
    return status.ACLineStatus == 0


def load_bundled_fonts() -> list[str]:
    """Macht die mitgelieferten Schriften (wanmonitor/fonts/*.ttf) fuer diesen Prozess verfuegbar, ohne sie zu installieren."""
    from .paths import BUNDLE_DIR, APP_DIR
    loaded = []
    if sys.platform != 'win32':
        return loaded
    for base in (BUNDLE_DIR, APP_DIR):
        folder = base / 'wanmonitor' / 'fonts'
        if not folder.is_dir():
            continue
        for font in sorted(folder.glob('*.ttf')):
            try:
                if ctypes.windll.gdi32.AddFontResourceExW(str(font), 0x10, 0):  # FR_PRIVATE
                    loaded.append(font.name)
            except (AttributeError, OSError):
                pass
        if loaded:
            break
    return loaded


_instance_handles: list[object] = []   # Mutex bzw. Sperrdatei leben so lange wie der Prozess


def single_instance(data_folder: Path) -> bool:
    """True, wenn diese Instanz die einzige fuer diesen Datenordner ist (Einstellungen und Verlauf darf nur ein
    Prozess schreiben). Unter Windows ein benannter Mutex, sonst eine Sperrdatei."""
    import hashlib
    key = hashlib.sha256(str(Path(data_folder).resolve()).lower().encode('utf-8')).hexdigest()[:16]
    if IS_WINDOWS:
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        handle = kernel32.CreateMutexW(None, False, f'Local\\RadlerLabs.UDMWANSpeedMonitor.{key}')
        if not handle:
            return True   # Mutex nicht anlegbar: lieber starten als gar nicht
        if ctypes.get_last_error() == 183:   # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(ctypes.c_void_p(handle))
            return False
        _instance_handles.append(handle)
        return True
    import fcntl
    lock = open(Path(data_folder) / '.instance.lock', 'w')   # noqa: SIM115 (bleibt offen, solange die App laeuft)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        return False
    _instance_handles.append(lock)
    return True


def show_already_running(title: str) -> None:
    """Hinweis fuer einen zweiten Start (ohne Tk, damit kein leeres Fenster aufblitzt)."""
    text = (f'{title} läuft bereits. Du findest es im Infobereich neben der Uhr.\n\n'
            f'{title} is already running. Look for it in the notification area next to the clock.')
    if IS_WINDOWS:
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x40 | 0x10000)   # MB_ICONINFORMATION | MB_SETFOREGROUND
    else:
        print(text, file=sys.stderr)


def on_screen(x: int, y: int, width: int, height: int) -> bool:
    """Liegt das Fenster wenigstens teilweise auf einem angeschlossenen Bildschirm? (Nach dem Abstecken eines
    zweiten Monitors stehen gespeicherte Positionen sonst ausserhalb jeder Anzeige.)"""
    if not IS_WINDOWS:
        return True

    class _Rect(ctypes.Structure):
        _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long), ('right', ctypes.c_long), ('bottom', ctypes.c_long)]

    # Titelbereich (oben, 40 px) muss sichtbar sein, damit man das Fenster greifen kann
    rect = _Rect(x, y, x + max(width, 1), y + min(max(height, 1), 40))
    user32 = ctypes.windll.user32
    user32.MonitorFromRect.restype = ctypes.c_void_p
    return bool(user32.MonitorFromRect(ctypes.byref(rect), 0))   # MONITOR_DEFAULTTONULL
