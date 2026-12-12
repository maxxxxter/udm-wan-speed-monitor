"""Grossverbraucher: die Geraete mit dem meisten Verkehr, als Leiste unter den Leitungen.

Jede Zeile fuellt sich mit dem Anteil des Geraets an der Leitung. Ab 50 % wird sie rot und bekommt
einen Blitz. Wer viel verbraucht, bekommt rechts neben dem Namen eine Flamme: auf Platz 1 gross,
auf den weiteren Plaetzen kleiner, aber nur, wenn dort auch wirklich viel los ist.
"""
from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING, Any

from ..config import plan_for
from ..i18n import _
from ..theme import Theme, blend
from .widgets import format_rate

if TYPE_CHECKING:
    from .main_window import MainWindow

ROW_HEIGHT = 38
ROWS_COLLAPSED = 3
ROWS_EXPANDED = 6
HOT_SHARE = 0.5


def classify(clients: list[dict[str, Any]], reference_bps: float, heavy_share: float, heavy_min_bps: float) -> list[dict[str, Any]]:
    """Ergaenzt Anteil, Blitz (ab 50 %) und Flamme (gross auf Platz 1, klein danach, nur bei viel Verkehr)."""
    rows = []
    for rank, client in enumerate(clients):
        total = client['down_bps'] + client['up_bps']
        share = total / reference_bps if reference_bps > 0 else 0.0
        heavy = share >= heavy_share and total >= heavy_min_bps
        rows.append({**client, 'share': min(1.0, share), 'hot': share >= HOT_SHARE and total >= heavy_min_bps,
                     'flame': ('big' if rank == 0 else 'small') if heavy else None})
    return rows


def draw_flame(canvas: tk.Canvas, x: float, y: float, size: float, outer: str, inner: str) -> None:
    """Kleine Flamme aus zwei Bezierflaechen, damit sie in jeder Schrift gleich aussieht. (x, y) = Mitte unten."""
    w, h = size * 0.62, size
    outer_pts = [x, y, x - w / 2, y - h * 0.18, x - w / 2, y - h * 0.48, x - w * 0.18, y - h * 0.78, x - w * 0.05, y - h * 0.62,
                 x + w * 0.05, y - h, x + w * 0.28, y - h * 0.62, x + w / 2, y - h * 0.48, x + w / 2, y - h * 0.18]
    canvas.create_polygon(outer_pts, smooth=True, fill=outer, outline='')
    iw, ih = w * 0.5, h * 0.52
    inner_pts = [x, y - 1, x - iw / 2, y - ih * 0.25, x - iw * 0.3, y - ih * 0.7, x + iw * 0.02, y - ih, x + iw * 0.34, y - ih * 0.62,
                 x + iw / 2, y - ih * 0.25]
    canvas.create_polygon(inner_pts, smooth=True, fill=inner, outline='')


def draw_padlock(canvas: tk.Canvas, x: float, y: float, size: float, color: str, bg: str, tags: str = '') -> None:
    """Offenes Schloss: Koerper unten, Buegel nach rechts aufgeklappt. (x, y) ist die Mitte."""
    s = size
    body = (x - s * 0.40, y - s * 0.05, x + s * 0.40, y + s * 0.50)
    canvas.create_arc(x - s * 0.05, y - s * 0.62, x + s * 0.55, y + s * 0.02, start=0, extent=180, style='arc',
                      outline=color, width=max(1.5, s * 0.13), tags=tags)
    canvas.create_line(x + s * 0.50, y - s * 0.30, x + s * 0.50, y - s * 0.12, fill=color, width=max(1.5, s * 0.13), tags=tags)
    canvas.create_rectangle(*body, fill=color, outline=color, tags=tags)
    canvas.create_oval(x - s * 0.07, y + s * 0.12, x + s * 0.07, y + s * 0.26, fill=bg, outline=bg, tags=tags)


def draw_bolt(canvas: tk.Canvas, x: float, y: float, size: float, color: str) -> None:
    s = size
    pts = [x + s * 0.15, y - s / 2, x - s * 0.3, y + s * 0.05, x - s * 0.02, y + s * 0.05, x - s * 0.15, y + s / 2,
           x + s * 0.3, y - s * 0.08, x + s * 0.02, y - s * 0.08]
    canvas.create_polygon(pts, fill=color, outline='')


def draw_device_icon(canvas: tk.Canvas, cx: float, cy: float, kind: str, color: str, tile: str) -> None:
    """Kleines Geraetesymbol auf einer abgerundeten Kachel (22 px), nur aus Linien und Flaechen gezeichnet."""
    from .widgets import round_rect
    round_rect(canvas, cx - 11, cy - 11, cx + 11, cy + 11, 6, fill=tile, outline='')
    line = {'fill': color, 'width': 1.4, 'capstyle': 'round'}
    if kind == 'phone':
        round_rect(canvas, cx - 4, cy - 7, cx + 4, cy + 7, 2, outline=color, fill='', width=1.4)
        canvas.create_line(cx - 1, cy + 4.5, cx + 1, cy + 4.5, **line)
    elif kind == 'tablet':
        round_rect(canvas, cx - 6, cy - 7, cx + 6, cy + 7, 2, outline=color, fill='', width=1.4)
        canvas.create_line(cx - 1, cy + 4.5, cx + 1, cy + 4.5, **line)
    elif kind == 'tv':
        canvas.create_rectangle(cx - 7.5, cy - 5.5, cx + 7.5, cy + 3.5, outline=color, width=1.4)
        canvas.create_line(cx - 3, cy + 6.5, cx + 3, cy + 6.5, **line)
    elif kind == 'console':
        round_rect(canvas, cx - 8, cy - 4, cx + 8, cy + 5, 4, outline=color, fill='', width=1.4)
        canvas.create_line(cx - 5, cy + 0.5, cx - 2, cy + 0.5, **line)
        canvas.create_line(cx - 3.5, cy - 1, cx - 3.5, cy + 2, **line)
        canvas.create_oval(cx + 2.5, cy - 0.5, cx + 4.5, cy + 1.5, fill=color, outline='')
    elif kind == 'speaker':
        round_rect(canvas, cx - 5, cy - 7, cx + 5, cy + 7, 2, outline=color, fill='', width=1.4)
        canvas.create_oval(cx - 2.5, cy, cx + 2.5, cy + 5, outline=color, width=1.2)
        canvas.create_oval(cx - 1, cy - 5, cx + 1, cy - 3, fill=color, outline='')
    elif kind == 'camera':
        canvas.create_rectangle(cx - 7, cy - 4, cx + 3, cy + 4, outline=color, width=1.4)
        canvas.create_polygon(cx + 3, cy - 1, cx + 8, cy - 4, cx + 8, cy + 4, cx + 3, cy + 1, fill=color, outline='')
    elif kind == 'server':
        for dy in (-5, 0, 5):
            canvas.create_rectangle(cx - 7, cy + dy - 2, cx + 7, cy + dy + 2, outline=color, width=1.2)
            canvas.create_oval(cx + 3.5, cy + dy - 0.8, cx + 5, cy + dy + 0.8, fill=color, outline='')
    elif kind == 'pc':
        canvas.create_rectangle(cx - 7.5, cy - 6, cx + 7.5, cy + 3, outline=color, width=1.4)
        canvas.create_line(cx, cy + 3, cx, cy + 6, **line)
        canvas.create_line(cx - 4, cy + 6.5, cx + 4, cy + 6.5, **line)
    else:
        canvas.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, outline=color, width=1.4)
        canvas.create_arc(cx - 7, cy - 7, cx + 7, cy + 7, start=30, extent=120, style='arc', outline=color, width=1.2)


class TopPanel(tk.Frame):
    def __init__(self, parent: tk.Misc, window: 'MainWindow') -> None:
        self.window = window
        self.app = window.app
        t = window.theme
        super().__init__(parent, bg=t.color('background'))
        head = tk.Frame(self, bg=t.color('background'))
        head.pack(fill='x', padx=2)
        tk.Label(head, text=_('Großverbraucher'), bg=t.color('background'), fg=t.color('muted'),
                 font=(t.font, 9, 'bold')).pack(side='left')
        self.hint = tk.Label(head, text='', bg=t.color('background'), fg=t.color('muted'), font=(t.font, 8))
        self.hint.pack(side='right')
        self.canvas = tk.Canvas(self, height=self.rows() * ROW_HEIGHT, highlightthickness=0, bd=0, bg=t.color('background'))
        self.canvas.pack(fill='x', pady=(2, 0))
        self.canvas.bind('<Configure>', lambda _e: self.draw())
        self.data: list[dict[str, Any]] = []
        self.waiting = True

    def rows(self) -> int:
        return ROWS_EXPANDED if self.app.config.get('top_expanded') else ROWS_COLLAPSED

    def height(self) -> int:
        return self.rows() * ROW_HEIGHT

    def relayout(self) -> None:
        self.canvas.configure(height=self.height())
        self.draw()

    def set_clients(self, clients: list[dict[str, Any]], reference_bps: float) -> None:
        cfg = self.app.config
        self.waiting = False
        self.data = classify(clients, reference_bps, cfg['heavy_share_pct'] / 100.0, cfg['heavy_min_mbps'] * 1e6)
        self.draw()

    def draw(self) -> None:
        t: Theme = self.window.theme
        c = self.canvas
        c.delete('all')
        w = c.winfo_width()
        if w < 50:
            return
        rows = self.data[:self.rows()]
        if not rows:
            text = _('Warte auf Geräteliste …') if self.waiting else _('Gerade kein nennenswerter Verkehr.')
            c.create_text(8, ROW_HEIGHT / 2, text=text, anchor='w', fill=t.color('muted'), font=(t.font, 9))
            return
        card, err = t.color('card'), t.color('error')
        for i, row in enumerate(rows):
            y0 = i * ROW_HEIGHT + 2
            y1 = y0 + ROW_HEIGHT - 4
            c.create_rectangle(0, y0, w, y1, fill=card, outline='')
            fill_color = err if row['hot'] else t.color('down')
            fill_w = max(0.0, row['share']) * w
            if fill_w >= 1:
                # Verlauf in 6 Stufen von kraeftig nach blass
                steps = 6
                for s in range(steps):
                    xa, xb = fill_w * s / steps, fill_w * (s + 1) / steps
                    c.create_rectangle(xa, y0, xb, y1, outline='', fill=blend(fill_color, card, 0.30 - 0.04 * s))
            x = 8
            mid = (y0 + y1) / 2
            if t.show_heat_marks:
                if row['hot']:
                    draw_bolt(c, x + 6, mid, 14, err)
                x += 18
            if t.show_device_icons:
                draw_device_icon(c, x + 11, mid, row.get('kind', 'device'), t.color('text'), blend(t.color('text'), card, 0.10))
                x += 30
            else:
                x += 2
            name_font = (t.font, -13, 'bold' if i == 0 and row['flame'] else 'normal')
            name_id = c.create_text(x, y0 + 3, text=row['name'], anchor='nw', fill=t.color('text'), font=name_font)
            bbox = c.bbox(name_id)
            if row['flame'] and bbox and t.show_heat_marks:
                size = 15 if row['flame'] == 'big' else 10
                draw_flame(c, bbox[2] + 4 + size * 0.31, bbox[3] - 1, size, t.color('warning'), blend('#ffffff', t.color('warning'), 0.55))
                bbox = (bbox[0], bbox[1], bbox[2] + size + 6, bbox[3])
            finding = self.app.plaintext_finding(row.get('mac', ''))
            if finding is not None and bbox:
                draw_padlock(c, bbox[2] + 10, (bbox[1] + bbox[3]) / 2, 13, t.color('warning'), card)
            detail = ' · '.join(p for p in (row['ip'], _('LAN') if row['wired'] else _('WLAN'), f"{row['share'] * 100:.0f} %") if p)
            c.create_text(x, y1 - 3, text=detail, anchor='sw', fill=t.color('muted'), font=(t.font, -11))
            c.create_text(w - 8, y0 + 3, text=f"↓ {format_rate(row['down_bps'])}", anchor='ne', fill=t.color('down'), font=(t.font, -13))
            c.create_text(w - 8, y1 - 3, text=f"↑ {format_rate(row['up_bps'])}", anchor='se', fill=t.color('up'), font=(t.font, -11))

    def reference_bps(self) -> float:
        snapshot = self.app.snapshot
        if snapshot is None:
            return 0.0
        active = snapshot.get(snapshot.active_index or 1) or (snapshot.readings[0] if snapshot.readings else None)
        if active is None:
            return 0.0
        plan = plan_for(self.app.config, active.index, 'down')
        return plan or (active.down_bps + active.up_bps)
