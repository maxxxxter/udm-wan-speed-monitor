"""Update-Hinweis: fragt die neueste Version auf GitHub ab (ohne Konto, einmal pro Start)."""
from __future__ import annotations

import json
import re
from urllib import request

from . import REPO, __version__

API = f'https://api.github.com/repos/{REPO}/releases/latest'


def parse_version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r'\d+', text)[:3]) or (0,)


def latest_release(timeout: float = 6.0) -> tuple[str, str] | None:
    """(Version, Link) der neuesten Version, wenn sie neuer ist als die laufende."""
    req = request.Request(API, headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'udm-wan-speed-monitor'})
    with request.urlopen(req, timeout=timeout) as response:
        data = json.loads(response.read().decode('utf-8'))
    tag = str(data.get('tag_name') or '')
    if tag and parse_version(tag) > parse_version(__version__):
        return tag.lstrip('v'), str(data.get('html_url') or f'https://github.com/{REPO}/releases')
    return None
