"""Updates: neueste Version auf GitHub finden, EXE laden, Pruefsumme pruefen und nach dem Beenden austauschen.

Es wird nur die EXE aus dem offiziellen Release dieses Repos geladen. ``SHA256SUMS.txt`` muss mit dem
Projektschluessel signiert sein (``SHA256SUMS.txt.sig``, Ed25519, siehe ``signing.py``), und die SHA-256-Summe der
EXE muss mit ihrer Zeile darin uebereinstimmen. Store-Installationen aktualisiert der Store.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib import request

from . import REPO, __version__, signing
from .quality import system_tool

API = f'https://api.github.com/repos/{REPO}/releases/latest'
HEADERS = {'Accept': 'application/vnd.github+json', 'User-Agent': 'udm-wan-speed-monitor'}
ALLOWED_HOSTS = ('https://github.com/', 'https://objects.githubusercontent.com/', 'https://release-assets.githubusercontent.com/')


@dataclass(slots=True)
class Release:
    version: str
    url: str
    exe_url: str = ''
    exe_name: str = ''
    sums_url: str = ''
    sig_url: str = ''


def parse_version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r'\d+', text)[:3]) or (0,)


def exe_asset_name(version: str) -> str:
    """Nur genau diese Datei ist das Programm selbst, nicht Installer, ZIP oder Altversionen."""
    return f'udm-wan-speed-monitor-{version}.exe'


def parse_release(data: dict) -> Release | None:
    tag = str(data.get('tag_name') or '')
    if not tag or parse_version(tag) <= parse_version(__version__):
        return None
    release = Release(tag.lstrip('v'), str(data.get('html_url') or f'https://github.com/{REPO}/releases'))
    for asset in data.get('assets') or []:
        name, url = str(asset.get('name') or ''), str(asset.get('browser_download_url') or '')
        if not url.startswith(ALLOWED_HOSTS):
            continue
        if name == exe_asset_name(release.version):
            release.exe_url, release.exe_name = url, name
        elif name == 'SHA256SUMS.txt':
            release.sums_url = url
        elif name == 'SHA256SUMS.txt.sig':
            release.sig_url = url
    return release


def latest(timeout: float = 6.0) -> Release | None:
    with request.urlopen(request.Request(API, headers=HEADERS), timeout=timeout) as response:
        return parse_release(json.loads(response.read().decode('utf-8')))


def latest_release(timeout: float = 6.0) -> tuple[str, str] | None:
    """(Version, Link) der neuesten Version, wenn sie neuer ist als die laufende."""
    release = latest(timeout)
    return (release.version, release.url) if release else None


def expected_hash(sums: str, name: str) -> str | None:
    for line in sums.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[-1].lstrip('*') == name and re.fullmatch(r'[0-9a-fA-F]{64}', parts[0]):
            return parts[0].lower()
    return None


def can_self_update() -> bool:
    """Nur die portable/normale EXE tauscht sich selbst aus, nicht der Quellcode und nicht die Store-Version."""
    from .winapi import is_packaged
    exe = Path(sys.executable)
    return (bool(getattr(sys, 'frozen', False)) and not is_packaged() and 'WindowsApps' not in exe.parts
            and os.access(exe.parent, os.W_OK))


def download(release: Release, folder: Path, progress=None, timeout: float = 30.0) -> Path:
    if not (release.exe_url and release.sums_url):
        raise ValueError('Im Release fehlen EXE oder Prüfsummen.')
    if not release.sig_url:
        raise ValueError('Das Release ist nicht signiert, Update abgelehnt. Bitte von Hand von GitHub laden.')
    # Alle URLs stammen aus parse_release und beginnen mit ALLOWED_HOSTS (https://github.com/...)
    with request.urlopen(request.Request(release.sums_url, headers=HEADERS), timeout=timeout) as response:  # noqa: S310
        sums = response.read(1_000_000)
    with request.urlopen(request.Request(release.sig_url, headers=HEADERS), timeout=timeout) as response:  # noqa: S310
        signature = response.read(4096).decode('ascii', 'replace')
    if not signing.verify_trusted(sums, signature):
        raise ValueError('Signatur der Prüfsummen ist ungültig, Update abgelehnt.')
    want = expected_hash(sums.decode('utf-8', 'replace'), release.exe_name)
    if not want:
        raise ValueError('Keine Prüfsumme für die EXE gefunden.')
    target = folder / (release.exe_name + '.download')
    digest = hashlib.sha256()
    exe_request = request.Request(release.exe_url, headers=HEADERS)  # noqa: S310
    with request.urlopen(exe_request, timeout=timeout) as response, open(target, 'wb') as out:  # noqa: S310
        total = int(response.headers.get('Content-Length') or 0)
        done = 0
        while chunk := response.read(256 * 1024):
            out.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if progress and total:
                progress(done / total)
    if digest.hexdigest() != want:
        target.unlink(missing_ok=True)
        raise ValueError('Prüfsumme stimmt nicht, Update verworfen.')
    return target


def _oem_codepage() -> int:
    if os.name == 'nt':
        import ctypes
        return int(ctypes.windll.kernel32.GetOEMCP())
    return 850


def clean_environment(base: dict[str, str] | None = None) -> dict[str, str]:
    """Umgebung fuer den Neustart ohne die Variablen des PyInstaller-Starters. Sonst haelt sich die neue EXE fuer
    einen Kindprozess der alten und sucht deren laengst geloeschten _MEI-Ordner ("Failed to load Python DLL")."""
    env = {k: v for k, v in (os.environ if base is None else base).items()
           if not (k.upper().startswith('_PYI_') or k.upper() in ('_MEIPASS2', '_PYI_APPLICATION_HOME_DIR'))}
    env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    return env


def apply_on_exit(new_exe: Path) -> None:
    """Startet ein kleines Skript, das auf das Ende der App wartet, die EXE austauscht und neu startet."""
    current = Path(sys.executable)
    script = new_exe.with_suffix('.cmd')
    pid = os.getpid()
    # Warten mit ping statt timeout: timeout bricht ohne Konsole sofort ab ("Input redirection is not supported").
    # Nach dem Ende des Prozesses kann der PyInstaller-Starter die EXE noch kurz sperren, deshalb den Tausch wiederholen.
    body = (
        # % im Pfad verdoppeln, sonst haelt cmd es fuer eine Umgebungsvariable
        'set "CUR={}"\r\n'.format(str(current).replace('%', '%%'))
        + 'set "NEW={}"\r\n'.format(str(new_exe).replace('%', '%%'))
        +
        # Systemprogramme mit vollem Pfad: ein fremdes find/ping im PATH (z. B. aus Git) wuerde sonst das Warten aushebeln
        'set "SYS=%SystemRoot%\\System32"\r\n'
        f'for /l %%i in (1,1,60) do ("%SYS%\\tasklist.exe" /fi "PID eq {pid}" /nh | "%SYS%\\find.exe" " {pid} " >nul '
        f'|| goto wait & "%SYS%\\PING.EXE" -n 2 127.0.0.1 >nul)\r\n'
        ':wait\r\n'
        'for /l %%i in (1,1,30) do (move /y "%CUR%" "%CUR%.old" >nul 2>&1 && goto place & "%SYS%\\PING.EXE" -n 2 127.0.0.1 >nul)\r\n'
        'goto start\r\n'
        ':place\r\n'
        'move /y "%NEW%" "%CUR%" >nul 2>&1 || move /y "%CUR%.old" "%CUR%" >nul 2>&1\r\n'
        ':start\r\n'
        'start "" "%CUR%"\r\n'
        '"%SYS%\\PING.EXE" -n 3 127.0.0.1 >nul\r\n'
        'del "%CUR%.old" >nul 2>&1\r\n'
        'del "%~f0"\r\n')
    # cmd.exe liest Batch-Dateien in der OEM-Codepage. Passt der Pfad nicht hinein (z. B. Zeichen ausserhalb), auf UTF-8 umschalten.
    try:
        codepage = _oem_codepage()
        data = (f'@echo off\r\nchcp {codepage} >nul\r\n' + body).encode(f'cp{codepage}')
    except (UnicodeEncodeError, LookupError):
        data = ('@echo off\r\nchcp 65001 >nul\r\n' + body).encode('utf-8')
    script.write_bytes(data)
    # Nur den Dateinamen uebergeben und den Ordner als Arbeitsverzeichnis: so kann cmd Zeichen wie & ( ) % im Pfad
    # nicht als Befehl oder Variable deuten. Der Name selbst stammt aus dem Release und hat keine Sonderzeichen;
    # ".\" weil cmd das Arbeitsverzeichnis nicht immer durchsucht.
    subprocess.Popen([system_tool('cmd'), '/d', '/c', '.\\' + script.name], cwd=str(script.parent), env=clean_environment(),
                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
