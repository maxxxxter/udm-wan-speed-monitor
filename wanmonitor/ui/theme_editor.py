"""Theme-Editor: jede Farbe und Option live aendern, Presets, eigene Themes, Import/Export, Rueckgaengig."""
from __future__ import annotations

import copy
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING

from .. import APP_NAME
from ..i18n import _, language
from ..theme import (COLOR_TOKENS, DEFAULT_THEME, EXTENSION, FINISHES, FONTS, GRAPH_STYLES, HEX, LAYOUTS, PRESETS, Theme,
                     contrast_warnings, from_dict,
                     from_json)
from .settings import style_ttk
from .widgets import FlatButton

if TYPE_CHECKING:
    from ..app import App

STYLE_LABELS = {'area': 'Fläche', 'line': 'Linie', 'bars': 'Säulen'}
LAYOUT_LABELS = {'standard': 'Standard', 'compact': 'Kompakt', 'row': 'Eine Zeile', 'numbers': 'Nur Zahlen'}


class ThemeEditor(tk.Toplevel):
    def __init__(self, app: App) -> None:
        super().__init__(app.root)
        self.app = app
        self.original = copy.deepcopy(app.theme)
        self.theme = copy.deepcopy(app.theme)
        self.undo: list[dict] = []
        self.redo: list[dict] = []
        self._loading = False
        self._preview_job: str | None = None
        self.title(_('Theme-Editor'))
        self.geometry('820x640')
        self.minsize(720, 560)
        self.transient(app.root)
        self.attributes('-topmost', bool(app.config['always_on_top']))
        self.protocol('WM_DELETE_WINDOW', self.cancel)
        self.bind('<Control-z>', lambda _e: self.do_undo())
        self.bind('<Control-y>', lambda _e: self.do_redo())
        self.bind('<Escape>', lambda _e: self.cancel())
        self._build()
        self._load(self.theme)

    # --- Aufbau -------------------------------------------------------------------------------
    def _build(self) -> None:
        t = self.original
        style_ttk(self, t)
        self.configure(bg=t.color('background'))
        left = tk.Frame(self, bg=t.color('background'), width=200)
        left.pack(side='left', fill='y')
        left.pack_propagate(False)
        tk.Label(left, text=_('Themes'), bg=t.color('background'), fg=t.color('text'), font=(t.font, 13, 'bold'),
                 anchor='w').pack(fill='x', padx=12, pady=(12, 6))
        self.listbox = tk.Listbox(left, activestyle='none', bd=0, highlightthickness=0, font=(t.font, 10),
                                  bg=t.color('card'), fg=t.color('text'), selectbackground=t.color('accent'),
                                  selectforeground=t.color('background'))
        self.listbox.pack(fill='both', expand=True, padx=10)
        self.listbox.bind('<<ListboxSelect>>', self._pick_from_list)
        for label, command in ((_('Importieren …'), self.import_theme), (_('Exportieren …'), self.export_theme),
                               (_('Aus Zwischenablage'), self.paste_theme), (_('Löschen'), self.delete_theme)):
            FlatButton(left, label, command, t, padx=10, pady=5).pack(fill='x', padx=10, pady=(6, 0))
        tk.Label(left, text=_('Strg+Z rückgängig, Strg+Y wiederholen'), bg=t.color('background'), fg=t.color('muted'),
                 font=(t.font, 8), wraplength=180, justify='left').pack(fill='x', padx=12, pady=10)

        right = ttk.Frame(self)
        right.pack(side='left', fill='both', expand=True)
        notebook = ttk.Notebook(right)
        notebook.pack(fill='both', expand=True, padx=12, pady=(12, 0))
        colors = ttk.Frame(notebook, padding=12)
        options = ttk.Frame(notebook, padding=12)
        notebook.add(colors, text=_('Farben'))
        notebook.add(options, text=_('Darstellung'))

        self.swatches: dict[str, tk.Label] = {}
        self.hex_vars: dict[str, tk.StringVar] = {}
        de = language() == 'de'
        for index, (key, label_de, label_en) in enumerate(COLOR_TOKENS):
            row, col = index % 8, index // 8
            cell = ttk.Frame(colors)
            cell.grid(row=row, column=col, sticky='w', padx=(0, 24), pady=4)
            swatch = tk.Label(cell, width=4, height=1, relief='flat', cursor='hand2', bd=1, highlightthickness=1)
            swatch.pack(side='left')
            swatch.bind('<Button-1>', lambda _e, k=key: self.pick_color(k))
            self.swatches[key] = swatch
            ttk.Label(cell, text=label_de if de else label_en, width=13).pack(side='left', padx=(8, 4))
            var = tk.StringVar()
            entry = ttk.Entry(cell, textvariable=var, width=9)
            entry.pack(side='left')
            entry.bind('<Return>', lambda _e, k=key: self._hex_changed(k))
            entry.bind('<FocusOut>', lambda _e, k=key: self._hex_changed(k))
            self.hex_vars[key] = var
        self.dark_var = tk.BooleanVar()
        ttk.Checkbutton(colors, text=_('Dunkles Theme (Titelleiste von Windows dunkel)'), variable=self.dark_var,
                        command=lambda: self._set('dark', self.dark_var.get())).grid(row=8, column=0, columnspan=2, sticky='w', pady=(10, 0))

        self.option_vars: dict[str, tk.Variable] = {}

        def combo(row, label, key, values, labels=None):
            ttk.Label(options, text=label).grid(row=row, column=0, sticky='w', pady=5)
            var = tk.StringVar()
            shown = [_(labels[v]) if labels else v for v in values]
            box = ttk.Combobox(options, textvariable=var, values=shown, state='readonly', width=22)
            box.grid(row=row, column=1, sticky='w', pady=5)
            box.bind('<<ComboboxSelected>>', lambda _e: self._set(key, values[shown.index(var.get())]))
            self.option_vars[key] = (var, values, shown)

        def scale(row, label, key, low, high, resolution, integer=False):
            ttk.Label(options, text=label).grid(row=row, column=0, sticky='w', pady=5)
            var = tk.DoubleVar()
            widget = tk.Scale(options, from_=low, to=high, resolution=resolution, orient='horizontal', variable=var, length=240,
                              showvalue=True, bg=t.color('card'), fg=t.color('text'), troughcolor=t.color('graph_bg'),
                              highlightthickness=0, bd=0, font=(t.font, 9))
            widget.grid(row=row, column=1, sticky='w')
            widget.configure(command=lambda _v, k=key, v=var: self._set(k, int(v.get()) if integer else round(float(v.get()), 2)))
            self.option_vars[key] = (var, None, None)

        combo(0, _('Layout'), 'layout', list(LAYOUTS), LAYOUT_LABELS)
        combo(1, _('Graph-Stil'), 'graph_style', list(GRAPH_STYLES), STYLE_LABELS)
        combo(2, _('Schrift'), 'font', list(FONTS))
        combo(3, _('Oberfläche'), 'finish', list(FINISHES), {'flat': 'Flach', 'metal': 'Metallisch'})
        scale(4, _('Zahlengröße'), 'number_scale', 0.6, 1.8, 0.05)
        scale(5, _('Linienstärke'), 'line_width', 1, 6, 0.5)
        scale(6, _('Rasterlinien'), 'grid_lines', 0, 10, 1, integer=True)
        scale(7, _('Ecken-Radius'), 'radius', 0, 24, 1, integer=True)
        scale(8, _('Deckkraft'), 'opacity', 0.5, 1.0, 0.05)
        row = 9
        for key, label in (('show_ping', _('Ping-Verlauf anzeigen')), ('show_plan_line', _('Tarif-Linie anzeigen')),
                           ('show_axis', _('Skalenwert anzeigen')), ('show_device_icons', _('Gerätesymbole bei Großverbrauchern')),
                           ('show_heat_marks', _('Flamme und Blitz bei viel Verkehr')),
                           ('rain', _('Zeichenregen im Graphen'))):
            var = tk.BooleanVar()
            ttk.Checkbutton(options, text=label, variable=var, command=lambda k=key, v=var: self._set(k, v.get())).grid(
                row=row, column=0, columnspan=2, sticky='w', pady=3)
            self.option_vars[key] = (var, None, None)
            row += 1

        bottom = ttk.Frame(right, padding=(12, 8))
        bottom.pack(fill='x')
        self.warning = ttk.Label(bottom, text='', style='Hint.TLabel', wraplength=560, justify='left')
        self.warning.pack(fill='x', pady=(0, 8))
        name_row = ttk.Frame(bottom)
        name_row.pack(fill='x')
        ttk.Label(name_row, text=_('Name')).pack(side='left')
        self.name_var = tk.StringVar()
        ttk.Entry(name_row, textvariable=self.name_var, width=24).pack(side='left', padx=6)
        actions = ttk.Frame(bottom)
        actions.pack(fill='x', pady=(8, 0))
        FlatButton(actions, _('Übernehmen'), self.apply, t, role='accent', padx=14, pady=6).pack(side='right')
        FlatButton(actions, _('Als eigenes Theme speichern'), self.save_as, t, padx=12, pady=6).pack(side='right', padx=6)
        FlatButton(actions, _('Zurücksetzen'), self.reset, t, padx=12, pady=6).pack(side='right')
        FlatButton(actions, _('Abbrechen'), self.cancel, t, padx=12, pady=6).pack(side='left')
        self._fill_list()

    def _fill_list(self) -> None:
        self.listbox.delete(0, 'end')
        for name in self.app.themes.names():
            label = name if name in PRESETS else f'{name}  ✎'
            self.listbox.insert('end', label)

    # --- Zustand ------------------------------------------------------------------------------
    def _load(self, theme: Theme) -> None:
        self._loading = True
        self.theme = theme
        for key, _de, _en in COLOR_TOKENS:
            color = theme.color(key)
            self.swatches[key].configure(bg=color, highlightbackground=theme.color('border'))
            self.hex_vars[key].set(color)
        self.dark_var.set(theme.dark)
        for key, (var, values, shown) in self.option_vars.items():
            value = getattr(theme, key)
            if values is not None:
                var.set(shown[values.index(value)] if value in values else shown[0])
            else:
                var.set(value)
        self.name_var.set(theme.name)
        names = self.app.themes.names()
        if theme.name in names:
            self.listbox.selection_clear(0, 'end')
            self.listbox.selection_set(names.index(theme.name))
        warnings = contrast_warnings(theme)
        self.warning.configure(text=('⚠ ' + '\n⚠ '.join(warnings)) if warnings else _('Kontrast in Ordnung.'))
        self._loading = False

    def _push_undo(self) -> None:
        self.undo.append(self.theme.to_dict())
        self.undo = self.undo[-60:]
        self.redo.clear()

    def _changed(self) -> None:
        self._load(self.theme)
        if self._preview_job:
            self.after_cancel(self._preview_job)
        self._preview_job = self.after(120, self._preview)

    def _preview(self) -> None:
        self._preview_job = None
        self.app.apply_theme(copy.deepcopy(self.theme))
        self.lift()

    def _set(self, key: str, value) -> None:
        if self._loading or getattr(self.theme, key) == value:
            return
        self._push_undo()
        setattr(self.theme, key, value)
        self._changed()

    def _set_color(self, key: str, color: str) -> None:
        if self.theme.color(key) == color.lower():
            return
        self._push_undo()
        self.theme.colors[key] = color.lower()
        self._changed()

    def pick_color(self, key: str) -> None:
        result = colorchooser.askcolor(color=self.theme.color(key), parent=self, title=key)
        if result and result[1]:
            self._set_color(key, result[1])

    def _hex_changed(self, key: str) -> None:
        if self._loading:
            return
        value = self.hex_vars[key].get().strip()
        if not value.startswith('#'):
            value = '#' + value
        if HEX.fullmatch(value):
            self._set_color(key, value)
        else:
            self.hex_vars[key].set(self.theme.color(key))

    def _restore(self, data: dict) -> None:
        theme = from_dict(data)
        theme.builtin = False
        self.theme = theme
        self._changed()

    def do_undo(self) -> None:
        if self.undo:
            self.redo.append(self.theme.to_dict())
            self._restore(self.undo.pop())

    def do_redo(self) -> None:
        if self.redo:
            self.undo.append(self.theme.to_dict())
            self._restore(self.redo.pop())

    def _pick_from_list(self, _event=None) -> None:
        selection = self.listbox.curselection()
        if not selection:
            return
        name = self.app.themes.names()[selection[0]]
        if name == self.theme.name:
            return
        self._push_undo()
        self.theme = copy.deepcopy(self.app.themes.get(name))
        self._changed()

    # --- Aktionen -----------------------------------------------------------------------------
    def reset(self) -> None:
        self._push_undo()
        base = self.theme.name if self.theme.name in PRESETS else DEFAULT_THEME
        self.theme = copy.deepcopy(self.app.themes.get(base))
        self._changed()

    def save_as(self) -> Theme | None:
        name = self.name_var.get().strip() or self.theme.name
        if name in PRESETS:
            name = simpledialog.askstring(APP_NAME, _('Name für das eigene Theme:'), initialvalue=f'{name} (eigen)', parent=self)
            if not name:
                return None
        theme = copy.deepcopy(self.theme)
        theme.name = name
        theme.author = theme.author or 'Marc Radler'
        saved = self.app.themes.save(theme)
        self.theme = copy.deepcopy(saved)
        self._fill_list()
        self._load(self.theme)
        return saved

    def apply(self) -> None:
        theme = self.theme
        changed_from_saved = theme.to_dict() != self.app.themes.get(theme.name).to_dict()
        if changed_from_saved or self.name_var.get().strip() != theme.name:
            saved = self.save_as()
            if saved is None:
                return
            theme = saved
        if self._preview_job:
            self.after_cancel(self._preview_job)
        self.app.select_theme(theme.name)
        self.destroy()

    def cancel(self) -> None:
        if self.theme.to_dict() != self.original.to_dict() and not messagebox.askyesno(APP_NAME, _('Änderungen verwerfen?'), parent=self):
            return
        if self._preview_job:
            self.after_cancel(self._preview_job)
        self.app.apply_theme(self.original)
        self.destroy()

    def import_theme(self) -> None:
        source = filedialog.askopenfilename(parent=self, filetypes=[(_('Theme'), '*' + EXTENSION), ('JSON', '*.json')])
        if not source:
            return
        try:
            theme = self.app.themes.import_file(Path(source))
        except (OSError, ValueError) as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)
            return
        self._fill_list()
        self._push_undo()
        self.theme = copy.deepcopy(theme)
        self._changed()

    def export_theme(self) -> None:
        target = filedialog.asksaveasfilename(parent=self, defaultextension=EXTENSION, initialfile=self.theme.name + EXTENSION,
                                              filetypes=[(_('Theme'), '*' + EXTENSION)])
        if target:
            self.app.themes.export_file(self.theme, Path(target))
            self.clipboard_clear()
            self.clipboard_append(self.theme.to_json())
            self.warning.configure(text=_('Exportiert und als Text in die Zwischenablage kopiert.'))

    def delete_theme(self) -> None:
        name = self.theme.name
        if name in PRESETS:
            self.warning.configure(text=_('Eingebaute Themes können nicht gelöscht werden.'))
            return
        if messagebox.askyesno(APP_NAME, _('Theme „{n}“ löschen?').format(n=name), parent=self):
            self.app.themes.delete(name)
            self._fill_list()
            self.theme = copy.deepcopy(self.app.themes.get(DEFAULT_THEME))
            self._changed()

    def paste_theme(self) -> None:
        try:
            theme = from_json(self.clipboard_get())
        except (tk.TclError, ValueError) as exc:
            self.warning.configure(text=str(exc))
            return
        self._push_undo()
        self.theme = theme
        self._changed()
