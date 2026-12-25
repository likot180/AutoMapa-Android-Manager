"""Interfejs graficzny (Tkinter) w stylu Ustawień Windows 11."""
from __future__ import annotations

import contextlib
import csv
import os
import queue
import re
import secrets
import shutil
import string
import sys
import tempfile
import threading
import time
import tkinter as tk
import xml.etree.ElementTree as ET
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any, Callable, Optional

from . import __version__, archive, backup, dialogs, favedit, favio, favmap, favorites, geocode, mapview, install, maps, qr, theme, typeicons, widgets
from .adb import ROOT, Adb, AdbError, Cancelled, Device
from .config import Config
from .i18n import I18n
from .messages import translate_adb_message
from .widgets import (FButton, FCheck, FEntry, FIconButton, FScrollbar, FSearch, FImageLink, FLine, FLink, FProgress, FRadio, FSelect,
                      NavItem, RoundFrame, px)

ITEM_KEYS = [i.key for i in backup.ITEMS]
LANG_CODES = ["system", "pl", "en"]
THEME_CODES = ["system", "light", "dark"]
CONSOLE_CODES = ["on", "off"]
URL_OFFICIAL = "https://automapa.pl"
URL_VIDEO = "https://youtu.be/hHXYaecSXUQ"  # poradnik: debugowanie USB
URL_OLDER = "https://apkpure.com/pl/automapa-offline-navigation/pl.aqurat.automapa/versions"
URL_MAPS = "https://www.automapa.pl/nawigacja/pobierz"
URL_AUTHOR = "https://likoton.pl"
URL_GITHUB = "https://github.com/likot180/AutoMapa-Android-Manager"
URL_BUYCOFFEE = "https://buycoffee.to/likoton"
URL_REVOLUT = "https://revolut.me/piotr7c5k"

# glify Segoe Fluent Icons / Segoe MDL2 Assets
ICONS = {
    "edit": "", "favorites": "", "convert": "",
    "connection": "", "backup": "", "create": "", "restore": "",
    "install": "", "prog": "", "maps": "", "settings": "", "about": "",
    "chev_down": "", "chev_right": "",
}
PAGE_PARENT = {"create": "backup", "restore": "backup", "prog": "install", "maps": "install",
               "convert": "favorites", "edit": "favorites"}
PARENT_FIRST = {"backup": "create", "install": "prog", "favorites": "edit"}
PARENT_CHILDREN = {"backup": ["create", "restore"], "install": ["prog", "maps"], "favorites": ["edit", "convert"]}
# klucze tłumaczeń podpozycji menu (utworzone, zanim doszły kolejne grupy: backup -> nav_<dziecko>)
NAV_CHILD_KEYS = {"create": "nav_create", "restore": "nav_restore", "prog": "nav_install_prog",
                  "maps": "nav_install_maps", "convert": "nav_favorites_convert", "edit": "nav_favorites_edit"}


class ScrollFrame(ttk.Frame):
    """Pionowo przewijana zawartość – nic nie jest ucinane w małym oknie."""

    def __init__(self, parent, bg: str, max_width: Optional[int] = None, pal=None):
        super().__init__(parent)
        # max_width: treść nie rozciąga się ponad ten próg (jak w Ustawieniach Windows 11) – dzięki temu
        # powiększanie okna ponad próg nie wymaga ponownego układania całej strony.
        self.max_width = max_width
        self._width_job = None
        self._pending_width = 0
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, background=bg)
        self.vbar = FScrollbar(self, pal, "vertical", self.canvas.yview, bg=bg)
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner)
        self.canvas.bind("<Configure>", self._on_canvas)

    def _on_scroll(self, lo, hi) -> None:
        self.vbar.set(lo, hi)
        if float(lo) <= 0.0 and float(hi) >= 1.0:
            self.vbar.pack_forget()
        elif not self.vbar.winfo_ismapped():
            self.vbar.pack(side="right", fill="y")

    def _on_inner(self, _e=None) -> None:
        self.canvas.configure(scrollregion=(0, 0, self.inner.winfo_reqwidth(), self.inner.winfo_reqheight()))

    def _on_canvas(self, e) -> None:
        """Szerokość treści jest stosowana z opóźnieniem: podczas przeciągania krawędzi okna zdarzeń jest
        dziesiątki na sekundę, a każde wymusza ułożenie od nowa wszystkich kontrolek strony (to powodowało
        lag i artefakty). Treść zachowuje poprzedni układ, a nowy liczymy raz po zakończeniu zmiany."""
        width = min(e.width, self.max_width) if self.max_width else e.width
        self._pending_width = width
        if getattr(self, "_applied_width", None) is None:  # pierwszy układ – od razu
            self._flush_width()
            return
        if self._width_job is not None:
            self.after_cancel(self._width_job)
        self._width_job = self.after(110, self._flush_width)

    def _flush_width(self) -> None:
        self._width_job = None
        if self._pending_width != getattr(self, "_applied_width", None):
            self._applied_width = self._pending_width
            self.canvas.itemconfigure(self._win, width=self._pending_width)

    def see(self, widget: tk.Misc) -> None:
        """Przewija stronę tak, aby widżet z fokusem (Tab) był widoczny."""
        try:
            self.update_idletasks()
            total = max(self.inner.winfo_reqheight(), 1)
            top, view = self.canvas.canvasy(0), self.canvas.winfo_height()
            y = widget.winfo_rooty() - self.inner.winfo_rooty()
            h = widget.winfo_height()
            if y < top:
                self.canvas.yview_moveto(max(y - 20, 0) / total)
            elif y + h > top + view:
                self.canvas.yview_moveto(min(y + h - view + 20, total) / total)
        except tk.TclError:
            pass

    def can_scroll(self) -> bool:
        return self.inner.winfo_reqheight() > self.canvas.winfo_height()

    def scroll(self, units: int) -> None:
        if self.can_scroll():
            self.canvas.yview_scroll(units, "units")

    def to_top(self) -> None:
        self.canvas.yview_moveto(0)


# ----------------------------------------------------------------------
class App:
    def __init__(self, root: tk.Tk, cfg: Config, adb: Optional[Adb]):
        self.root, self.cfg, self.adb = root, cfg, adb
        self.i18n = I18n(cfg.language)
        self.t = self.i18n.t
        widgets.translate = lambda key: self.i18n.t(key)  # etykiety menu pól tekstowych w bieżącym języku
        widgets.init_scale(root)

        # --- zmienne (przeżywają przebudowę interfejsu) ---
        self.mode = tk.StringVar(value="all")
        self.item_vars = {k: tk.BooleanVar(value=True) for k in ITEM_KEYS}
        self.size_vars = {k: tk.StringVar() for k in ITEM_KEYS + ["__all__"]}
        self.extra_var = tk.BooleanVar(value=True)
        default_dest = cfg.last_backup_dir or str(
            (Path.home() / "Documents") if (Path.home() / "Documents").exists() else Path.home()
        )
        self.dest_var = tk.StringVar(value=default_dest)
        self.r_file_var = tk.StringVar(value=cfg.last_restore_file)
        self.r_mode = tk.StringVar(value="all")
        self.r_item_vars = {k: tk.BooleanVar(value=True) for k in ITEM_KEYS}
        self.r_size_vars = {k: tk.StringVar() for k in ITEM_KEYS}
        self.r_extra_var = tk.BooleanVar(value=True)
        self.replace_var = tk.BooleanVar(value=True)
        self.apk_var = tk.StringVar(value=cfg.last_apk_file)
        self.map_file_var = tk.StringVar(value=cfg.last_map_file)
        self.map_name_var = tk.StringVar()
        self.restore_info = tk.StringVar()
        self.extra_info = tk.StringVar()
        self.apk_info = tk.StringVar()
        self.map_info = tk.StringVar()
        self.map_target = tk.StringVar()
        self.storage_note = tk.StringVar()
        self.fav_var = tk.StringVar(value=cfg.last_fav_file)
        self.fav_out_var = tk.StringVar()
        self.fav_info = tk.StringVar()
        self.fav_doc: Optional[favedit.FavDoc] = None

        # --- stan ---
        self.devices: list[Device] = []
        self.serial: Optional[str] = None
        self.dev_error: Optional[str] = None
        self.probe: dict[str, dict] = {}
        self.scan_result: Optional[backup.ScanResult] = None
        self.content: Optional[backup.ArchiveContent] = None
        self.storages: list[maps.Storage] = [maps.Storage("internal", "/sdcard")]
        self.storage_idx = 0
        self.busy = False
        self.cancel_event = threading.Event()
        self.log_lines: list[str] = []  # dziennik bieżącej (lub ostatniej) operacji
        self._op_title = ""
        self._op_status = ""
        self.page = "connection"
        self._wrapping: list = []
        self._wrap_job = None
        self._wrap_target = 0
        self._wrap_applied = None
        self._expanded = {"backup": False, "install": False, "favorites": False}
        self._last_key = None
        self._queue: queue.Queue = queue.Queue()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._logo = None
        self._images: list = []
        self.pal = theme.apply(root, cfg.theme)
        theme.set_titlebar(root, self.pal.name == "dark")

        for v in (self.mode, self.extra_var, self.r_mode, *self.item_vars.values()):
            v.trace_add("write", lambda *a: self._refresh_states())
        self.apk_var.trace_add("write", lambda *a: self._on_apk_changed())
        self.map_file_var.trace_add("write", lambda *a: self._on_map_file_changed())
        self.map_name_var.trace_add("write", lambda *a: self._update_map_target())
        self.fav_var.trace_add("write", lambda *a: self._on_fav_changed())

        self._build()
        self._render_status()
        self._refresh_states()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.bind_all("<MouseWheel>", lambda e: self._on_wheel(-1 if e.delta > 0 else 1, e))
        root.bind_all("<Button-4>", lambda e: self._on_wheel(-1, e))
        root.bind_all("<Button-5>", lambda e: self._on_wheel(1, e))
        root.after(80, self._pump)
        self._monitor_thread = None
        if self.adb:
            self._monitor_thread = threading.Thread(target=self._monitor, daemon=True)
            self._monitor_thread.start()

    # ------------------------------------------------------------------
    # okna komunikatów w stylu aplikacji
    # ------------------------------------------------------------------
    def _toggle_fullscreen(self, _e=None) -> None:
        """F11: pełny ekran okna aplikacji."""
        self.root.attributes("-fullscreen", not bool(self.root.attributes("-fullscreen")))

    def dlg_parent(self):
        """Okno nadrzędne dla okien dialogowych: podgląd mapy na pełnym ekranie zasłania aplikację, więc
        formularze muszą się pokazać nad nim (a nie za nim)."""
        win = getattr(self, "_map_win", None)
        try:
            if win is not None and win.winfo_exists() and win.attributes("-fullscreen"):
                return win
        except tk.TclError:
            pass
        return self.root

    def info(self, text: str, title: Optional[str] = None) -> None:
        dialogs.dialog(self, "info", title or self.t("info"), text, [(self.t("btn_ok"), True)])

    def warn(self, text: str, title: Optional[str] = None) -> None:
        dialogs.dialog(self, "warning", title or self.t("info"), text, [(self.t("btn_ok"), True)])

    def error(self, text: str) -> None:
        dialogs.dialog(self, "error", self.t("error"), text, [(self.t("btn_ok"), True)])

    def ask(self, text: str, title: Optional[str] = None, cancel: bool = False, kind: str = "question") -> Any:
        t = self.t
        buttons = [(t("btn_yes"), True), (t("btn_no"), False)]
        if cancel:
            buttons.append((t("btn_cancel"), None))
        return dialogs.dialog(self, kind, title or t("confirm"), text, buttons,
                              cancel_value=None if cancel else False)

    # ------------------------------------------------------------------
    # wątki -> UI
    # ------------------------------------------------------------------
    def post(self, fn: Callable, *args) -> None:
        self._queue.put((fn, args))

    def _pump(self) -> None:
        try:
            while True:
                fn, args = self._queue.get_nowait()
                try:
                    fn(*args)
                except tk.TclError:
                    pass
        except queue.Empty:
            pass
        if not self._stop.is_set():
            self.root.after(80, self._pump)

    def _on_tab_key(self, _e=None) -> None:
        self._tab_nav = True
        self.root.after(250, lambda: setattr(self, "_tab_nav", False))

    def _on_focus_in(self, e) -> None:
        """Tab: strona przewija się do kontrolki, która dostała fokus (tylko przy przechodzeniu klawiszem Tab –
        fokus nadany programowo, np. polu edycji komórki tabeli, nie przesuwa strony)."""
        sf = getattr(self, "scroll", None)
        if not getattr(self, "_tab_nav", False):
            return
        try:
            if sf is not None and str(e.widget).startswith(str(sf.inner)):
                sf.see(e.widget)
        except tk.TclError:
            pass

    def _on_wheel(self, units: int, e) -> None:
        if isinstance(e.widget, (tk.Text, tk.Listbox, ttk.Treeview)):
            return  # własne przewijanie dziennika / listy rozwijanej
        try:
            if e.widget.winfo_toplevel() is not self.root:
                return  # okno dialogowe lub mapa: nie przewijaj strony w tle
        except (tk.TclError, AttributeError, KeyError):
            return
        sf =getattr(self, "scroll", None)
        if sf is not None and sf.winfo_exists():
            sf.scroll(units)

    def _on_close(self) -> None:
        t = self.t
        if self.busy and not self.ask(t("confirm_close")):
            return
        stop_adb = False
        if self.adb:
            answer = self.ask(t("confirm_close_adb"), cancel=True)
            if answer is None:
                return
            stop_adb = answer
        self._stop.set()
        self.cancel_event.set()
        self._wake.set()
        if self.adb:
            self.adb.kill_all()
            if stop_adb:
                if self._monitor_thread is not None:
                    self._monitor_thread.join(3)  # żeby monitor nie uruchomił serwera ponownie
                try:
                    self.adb.run(["kill-server"], timeout=10)
                except AdbError:
                    pass
        self.root.destroy()

    # ------------------------------------------------------------------
    # monitorowanie urządzeń
    # ------------------------------------------------------------------
    def _monitor(self) -> None:
        while not self._stop.is_set():
            try:
                devs, err = self.adb.devices(), None
            except AdbError as e:
                devs, err = [], str(e)
            self.post(self._on_devices, devs, err)
            self._wake.wait(2.5)
            self._wake.clear()

    def current_device(self) -> Optional[Device]:
        for d in self.devices:
            if d.serial == self.serial:
                return d
        return None

    def ready_device(self) -> Optional[Device]:
        d = self.current_device()
        return d if d and d.ready else None

    def _on_devices(self, devs: list, err: Optional[str]) -> None:
        self.devices, self.dev_error = devs, err
        serials = [d.serial for d in devs]
        if self.serial not in serials:
            pool = [d for d in devs if d.ready] or devs
            self.serial = pool[0].serial if pool else None
        dev = self.current_device()
        key = (dev.serial, dev.state) if dev else None
        if key != self._last_key:
            self._last_key = key
            self.scan_result = None
            if dev and dev.ready:
                threading.Thread(target=self._probe_worker, args=(dev.serial,), daemon=True).start()
            else:
                self._set_storages([maps.Storage("internal", "/sdcard")])
            self._update_size_labels()
        self._render_status()
        self._refresh_states()

    def _probe_worker(self, serial: str) -> None:
        try:
            info = self.adb.device_info(serial)
        except AdbError:
            info = {}
        self.post(self._on_probe, serial, info)
        self._scan_worker(serial)
        try:
            storages = maps.detect_storages(self.adb, serial)
        except AdbError:
            storages = [maps.Storage("internal", "/sdcard")]
        self.post(self._on_storages, serial, storages)

    def _scan_worker(self, serial: str) -> None:
        try:
            res = backup.scan(self.adb, serial)
        except (AdbError, OSError):
            res = None
        self.post(self._on_scan, serial, res)

    def _on_probe(self, serial: str, info: dict) -> None:
        self.probe[serial] = info
        self._render_status()

    def _on_scan(self, serial: str, res) -> None:
        if serial != self.serial:
            return
        self.scan_result = res
        self._update_size_labels(failed=res is None)
        self._refresh_states()

    def _on_storages(self, serial: str, storages: list) -> None:
        if serial == self.serial:
            self._set_storages(storages)

    def _rescan(self) -> None:
        dev = self.ready_device()
        if not dev or self.busy:
            return
        self.scan_result = None
        self._update_size_labels()
        threading.Thread(target=self._scan_worker, args=(dev.serial,), daemon=True).start()

    def _refresh_now(self) -> None:
        self._wake.set()
        self._rescan()

    # ------------------------------------------------------------------
    # szkielet interfejsu: pasek boczny + strony
    # ------------------------------------------------------------------
    def _build(self) -> None:
        t, p = self.t, self.pal
        for w in self.root.winfo_children():
            w.destroy()
        self._wrapping = []
        self._wrap_applied = None  # nowe etykiety muszą dostać zawijanie przy pierwszym układzie
        self.root.title(t("app_title"))
        for parent, children in PARENT_CHILDREN.items():
            self._expanded[parent] = self.page in children

        body = tk.Frame(self.root, background=p.bg)
        body.pack(fill="both", expand=True)
        self._body = body
        sidebar = tk.Frame(body, background=p.bg, width=px(290))
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        content = ttk.Frame(body)
        content.pack(side="left", fill="both", expand=True)
        self._build_sidebar(sidebar)

        self.scroll = ScrollFrame(content, p.bg, max_width=px(1120), pal=p)
        if not getattr(self, "_focus_bound", False):  # _build jest wołane też przy zmianie motywu
            self._focus_bound = True
            self._tab_nav = False
            self.root.bind_all("<FocusIn>", self._on_focus_in, add="+")
            for seq in ("<Tab>", "<ISO_Left_Tab>"):
                self.root.bind_all(seq, self._on_tab_key, add="+")
            self.root.bind_all("<Button-1>", lambda e: setattr(self, "_tab_nav", False), add="+")
            self.root.bind("<F11>", self._toggle_fullscreen)
        self.scroll.pack(fill="both", expand=True)
        self._build_footer(content)
        container = ttk.Frame(self.scroll.inner, padding=(px(36), px(26), px(36), px(26)))
        container.pack(fill="both", expand=True)
        container.bind("<Configure>", lambda e: self._on_container_width(e.width))
        # po zakończeniu zmiany rozmiaru / maksymalizacji okno jest odświeżane jednorazowo (bez migotania)
        self._settle_job = None
        self._last_state = self.root.state()
        if not getattr(self, "_root_configure_bound", False):  # _build jest wywoływane też przy zmianie motywu
            self._root_configure_bound = True
            self.root.bind("<Configure>", self._on_root_configure, add="+")

        self.pages: dict[str, ttk.Frame] = {}
        builders = {
            "connection": self._build_connection,
            "create": self._build_create,
            "restore": self._build_restore,
            "prog": self._build_prog,
            "maps": self._build_maps,
            "edit": self._build_edit,
            "convert": self._build_convert,
            "settings": self._build_settings,
            "about": self._build_about,
        }
        for key, builder in builders.items():
            frame = ttk.Frame(container)
            self.pages[key] = frame
            builder(frame)
        self._show_page(self.page)
        self._update_size_labels()
        self._update_restore_labels()
        self._on_apk_changed()
        self._on_map_file_changed()
        self._on_fav_changed()
        self._apply_minsize()
        if self.busy:  # przebudowa interfejsu w trakcie operacji (nie powinna się zdarzać) – zachowaj stopkę
            self._show_footer()

    # ------------------------------------------------------------------
    # stopka z bieżącą operacją (widoczna na każdej stronie, gdy coś trwa)
    # ------------------------------------------------------------------
    def _build_footer(self, parent) -> None:
        """Pasek postępu na dole kolumny treści (obok przycisków Ustawienia i O programie w panelu bocznym).
        Pojawia się tylko podczas operacji; dziennik (jeśli włączony) jest w nim, nie na stronach."""
        t, p = self.t, self.pal
        self._footer_job = None
        self.footer = tk.Frame(parent, background=p.bg)
        card = RoundFrame(self.footer, p.card, p.bg, radius=8, pad=16)
        card.pack(fill="x", padx=px(36), pady=(0, px(14)))
        self._footer_card = card
        self._footer_right = -1
        self.footer.bind("<Configure>", lambda e: self._fit_footer())
        self.scroll.canvas.bind("<Configure>", lambda e: self._fit_footer(), add=True)
        inner = card.inner
        inner.columnconfigure(0, weight=1)
        self.footer_title = ttk.Label(inner, style="CardH3.TLabel", text=self._op_title)
        self.footer_title.grid(row=0, column=0, sticky="w")
        self.footer_toggle: Optional[FLink] = None
        self.footer_log: Optional[tk.Text] = None
        self.footer_logbox: Optional[RoundFrame] = None
        if self.cfg.console == "on":
            self.footer_toggle = FLink(inner, p, "", command=self._toggle_log, bg=p.card)
            self.footer_toggle.grid(row=0, column=1, sticky="e")
        self.footer_bar = FProgress(inner, p, bg=p.card)
        self.footer_bar.grid(row=1, column=0, sticky="ew", pady=(px(10), px(4)))
        self.footer_cancel = self._btn(inner, t("btn_cancel"), lambda: self.cancel_event.set(), minwidth=100)
        self.footer_cancel.grid(row=1, column=1, rowspan=2, padx=(px(14), 0))
        st = tk.Frame(inner, background=p.card)
        st.grid(row=2, column=0, sticky="ew")
        self.footer_pct = ttk.Label(st, style="CardMuted.TLabel", width=5, anchor="e")
        self.footer_pct.pack(side="right")
        self.footer_status = ttk.Label(st, style="CardMuted.TLabel", anchor="w", width=1, text=self._op_status)
        self.footer_status.pack(side="left", fill="x", expand=True)
        if self.cfg.console == "on":
            self.footer_logbox = RoundFrame(inner, p.input_fill, p.card, radius=6, pad=8)
            self.footer_logbox.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(px(10), 0))
            box = self.footer_logbox.inner
            box.columnconfigure(0, weight=1)
            self.footer_log = tk.Text(box, height=7, wrap="word", state="disabled", relief="flat", borderwidth=0,
                                      highlightthickness=0, background=p.input_fill, foreground=p.fg,
                                      insertbackground=p.fg, font=theme.F["mono"], padx=4, pady=2,
                                      selectbackground=p.accent, selectforeground=p.accent_fg)
            self.footer_log.grid(row=0, column=0, sticky="ew")
            widgets.attach_text_menu(self.footer_log, p)
            sb = FScrollbar(box, p, "vertical", self.footer_log.yview, bg=p.input_fill)
            sb.grid(row=0, column=1, sticky="ns")
            self.footer_log.configure(yscrollcommand=sb.set)
            if self.log_lines:
                self.footer_log.configure(state="normal")
                self.footer_log.insert("end", "\n".join(self.log_lines) + "\n")
                self.footer_log.configure(state="disabled")
                self.footer_log.see("end")
            self._apply_log_collapsed()

    def _fit_footer(self) -> None:
        """Pasek ma tę samą szerokość co karty na stronie: bez paska przewijania i nie szerzej niż treść."""
        total = self.footer.winfo_width()
        view = self.scroll.canvas.winfo_width()
        if total <= 1 or view <= 1:
            return
        right = px(36) + max(0, total - min(view, px(1120)))
        if right != self._footer_right:
            self._footer_right = right
            self._footer_card.pack_configure(padx=(px(36), right))

    def _apply_log_collapsed(self) -> None:
        if self.footer_logbox is None or self.footer_toggle is None:
            return
        if self.cfg.console_collapsed == "1":
            self.footer_logbox.grid_remove()
            self.footer_toggle.set_text(self.t("console_show"))
        else:
            self.footer_logbox.grid()
            self.footer_toggle.set_text(self.t("console_hide"))

    def _toggle_log(self) -> None:
        self.cfg.console_collapsed = "0" if self.cfg.console_collapsed == "1" else "1"
        self.cfg.save()
        self._apply_log_collapsed()

    def _schedule_footer(self, title: str) -> None:
        """Pokazuje stopkę dopiero, gdy operacja trwa dłużej niż chwilę (krótkie nie powinny jej migać)."""
        self._op_title = self._op_status = title
        self.footer_title.configure(text=title)
        self.footer_status.configure(text=title)
        self.footer_pct.configure(text="")
        if self._footer_job is not None:
            self.root.after_cancel(self._footer_job)
        self._footer_job = self.root.after(400, self._show_footer)

    def _show_footer(self) -> None:
        self._footer_job = None
        if self.busy and not self.footer.winfo_ismapped():
            self.footer_bar.start()
            self.footer.pack(side="bottom", fill="x", before=self.scroll)

    def _hide_footer(self) -> None:
        if self._footer_job is not None:
            self.root.after_cancel(self._footer_job)
            self._footer_job = None
        self.footer_bar.stop()
        self.footer.pack_forget()

    def _apply_minsize(self) -> None:
        """Minimalna wysokość okna = wysokość paska bocznego przy rozwiniętych wszystkich grupach."""
        self.root.update_idletasks()
        sub_keys = {c for children in PARENT_CHILDREN.values() for c in children}
        gap = 2 * px(1)
        need = self._side_head.winfo_reqheight() + px(22) + px(14)
        for key, wrap in self.nav_wrap.items():
            if key in sub_keys:
                continue  # liczone razem z grupą nadrzędną
            extra = px(1) + px(16) if key == "about" else gap
            need += wrap.winfo_reqheight() + extra
            if key in PARENT_CHILDREN:  # podpozycje liczymy, nawet gdy grupa jest zwinięta
                need += sum(self.nav_wrap[c].winfo_reqheight() + gap for c in PARENT_CHILDREN[key])
        need += px(12)
        min_w = self.root.minsize()[0] or px(980)
        self.root.minsize(min_w, max(need, px(480)))

    def _build_sidebar(self, sb: tk.Frame) -> None:
        t, p = self.t, self.pal
        head = tk.Frame(sb, background=p.bg)
        head.pack(fill="x", padx=px(20), pady=(px(22), px(14)))
        self._side_head = head
        try:
            self._logo = tk.PhotoImage(file=str(ROOT / "assets" / "icon-48.png"))
            tk.Label(head, image=self._logo, background=p.bg).pack(side="left", padx=(0, px(12)))
        except tk.TclError:
            pass
        titles = tk.Frame(head, background=p.bg)
        titles.pack(side="left", fill="x", expand=True)
        tk.Label(titles, text=t("app_title"), font=theme.F["h3"], background=p.bg, foreground=p.fg,
                 anchor="w", justify="left", wraplength=px(185)).pack(fill="x")
        status = tk.Frame(titles, background=p.bg)
        status.pack(fill="x", pady=(px(3), 0))
        self.side_dot = tk.Label(status, background=p.bg, borderwidth=0)
        self.side_dot.pack(side="left", padx=(0, px(7)))
        self.side_dev = tk.Label(status, text="", font=theme.F["small"], background=p.bg,
                                 foreground=p.muted, anchor="w")
        self.side_dev.pack(side="left")

        self.nav: dict[str, NavItem] = {}
        self.nav_wrap: dict[str, tk.Frame] = {}
        self.sub_frames: dict[str, tk.Frame] = {}

        def add(parent, key, text_key, command, indent=0, chevron="", side="top", pady=None):
            wrap = tk.Frame(parent, background=p.bg)
            wrap.pack(fill="x", padx=px(10), pady=pady if pady is not None else px(1), side=side)
            item = NavItem(wrap, p, key, t(text_key), command, ICONS.get(key, ""), indent, chevron)
            item.pack(fill="x")
            self.nav[key], self.nav_wrap[key] = item, wrap
            return item

        # na dole (od dołu): O programie, a nad nim Ustawienia; odstęp od dolnej krawędzi okna
        add(sb, "about", "nav_about", lambda: self._show_page("about"), side="bottom", pady=(px(1), px(16)))
        add(sb, "settings", "nav_settings", lambda: self._show_page("settings"), side="bottom")
        add(sb, "connection", "nav_connection", lambda: self._show_page("connection"))
        for parent, children in PARENT_CHILDREN.items():
            chev = ""
            if theme.ICON_FAMILY:
                chev = "up" if self._expanded[parent] else "down"
            add(sb, parent, f"nav_{parent}", lambda pr=parent: self._toggle_parent(pr), chevron=chev)
            sub = tk.Frame(sb, background=p.bg)
            self.sub_frames[parent] = sub
            for child in children:
                add(sub, child, NAV_CHILD_KEYS[child],lambda c=child: self._show_page(c), indent=24)
            if self._expanded[parent]:
                sub.pack(fill="x")
        # kolejność przechodzenia klawiszem Tab = kolejność na ekranie (Ustawienia i O programie na końcu)
        order = [self.nav_wrap["connection"]]
        for parent in PARENT_CHILDREN:
            order += [self.nav_wrap[parent], self.sub_frames[parent]]
        order += [self.nav_wrap["settings"], self.nav_wrap["about"]]
        for w in order:
            w.lift()

    def _set_parent_state(self, parent: str, expanded: bool) -> None:
        with widgets.frozen(self.root):
            self._expanded[parent] = expanded
            sub = self.sub_frames[parent]
            if expanded:
                sub.pack(fill="x", after=self.nav_wrap[parent])
            else:
                sub.pack_forget()
            if theme.ICON_FAMILY:
                self.nav[parent].set_chevron("up" if expanded else "down")

    def _toggle_parent(self, parent: str) -> None:
        with widgets.frozen(self.root):
            if self._expanded[parent] and self.page in PARENT_CHILDREN[parent]:
                self._set_parent_state(parent, False)
            else:
                self._set_parent_state(parent, True)
                if self.page not in PARENT_CHILDREN[parent]:
                    self._show_page(PARENT_FIRST[parent])

    def _show_page(self, key: str) -> None:
        with widgets.frozen(self.root):  # strona pojawia się w całości, bez dorysowywania po kawałku
            self.page = key
            for frame in self.pages.values():
                frame.pack_forget()
            self.pages[key].pack(fill="both", expand=True)
            for k, item in self.nav.items():
                item.set_selected(k == key)
            parent = PAGE_PARENT.get(key)
            if parent and not self._expanded[parent]:
                self._set_parent_state(parent, True)
            self.scroll.to_top()
        self.root.after(30, lambda: self.scroll.winfo_exists() and self.scroll._on_inner())

    def _on_root_configure(self, e) -> None:
        if e.widget is not self.root or os.name != "nt":
            return
        if self._settle_job is not None:
            self.root.after_cancel(self._settle_job)
        # krótsze opóźnienie po zmianie stanu (maksymalizacja/przywrócenie), dłuższe po zwykłej zmianie rozmiaru
        state = self.root.state()
        delay = 60 if state != self._last_state else 140
        self._last_state = state
        self._settle_job = self.root.after(delay, self._settle_redraw)

    def _settle_redraw(self) -> None:
        self._settle_job = None
        try:
            import ctypes

            self.root.update_idletasks()  # układ strony dokończony przed odrysowaniem
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            # INVALIDATE | ALLCHILDREN | UPDATENOW (bez ERASE – mniej migotania)
            ctypes.windll.user32.RedrawWindow(hwnd, None, None, 0x0001 | 0x0080 | 0x0100)
        except Exception:  # noqa: BLE001
            pass

    def _on_container_width(self, width: int) -> None:
        """Zawijanie etykiet zależy od szerokości strony. Zdarzeń jest dużo podczas zmiany rozmiaru okna,
        więc łączymy je w jedno przeliczenie wykonywane, gdy kolejka zdarzeń się opróżni."""
        self._wrap_target = max(width - 2 * px(36) - 2 * px(16) - px(6), 320)
        if self._wrap_job is None:
            self._wrap_job = self.root.after_idle(self._apply_wrap)

    def _apply_wrap(self) -> None:
        self._wrap_job = None
        wrap = self._wrap_target
        if wrap == self._wrap_applied:
            return
        self._wrap_applied = wrap
        for lab in self._wrapping:
            try:
                lab.configure(wraplength=wrap)
            except tk.TclError:
                pass

    # ------------------------------------------------------------------
    # pomocnicze budowanie kart i kontrolek
    # ------------------------------------------------------------------
    def _title(self, page, key: str) -> None:
        ttk.Label(page, text=self.t(key), style="H1.TLabel").pack(anchor="w", pady=(0, px(18)))

    def _card(self, parent, pady=(0, 12)) -> tk.Frame:
        rf = RoundFrame(parent, self.pal.card, self.pal.bg, radius=8, pad=16)
        rf.pack(fill="x", pady=(px(pady[0]), px(pady[1])))
        rf.inner.columnconfigure(0, weight=1)
        return rf.inner

    def _wl(self, parent, text="", style="Card.TLabel", **kw) -> ttk.Label:
        lab = ttk.Label(parent, text=text, style=style, justify="left", **kw)
        self._wrapping.append(lab)
        return lab

    def _btn(self, parent, text: str, command: Callable, accent: bool = False, bg: Optional[str] = None,
             minwidth: int = 0) -> FButton:
        return FButton(parent, self.pal, text, command, accent=accent, bg=bg or self.pal.card, minwidth=minwidth)

    def _radio(self, parent, text: str, var: tk.StringVar, value: str) -> FRadio:
        return FRadio(parent, self.pal, text, var, value, bg=self.pal.card)

    def _check(self, parent, text: str, var: tk.BooleanVar) -> FCheck:
        return FCheck(parent, self.pal, text, var, bg=self.pal.card)

    def _path_row(self, parent, row: int, var: tk.StringVar, browse: Callable) -> tk.Frame:
        frame = tk.Frame(parent, background=self.pal.card)
        frame.grid(row=row, column=0, columnspan=2, sticky="ew")
        frame.columnconfigure(0, weight=1)
        FEntry(frame, self.pal, var, bg=self.pal.card).grid(row=0, column=0, sticky="ew")
        self._btn(frame, self.t("btn_browse"), browse).grid(row=0, column=1, padx=(px(8), 0))
        return frame

    def _sep(self, parent, row: int, span: int = 2, pady=(12, 12)) -> None:
        FLine(parent, self.pal).grid(row=row, column=0, columnspan=span, sticky="ew", pady=(px(pady[0]), px(pady[1])))

    # ------------------------------------------------------------------
    # strona: Połączenie
    # ------------------------------------------------------------------
    def _build_connection(self, page) -> None:
        t, p = self.t, self.pal
        self._title(page, "page_connection")
        card = self._card(page)
        self.status_title = ttk.Label(card, style="Title.TLabel")
        self.status_title.grid(row=0, column=0, sticky="w")
        self.status_detail = self._wl(card)
        self.status_detail.grid(row=1, column=0, sticky="w", pady=(px(6), 0))
        self.status_wifi = self._wl(card, style="CardMuted.TLabel")
        self.status_wifi.grid(row=2, column=0, sticky="w", pady=(px(6), 0))
        self.dev_row = tk.Frame(card, background=p.card)
        self.dev_row.grid(row=3, column=0, sticky="ew", pady=(px(10), 0))
        ttk.Label(self.dev_row, text=t("device_label"), style="Card.TLabel").pack(side="left")
        self.dev_select = FSelect(self.dev_row, p, [], 0, on_change=self._on_dev_selected, bg=p.card, width=420)
        self.dev_select.pack(side="left", padx=px(10))
        btns = tk.Frame(card, background=p.card)
        btns.grid(row=4, column=0, sticky="w", pady=(px(16), 0))
        self.btn_refresh = self._btn(btns, t("btn_refresh"), self._refresh_now, accent=True, minwidth=110)
        self.btn_wifi = self._btn(btns, t("btn_wifi"), self._open_wifi)
        self.btn_disable = self._btn(btns, t("btn_disable"), self._open_disable)
        for i, b in enumerate((self.btn_refresh, self.btn_wifi, self.btn_disable)):
            b.pack(side="left", padx=(0 if i == 0 else px(8), 0))

        self.instr_holder = tk.Frame(page, background=p.bg)
        self.instr_card = self._card(self.instr_holder)
        ttk.Label(self.instr_card, text=t("instr_title"), style="CardH3.TLabel").grid(row=0, column=0, sticky="w")
        self._wl(self.instr_card, t("st_nodev_detail")).grid(row=1, column=0, sticky="w", pady=(px(8), 0))
        video = tk.Frame(self.instr_card, background=p.card)  # „Obejrzyj poradnik: youtu.be/…” (odnośnik)
        video.grid(row=2, column=0, sticky="w", pady=(px(4), px(8)))
        ttk.Label(video, text=t("instr_video"), style="Card.TLabel").pack(side="left")
        FLink(video, p, URL_VIDEO.removeprefix("https://"), URL_VIDEO, bg=p.card).pack(side="left", padx=(px(2), 0))
        FLine(self.instr_card, p).grid(row=3, column=0, sticky="ew")
        ttk.Label(self.instr_card, text=t("instr_wifi_title"), style="CardH3.TLabel").grid(
            row=4, column=0, sticky="w", pady=(px(12), 0))
        self._wl(self.instr_card, t("st_nodev_wifi")).grid(row=5, column=0, sticky="w", pady=(px(8), 0))

    # ------------------------------------------------------------------
    # strona: Utwórz kopię zapasową
    # ------------------------------------------------------------------
    def _build_create(self, page) -> None:
        t, p = self.t, self.pal
        self._title(page, "page_create")
        card = self._card(page)
        ttk.Label(card, text=t("grp_backup"), style="CardH3.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, px(6)))
        r = 1
        self._radio(card, t("rb_all"), self.mode, "all").grid(row=r, column=0, sticky="w")
        ttk.Label(card, textvariable=self.size_vars["__all__"], style="CardMuted.TLabel").grid(row=r, column=1, sticky="e")
        r += 1
        self._radio(card, t("rb_selected"), self.mode, "selected").grid(row=r, column=0, sticky="w", pady=(px(4), 0))
        self.item_checks = {}
        for item in backup.ITEMS:
            r += 1
            cb = self._check(card, f"{t('item_' + item.key)}   ({item.name})", self.item_vars[item.key])
            cb.grid(row=r, column=0, sticky="w", padx=(px(30), 0))
            ttk.Label(card, textvariable=self.size_vars[item.key], style="CardMuted.TLabel").grid(row=r, column=1, sticky="e")
            self.item_checks[item.key] = cb
        r += 1
        self._sep(card, r)
        r += 1
        self.extra_chk = self._check(card, t("chk_extra"), self.extra_var)
        self.extra_chk.grid(row=r, column=0, columnspan=2, sticky="w")
        r += 1
        self._wl(card, style="CardMuted.TLabel", textvariable=self.extra_info).grid(row=r, column=0, columnspan=2, sticky="w")
        r += 1
        self._wl(card, t("extra_hint"), "CardMuted.TLabel").grid(row=r, column=0, columnspan=2, sticky="w")
        r += 1
        self._sep(card, r)
        r += 1
        self._wl(card, t("sysprefs_note"), "CardMuted.TLabel").grid(row=r, column=0, columnspan=2, sticky="w")

        dest = self._card(page)
        ttk.Label(dest, text=t("grp_dest"), style="CardH3.TLabel").grid(row=0, column=0, sticky="w", pady=(0, px(8)))
        self._path_row(dest, 1, self.dest_var, self._browse_dest)
        self.format_label = ttk.Label(dest, style="CardMuted.TLabel")
        self.format_label.grid(row=2, column=0, columnspan=2, sticky="w", pady=(px(8), 0))
        self._update_format_label()

        bar = tk.Frame(page, background=p.bg)
        bar.pack(fill="x", pady=(px(2), px(14)))
        self.btn_backup = self._btn(bar, t("btn_backup"), self._on_backup, accent=True, bg=p.bg, minwidth=120)
        self.btn_backup.pack(side="left")
        self.btn_rescan = self._btn(bar, t("btn_rescan"), self._rescan, bg=p.bg)
        self.btn_rescan.pack(side="left", padx=px(8))

    # ------------------------------------------------------------------
    # strona: Przywróć kopię zapasową
    # ------------------------------------------------------------------
    def _build_restore(self, page) -> None:
        t, p = self.t, self.pal
        self._title(page, "page_restore")
        card = self._card(page)
        ttk.Label(card, text=t("lbl_archive"), style="CardH3.TLabel").grid(row=0, column=0, sticky="w", pady=(0, px(8)))
        frame = self._path_row(card, 1, self.r_file_var, self._browse_archive)
        self.btn_load = self._btn(frame, t("btn_load"), self._load_archive)
        self.btn_load.grid(row=0, column=2, padx=(px(8), 0))
        self._wl(card, style="CardMuted.TLabel", textvariable=self.restore_info).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(px(10), 0))

        items = self._card(page)
        r = 0
        self._radio(items, t("rb_r_all"), self.r_mode, "all").grid(row=r, column=0, columnspan=2, sticky="w")
        r += 1
        self._radio(items, t("rb_r_sel"), self.r_mode, "selected").grid(row=r, column=0, columnspan=2, sticky="w", pady=(px(4), 0))
        self.r_checks = {}
        for item in backup.ITEMS:
            r += 1
            cb = self._check(items, f"{t('item_' + item.key)}   ({item.name})", self.r_item_vars[item.key])
            cb.grid(row=r, column=0, sticky="w", padx=(px(30), 0))
            ttk.Label(items, textvariable=self.r_size_vars[item.key], style="CardMuted.TLabel").grid(row=r, column=1, sticky="e")
            self.r_checks[item.key] = cb
        r += 1
        self._sep(items, r)
        r += 1
        self.r_extra_chk = self._check(items, t("chk_r_extra"), self.r_extra_var)
        self.r_extra_chk.grid(row=r, column=0, columnspan=2, sticky="w")
        r += 1
        self._check(items, t("chk_replace"), self.replace_var).grid(row=r, column=0, columnspan=2, sticky="w")
        r += 1
        self._sep(items, r)
        r += 1
        self._wl(items, t("sysprefs_note"), "CardMuted.TLabel").grid(row=r, column=0, columnspan=2, sticky="w")

        bar = tk.Frame(page, background=p.bg)
        bar.pack(fill="x", pady=(px(2), px(14)))
        self.btn_restore = self._btn(bar, t("btn_restore"), self._on_restore, accent=True, bg=p.bg, minwidth=120)
        self.btn_restore.pack(side="left")

    # ------------------------------------------------------------------
    # strona: Instalacja programu (APK)
    # ------------------------------------------------------------------
    def _build_prog(self, page) -> None:
        t, p = self.t, self.pal
        self._title(page, "page_prog")
        info = self._card(page)
        self._wl(info, t("inst_official_text")).grid(row=0, column=0, sticky="w")
        FLink(info, p, "automapa.pl", URL_OFFICIAL, bg=p.card).grid(row=1, column=0, sticky="w", pady=(px(2), px(8)))
        self._wl(info, t("inst_older_text")).grid(row=2, column=0, sticky="w")
        FLink(info, p, "apkpure.com", URL_OLDER, bg=p.card).grid(row=3, column=0, sticky="w", pady=(px(2), px(4)))
        self._wl(info, t("inst_older_warning"), "CardMuted.TLabel").grid(row=4, column=0, sticky="w")

        card = self._card(page)
        ttk.Label(card, text=t("inst_apk"), style="CardH3.TLabel").grid(row=0, column=0, sticky="w", pady=(0, px(8)))
        self._path_row(card, 1, self.apk_var, self._browse_apk)
        self._wl(card, style="CardMuted.TLabel", textvariable=self.apk_info).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(px(10), 0))
        self._wl(card, t("inst_overwrite"), "CardMuted.TLabel").grid(row=3, column=0, columnspan=2, sticky="w", pady=(px(6), 0))

        bar = tk.Frame(page, background=p.bg)
        bar.pack(fill="x", pady=(px(2), px(14)))
        self.btn_install = self._btn(bar, t("btn_install"), self._on_install, accent=True, bg=p.bg, minwidth=120)
        self.btn_install.pack(side="left")

    # ------------------------------------------------------------------
    # strona: Wgrywanie map
    # ------------------------------------------------------------------
    def _build_maps(self, page) -> None:
        t, p = self.t, self.pal
        self._title(page, "page_maps")
        info = self._card(page)
        self._wl(info, t("maps_official")).grid(row=0, column=0, sticky="w")
        FLink(info, p, t("maps_link_text"), URL_MAPS, bg=p.card).grid(row=1, column=0, sticky="w", pady=(px(2), 0))
        self._wl(info, t("maps_compat_note"), "CardMuted.TLabel").grid(row=2, column=0, sticky="w", pady=(px(8), 0))

        card = self._card(page)
        ttk.Label(card, text=t("maps_file"), style="CardH3.TLabel").grid(row=0, column=0, sticky="w", pady=(0, px(8)))
        self._path_row(card, 1, self.map_file_var, self._browse_map)
        self._wl(card, style="CardMuted.TLabel", textvariable=self.map_info).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(px(10), 0))

        st = self._card(page)
        ttk.Label(st, text=t("maps_storage"), style="CardH3.TLabel").grid(row=0, column=0, sticky="w", pady=(0, px(8)))
        self.storage_select = FSelect(st, p, self._storage_labels(), self.storage_idx,
                                      on_change=self._on_storage_selected, bg=p.card, width=460)
        self.storage_select.grid(row=1, column=0, sticky="w")
        self._wl(st, style="CardMuted.TLabel", textvariable=self.storage_note).grid(
            row=2, column=0, sticky="w", pady=(px(8), 0))

        dest = self._card(page)
        ttk.Label(dest, text=t("maps_dest"), style="CardH3.TLabel").grid(row=0, column=0, sticky="w", pady=(0, px(8)))
        self._wl(dest, style="Card.TLabel", textvariable=self.map_target).grid(row=1, column=0, sticky="w")
        self._wl(dest, t("maps_replace_warn"), "CardMuted.TLabel").grid(row=2, column=0, sticky="w", pady=(px(6), 0))

        bar = tk.Frame(page, background=p.bg)
        bar.pack(fill="x", pady=(px(2), px(14)))
        self.btn_maps = self._btn(bar, t("btn_maps_install"), self._on_install_map, accent=True, bg=p.bg, minwidth=120)
        self.btn_maps.pack(side="left")

    # ------------------------------------------------------------------
    # strona: Ulubione -> Edytuj (podgląd i edycja default.fav.xml)
    # ------------------------------------------------------------------
    EDIT_COLS = ("name", "desc", "coords", "type", "coll")

    def _build_edit(self, page) -> None:
        t, p = self.t, self.pal
        self._edit_editor = None
        self._edit_sort: Optional[tuple] = getattr(self, "_edit_sort", None)
        self._title(page, "page_edit")
        info = self._card(page)
        self._wl(info, t("edit_intro")).grid(row=0, column=0, sticky="w")

        card = self._card(page)
        ttk.Label(card, text=t("edit_load_head"), style="CardH3.TLabel").grid(row=0, column=0, sticky="w",
                                                                                pady=(0, px(8)))
        sources = (("btn_edit_device", "device"), ("btn_edit_file", "file"), ("btn_edit_backup", "backup"))
        row = tk.Frame(card, background=p.card)
        row.grid(row=1, column=0, sticky="w")
        for i, (key, src) in enumerate(sources):
            self._btn(row, t(key), lambda s=src: self._edit_load(s, merge=False)).pack(
                side="left", padx=(0 if i == 0 else px(8), 0))
        self.edit_status = tk.StringVar()
        self._wl(card, style="CardMuted.TLabel", textvariable=self.edit_status).grid(
            row=2, column=0, sticky="w", pady=(px(12), 0))

        # tabela i przyciski pod nią pojawiają się dopiero po wczytaniu pliku
        holder = tk.Frame(page, background=p.bg)
        self.edit_holder = holder
        tbl = self._card(holder)
        tb = tk.Frame(tbl, background=p.card)
        tb.grid(row=0, column=0, sticky="ew", pady=(0, px(8)))
        # na początku: Dodaj i Importuj (zawsze dostępne), potem akcje na zaznaczonych punktach
        self.edit_add_btn = FIconButton(tb, p, "", "+", self._edit_add_menu, bg=p.card, tip=t("tip_add"))
        self.edit_add_btn.pack(side="left", padx=(0, px(4)))
        self.edit_import_btn = FIconButton(tb, p, "", "↓", self._edit_import_menu, bg=p.card,
                                           tip=t("tip_import"))
        self.edit_import_btn.pack(side="left", padx=(0, px(4)))
        self.edit_export_btn = FIconButton(tb, p, "", "↑", self._edit_export_menu, bg=p.card, tip=t("tip_export"))
        self.edit_export_btn.pack(side="left", padx=(0, px(4)))
        tk.Frame(tb, background=p.border, width=1, height=px(22)).pack(side="left", padx=(px(6), px(10)))
        self.edit_tools = [
            FIconButton(tb, p, "", "×", self._edit_delete_selected, bg=p.card, tip=t("tip_delete")),
            FIconButton(tb, p, "", "→", self._edit_move_menu, bg=p.card, tip=t("tip_move")),
            FIconButton(tb, p, "", "▤", self._edit_save_selection, bg=p.card, tip=t("tip_save_sel")),
            FIconButton(tb, p, "", "⌖", self._edit_map_selected, bg=p.card, tip=t("tip_map_sel")),
        ]
        for b in self.edit_tools:
            b.pack(side="left", padx=(0, px(4)))
        self.edit_sel_label = ttk.Label(tb, style="CardMuted.TLabel")
        self.edit_sel_label.pack(side="left", padx=(px(10), 0))
        # wyszukiwarka (po prawej): filtruje wiersze po nazwie, opisie, współrzędnych, typie i kolekcji
        self._edit_query = tk.StringVar()
        self._edit_query_job = None
        srow = tk.Frame(tbl, background=p.card)  # w szerokim oknie leży na prawo od ikon, w wąskim pod nimi
        self.edit_search = FSearch(srow, p, self._edit_query, width=280, bg=p.card, placeholder=t("edit_search_hint"))
        self.edit_search.pack(side="right")
        # liczba trafień obok wyszukiwarki (stała szerokość – układ się nie przesuwa podczas pisania)
        self._edit_found = tk.StringVar()
        found_lbl = ttk.Label(srow, textvariable=self._edit_found, style="CardMuted.TLabel", width=20, anchor="e")
        found_lbl.pack(side="right", padx=(0, px(10)))
        self._edit_query.trace_add("write", lambda *a: self._edit_query_changed())

        # wąskie okno: w pasku zostaje sama ikona lupy, a pole wyszukiwania rozwija się nad prawym górnym rogiem tabeli
        search_open = [False]
        search_btn = FIconButton(tb, p, "", "⌕", lambda: toggle_search(), bg=p.card, tip=t("edit_search_hint"))
        narrow = [False]

        def toggle_search(force: Optional[bool] = None) -> None:
            search_open[0] = (not srow.winfo_ismapped()) if force is None else force
            fit_search()
            if search_open[0]:
                self.edit_search.entry.focus_set()

        def maybe_close(_e=None) -> None:
            if narrow[0]:
                toggle_search(False)

        self.edit_search.entry.bind("<Escape>", lambda e: (self._edit_query.set(""), maybe_close()), add="+")

        def fit_search(_e=None) -> None:
            """Wyszukiwarka: obok ikon, a gdy brakuje miejsca – ikona lupy rozwijająca pole nad tabelą."""
            used = sum(w.winfo_reqwidth() + px(8) for w in tb.winfo_children() if w is not search_btn)
            total = tb.winfo_width() - px(14)  # prawa krawędź wyszukiwarki = prawa krawędź tabeli (bez paska przewijania)
            extra = found_lbl.winfo_reqwidth() + px(10)  # etykieta „Znaleziono” (tylko w szerokim oknie)
            if total <= 1:
                return
            if total - used >= px(280) + extra + px(16):
                narrow[0] = False
                if not found_lbl.winfo_manager():
                    found_lbl.pack(side="right", padx=(0, px(10)))
                search_btn.pack_forget()
                srow.place_forget()
                self.edit_search.pack_configure(padx=0)
                srow.configure(padx=0, pady=0)
                srow.grid(row=0, column=0, sticky="e", padx=(0, px(14)), pady=(0, px(8)))  # w osi z przyciskami
                width = px(280)
            else:
                if not narrow[0] and self._edit_query.get():
                    search_open[0] = True  # filtr aktywny przy przejściu na wąski widok: pole zostaje widoczne
                narrow[0] = True
                if not found_lbl.winfo_manager():
                    found_lbl.pack(side="right", padx=(0, px(10)))
                srow.grid_remove()
                if not search_btn.winfo_ismapped():
                    search_btn.pack(side="right", padx=(0, px(4)), before=self.edit_add_btn)  # pierwsza: zawsze się mieści
                if search_open[0]:
                    # pasek w kolorze karty na całą szerokość tabeli (zasłania nagłówek i obramowanie, więc nie ma
                    # widocznych rogów); pole wyszukiwania leży w nim po prawej, w osi z przyciskiem lupy
                    srow.configure(padx=0, pady=px(6))
                    self.edit_search.pack_configure(padx=(0, px(6)))
                    srow.place(in_=frame, relx=0.0, x=-px(2), y=-px(6), relwidth=1.0, width=px(4), anchor="nw")
                    srow.lift()
                else:
                    srow.place_forget()
                width = max(px(120), min(px(280), frame.winfo_width() - extra - px(40)))
            if abs(int(self.edit_search.cget("width")) - width) > 2:
                self.edit_search.configure(width=width)

        # stała wysokość wiersza z przyciskami: wyszukiwarka (36 px) jest wyższa od przycisków, więc bez tego tabela
        # przesuwała się w pionie przy przejściu między widokiem szerokim (pole w wierszu) a wąskim (pole zwinięte)
        tbl.grid_rowconfigure(0, minsize=px(36) + px(8))
        tb.bind("<Configure>", fit_search)

        # ramka ma stałą wysokość i nie narzuca szerokości (propagacja wyłączona): tabela dopasowuje się do okna,
        # a gdy kolumny się nie mieszczą, pojawia się poziomy pasek przewijania
        frame = tk.Frame(tbl, background=p.card, width=px(200), height=px(28) * 16 + px(48))
        frame.grid(row=2, column=0, sticky="ew")
        frame.grid_propagate(False)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        tree = ttk.Treeview(frame, columns=self.EDIT_COLS, show="tree headings", height=16, selectmode="extended")
        # kolumna drzewa (#0) pełni rolę kolumny pól wyboru; nagłówek zaznacza/odznacza wszystko
        self._edit_imgs = (widgets.tree_check_image(p, False), widgets.tree_check_image(p, True))
        tree.heading("#0", image=self._edit_imgs[0], anchor="w", command=self._edit_toggle_all)
        tree.column("#0", width=px(50), minwidth=px(50), stretch=False, anchor="center")
        # minimalna szerokość = szerokość bazowa: przy wąskim oknie kolumny się nie ściskają (nie ucinają treści), tylko
        # pojawia się poziomy pasek przewijania
        for col, width, least in zip(self.EDIT_COLS, (150, 200, 220, 110, 150), (150, 200, 220, 110, 150)):
            tree.heading(col, text=t(f"edit_col_{col}"), command=lambda c=col: self._edit_sort_by(c))
            tree.column(col, width=px(width), minwidth=px(least), stretch=True)
        vs = FScrollbar(frame, p, "vertical", tree.yview, bg=p.card)
        hs = FScrollbar(frame, p, "horizontal", tree.xview, bg=p.card)
        tree.configure(yscrollcommand=lambda *a: (vs.set(*a), self._edit_dots_later()),
                       xscrollcommand=lambda *a: (self._edit_close_editor(), hs.set(*a), self._edit_dots_x(),
                                                  self._edit_dots_later()))
        self._edit_dots: list = []
        self._edit_dots_job = None
        tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        tree.bind("<Shift-MouseWheel>", lambda e: (self._edit_close_editor(), tree.xview_scroll(-3 if e.delta > 0 else 3, "units"), "break")[2])
        tree.bind("<Double-1>", self._edit_cell)
        tree.bind("<Button-1>", self._edit_click)
        tree.bind("<MouseWheel>", lambda e: self._edit_close_editor(), add="+")
        tree.bind("<<TreeviewSelect>>", lambda e: (self._edit_selection_changed(), self._edit_dots_later()))
        tree.bind("<Configure>", lambda e: self._edit_dots_later(), add="+")
        tree.bind("<ButtonRelease-1>", lambda e: self._edit_dots_later(), add="+")  # po zmianie szerokości kolumny
        tree.bind("<Delete>", lambda e: self._edit_delete_selected())
        # paski przewijania odświeżane przy każdej zmianie rozmiaru i pokazaniu tabeli (pewność, że są narysowane)
        tree.bind("<Configure>", lambda e: (hs.set(*tree.xview()), vs.set(*tree.yview())), add="+")
        tree.bind("<Map>", lambda e: tree.after_idle(lambda: (hs.set(*tree.xview()), vs.set(*tree.yview()))))
        tree.bind("<Control-a>", lambda e: (tree.selection_set(tree.get_children()), "break")[1])
        self.edit_tree = tree
        self._wl(tbl, t("edit_hint"), "CardMuted.TLabel").grid(row=3, column=0, sticky="w", pady=(px(8), 0))

        bar = tk.Frame(holder, background=p.bg)
        bar.pack(fill="x", pady=(px(2), px(14)))
        self.btn_edit_send = self._btn(bar, t("btn_edit_send"), self._edit_send, accent=True, bg=p.bg)
        self.btn_edit_map = self._btn(bar, t("btn_edit_map"), lambda: self._edit_show_map(False), bg=p.bg)
        for i, b in enumerate((self.btn_edit_send, self.btn_edit_map)):
            b.pack(side="left", padx=(0 if i == 0 else px(8), 0))
        self._edit_populate()

    # ---- pomocnicze ----------------------------------------------------
    def _type_label(self, type_id: int) -> str:
        if type_id in favedit.KNOWN_TYPES:
            return self.t(f"fav_type_{type_id}")
        return self.t("fav_type_unknown", n=type_id)

    def _edit_row_values(self, el) -> tuple:
        doc = self.fav_doc
        labels = doc.collection_labels()
        return (doc.name_of(el), doc.description_of(el), doc.coords_of(el),
                self._type_label(doc.type_of(el)), self.DOT_PAD + labels[doc.collection_index(el)])

    DOT_PAD = "\u2002" * 5  # miejsce na kółko z ikoną typu w kolorze kolekcji (rysowane nad komórką)

    def _edit_refresh_row(self, el) -> None:
        self._edit_dot_cache = None
        iid = str(self.fav_doc.rows.index(el))
        self.edit_tree.item(iid, values=self._edit_row_values(el))
        self._edit_update_status()
        self._edit_dots_later()

    def _edit_click(self, event):
        """Kliknięcie pola wyboru przełącza zaznaczenie wiersza; pozostałe kliknięcia działają jak zwykle."""
        tree = self.edit_tree
        self._edit_close_editor(commit=True)
        if tree.identify_region(event.x, event.y) in ("cell", "tree") and tree.identify_column(event.x) == "#0":
            iid = tree.identify_row(event.y)
            if iid:
                tree.selection_toggle(iid)
                tree.focus(iid)
                return "break"
        return None

    def _edit_toggle_all(self) -> None:
        self._edit_close_editor(commit=True)
        tree = self.edit_tree
        rows = tree.get_children()
        tree.selection_set(() if rows and len(tree.selection()) == len(rows) else rows)

    def _edit_sync_marks(self) -> None:
        """Pola wyboru pokazują aktualne zaznaczenie wierszy."""
        tree = self.edit_tree
        sel = set(tree.selection())
        for iid in sel ^ self._edit_marked:
            if tree.exists(iid):
                tree.item(iid, image=self._edit_imgs[1 if iid in sel else 0])
        self._edit_marked = sel
        total = len(tree.get_children())
        tree.heading("#0", image=self._edit_imgs[1 if total and len(sel) == total else 0])

    def _edit_update_status(self) -> None:
        t, doc = self.t, self.fav_doc
        if doc is None:
            self.edit_status.set(t("edit_status_none"))
            return
        self.edit_status.set(t("edit_status", src=doc.source, n=len(doc.rows),
                               dirty=t("edit_dirty") if doc.dirty else ""))
        self._edit_found.set(t("edit_found", m=len(self.edit_tree.get_children()), n=len(doc.rows))
                             if self._edit_query.get().strip() else "")

    # ---- wyszukiwarka ----------------------------------------------------
    def _edit_query_changed(self) -> None:
        if self._edit_query_job is not None:
            self.root.after_cancel(self._edit_query_job)
        self._edit_query_job = self.root.after(200, self._edit_apply_filter)

    def _edit_clear_search(self) -> None:
        self._edit_query.set("")
        self._edit_apply_filter()

    def _edit_apply_filter(self) -> None:
        self._edit_query_job = None
        if self.fav_doc is None:
            return
        self._edit_close_editor(commit=True)
        keep = set(self.edit_tree.selection())  # zaznaczenie widocznych wierszy zostaje
        self._edit_populate(keep=keep)

    def _edit_matches(self, el, terms: list[str]) -> bool:
        if not terms:
            return True
        doc = self.fav_doc
        hay = " ".join(self._edit_row_values(el)).casefold()
        return all(term in hay for term in terms)

    def _edit_sort_key(self, col: str):
        doc = self.fav_doc
        labels = doc.collection_labels()

        def coords(el):
            nums = re.findall(r"-?\d+(?:\.\d+)?", doc.coords_of(el))
            return tuple(float(n) for n in nums) if len(nums) == 2 else (0.0, 0.0)

        return {
            "name": lambda el: doc.name_of(el).casefold(),
            "desc": lambda el: doc.description_of(el).casefold(),
            "coords": coords,
            "type": lambda el: self._type_label(doc.type_of(el)).casefold(),
            "coll": lambda el: labels[doc.collection_index(el)].casefold(),
        }[col]

    def _edit_sort_by(self, col: str) -> None:
        self._edit_close_editor(commit=True)
        cur = self._edit_sort
        self._edit_sort = (col, not cur[1]) if cur and cur[0] == col else (col, False)
        self._edit_populate()

    def _edit_populate(self, keep: Optional[set] = None) -> None:
        tree, doc, t = self.edit_tree, self.fav_doc, self.t
        scroll_y, scroll_x = tree.yview()[0], tree.xview()[0]  # odbudowa wierszy nie może przewijać tabeli do góry
        self._edit_dot_cache = None
        self._edit_marked: set = set()
        for col in self.EDIT_COLS:  # strzałka przy kolumnie sortowania
            mark = ""
            if self._edit_sort and self._edit_sort[0] == col:
                mark = "  ▼" if self._edit_sort[1] else "  ▲"
            tree.heading(col, text=t(f"edit_col_{col}") + mark)
        tree.delete(*tree.get_children())
        if doc is not None:
            order = list(range(len(doc.rows)))
            if self._edit_sort:
                key = self._edit_sort_key(self._edit_sort[0])
                order.sort(key=lambda i: key(doc.rows[i]), reverse=self._edit_sort[1])
            terms = self._edit_query.get().casefold().split()
            for i in order:
                if self._edit_matches(doc.rows[i], terms):
                    tree.insert("", "end", iid=str(i), image=self._edit_imgs[0],
                                values=self._edit_row_values(doc.rows[i]))
            if keep:
                tree.selection_set([i for i in keep if tree.exists(i)])
            tree.yview_moveto(scroll_y)
            tree.xview_moveto(scroll_x)
        if doc is not None:
            self.edit_holder.pack(fill="x")
        else:
            self.edit_holder.pack_forget()
        self._edit_selection_changed()
        self._edit_update_status()
        self._edit_dots_later()

    # ---- kropki koloru kolekcji (nad komórkami kolumny „Kolekcja”) ------------------
    def _edit_dots_later(self) -> None:
        if self._edit_dots_job is None:
            self._edit_dots_job = self.root.after_idle(self._edit_place_dots)

    def _edit_dots_x(self) -> None:
        """Szybka ścieżka przy przewijaniu w poziomie: wiersze się nie zmieniają, więc kropki tylko przesuwamy
        o tyle samo (jedno zapytanie o położenie komórki zamiast jednego na wiersz), od razu w trakcie przewijania."""
        st = getattr(self, "_edit_dots_state", None)
        tree = self.edit_tree
        if not st or tree.yview() != st["yview"]:
            return  # zmieniły się wiersze – pełny układ zrobi _edit_place_dots
        size = px(22)
        try:
            bb = tree.bbox(st["iid0"], "coll")
        except tk.TclError:
            return
        shown = bool(bb) and bb[0] >= 0 and bb[0] + px(4) + size + px(4) <= tree.winfo_width()
        if shown and not st["labels"]:
            return  # kropki jeszcze nie były układane (kolumna była poza widokiem) – zrobi to pełny układ
        for lab, y in st["labels"]:
            if shown:
                lab.place(x=bb[0] + px(4), y=y)
            else:
                lab.place_forget()

    def _edit_dot_colors(self) -> dict:
        """Kolor kolekcji dla każdego punktu (id elementu -> kolor); liczone raz na zmianę danych, nie na wiersz."""
        cache = getattr(self, "_edit_dot_cache", None)
        if cache is None:
            doc = self.fav_doc
            cache = {}
            for ci, coll in enumerate(doc._collections()):
                color = doc.collection_color(ci)
                for el in favorites._items(coll):
                    cache[id(el)] = color
            self._edit_dot_cache = cache
        return cache

    def _edit_place_dots(self) -> None:
        """Systemowa tabela pozwala na obrazek tylko w pierwszej kolumnie, więc kropki są małymi etykietami
        ułożonymi nad widocznymi komórkami kolumny „Kolekcja” (po każdym przewinięciu i zmianie układu)."""
        self._edit_dots_job = None
        tree, doc, p = self.edit_tree, self.fav_doc, self.pal
        used = 0
        state = {"yview": tree.yview(), "iid0": None, "labels": []}
        try:
            if doc is not None and tree.winfo_ismapped():
                size = px(22)
                sel = set(tree.selection())
                sel_bg = theme.selection_colors(p)[0]
                colors = self._edit_dot_colors()
                head = tree.winfo_height()
                first = tree.get_children()[:1]
                bb0 = tree.bbox(first[0]) if first else ""
                if bb0 and tree.yview()[0] == 0:
                    self._edit_head_h = bb0[1]  # wysokość nagłówka (pierwszy wiersz bez przewinięcia)
                head_h = getattr(self, "_edit_head_h", None) or px(38)
                iid = tree.identify_row(head_h + 2)
                while iid and used < 80:
                    bb = tree.bbox(iid, "coll")
                    if not bb:
                        break
                    x, y, w, h = bb
                    if y >= head:
                        break
                    if x >= 0 and y >= head_h - 2 and x + px(4) + size + px(4) <= tree.winfo_width():
                        el = doc.rows[int(iid)]
                        color = colors.get(id(el), p.muted)
                        type_id = doc.type_of(el)
                        if used == len(self._edit_dots):
                            self._edit_dots.append(tk.Label(tree, borderwidth=0, highlightthickness=0))
                        lab = self._edit_dots[used]
                        bg = sel_bg if iid in sel else p.field
                        if getattr(lab, "_dotstate", None) != (color, bg, type_id):  # nie zmieniaj obrazka bez potrzeby
                            lab.configure(image=typeicons.type_dot_image(color, size, type_id), background=bg)
                            lab._dotstate = (color, bg, type_id)
                        ypos = y + (h - size) // 2
                        lab.place(x=x + px(4), y=ypos)
                        state["labels"].append((lab, ypos))
                        state["iid0"] = state["iid0"] or iid
                        used += 1
                    iid = tree.next(iid)
        except tk.TclError:
            pass
        for lab in self._edit_dots[used:]:
            lab.place_forget()
        self._edit_dots_state = state

    def _edit_selection_changed(self) -> None:
        n = len(self.edit_tree.selection())
        self._edit_sync_marks()
        for b in self.edit_tools:
            b.configure(state="normal" if n else "disabled")
        self.edit_sel_label.configure(text=self.t("edit_sel_count", n=n) if n else "")

    def _edit_selected(self) -> list:
        return [self.fav_doc.rows[int(i)] for i in self.edit_tree.selection()]

    def _ask_text(self, title: str, prompt: str, initial: str = "") -> Optional[str]:
        t, p = self.t, self.pal
        dlg, body, footer = dialogs.make_shell(self, title)
        pad = tk.Frame(body, background=p.card)
        pad.pack(fill="both", expand=True, padx=px(26), pady=px(22))
        ttk.Label(pad, text=prompt, style="Card.TLabel").pack(anchor="w")
        var = tk.StringVar(value=initial)
        FEntry(pad, p, var, width=360, bg=p.card).pack(anchor="w", pady=(px(8), 0))
        result: list = [None]

        def ok() -> None:
            result[0] = var.get().strip()
            dlg.destroy()

        frow = tk.Frame(footer, background=p.bg)
        frow.pack(fill="x", padx=px(24), pady=px(16))
        self._btn(frow, t("btn_cancel"), dlg.destroy, bg=p.bg, minwidth=110).pack(side="right", padx=(px(8), 0))
        self._btn(frow, t("btn_ok"), ok, accent=True, bg=p.bg, minwidth=110).pack(side="right")
        dlg.bind("<Return>", lambda e: ok())
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dialogs.show(self, dlg)
        return result[0] or None

    # ---- edycja komórek ------------------------------------------------
    def _edit_close_editor(self, commit: bool = False, only=None) -> None:
        ed = getattr(self, "_edit_editor", None)
        if not ed or (only is not None and ed[0] is not only):
            return
        self._edit_editor = None
        click = getattr(self, "_edit_outside", None)
        if click is not None:  # koniec edycji: zdejmij obsługę kliknięcia poza polem
            self._edit_outside = None
            try:
                click[0].unbind("<ButtonPress-1>", click[1])
            except tk.TclError:
                pass
        widget, kind, iid, idx = ed
        value = widget.get() if kind == "entry" else None
        try:
            widget.destroy()
        except tk.TclError:
            pass
        if commit and kind == "entry":
            if idx == 0 and not value.strip():
                self.warn(self.t("edit_add_need_name"))  # nazwa punktu nie może być pusta: zostaje poprzednia
                return
            self._edit_commit_text(iid, idx, value)

    def _edit_cell(self, event) -> None:
        t, p, tree, doc = self.t, self.pal, self.edit_tree, self.fav_doc
        if doc is None or tree.identify_region(event.x, event.y) != "cell":
            return
        iid, col = tree.identify_row(event.y), tree.identify_column(event.x)
        if not iid or not col:
            return
        self._edit_close_editor(commit=True)
        idx = int(col[1:]) - 1  # kolumna #0 to pole wyboru (idx < 0)
        if idx < 0:
            return
        el = doc.rows[int(iid)]
        if idx == 0 and doc.type_of(el) != favedit.TYPE_OTHER:
            # nazwy punktów o typie innym niż „Inne” są ustalone przez AutoMapę
            if not self.ask(t("edit_name_locked", type=self._type_label(doc.type_of(el)),
                              other=self._type_label(favedit.TYPE_OTHER)), kind="warning"):
                return
            doc.set_type(el, favedit.TYPE_OTHER)
            self._edit_refresh_row(el)
        bbox = tree.bbox(iid, col)
        if not bbox:
            return
        x, y, w, h = bbox
        if idx <= 2:
            current = (doc.name_of(el), doc.description_of(el), doc.coords_of(el))[idx]
            # tk.Entry z czcionką aplikacji: ttk.Entry w niskim wierszu ucinał dół tekstu
            ed = tk.Entry(tree, font=theme.F["base"], relief="flat", borderwidth=0, background=p.input_fill,
                          foreground=p.fg, insertbackground=p.fg, selectbackground=p.accent,
                          selectforeground=p.accent_fg, highlightthickness=2, highlightbackground=p.input_border,
                          highlightcolor=p.accent)
            ed.insert(0, current)
            ed.select_range(0, "end")
            widgets.attach_text_menu(ed, p)
            widgets.attach_clear_button(ed, p)
            eh = max(h, ed.winfo_reqheight())
            ed.place(x=x, y=y - (eh - h) // 2, width=w, height=eh)
            ed.focus_set()
            self._edit_editor = (ed, "entry", iid, idx)
            # kliknięcie gdziekolwiek poza polem (także w puste miejsce, które nie zabiera fokusu) zatwierdza zmianę
            top, born = ed.winfo_toplevel(), time.monotonic()

            def outside_click(e, ed=ed) -> None:
                if time.monotonic() - born < 0.3 or getattr(ed, "_menu_active", False):
                    return
                w = e.widget
                try:
                    if w.winfo_toplevel() is not top:
                        return  # menu lub okno dialogowe
                    while w is not None:
                        if w is ed:
                            return
                        w = w.master
                except (tk.TclError, AttributeError):
                    return
                self._edit_close_editor(commit=True, only=ed)

            self._edit_outside = (top, top.bind("<ButtonPress-1>", outside_click, add="+"))
            ed.bind("<Return>", lambda e: self._edit_close_editor(commit=True))
            ed.bind("<Escape>", lambda e: self._edit_close_editor())
            ed.bind("<FocusOut>", lambda e: None if getattr(ed, "_menu_active", False)
                    else self._edit_close_editor(commit=True))
            return
        if idx == 3:
            types = doc.known_types()
            values = [self._type_label(tid) for tid in types]
            index, emphasis = types.index(doc.type_of(el)), ()
        else:
            types = None
            labels = doc.collection_labels()
            values = labels + [t("edit_new_coll")]
            index, emphasis = doc.collection_index(el), (len(labels),)
        sel = FSelect(tree, p, values, index, on_change=lambda i: self._edit_select_chosen(iid, idx, i),
                      bg=p.field, width=170)
        sel.emphasis = emphasis
        if idx == 3:
            sel.type_ids = list(types)
            sel._paint()
        if idx == 4:
            sel.trash = self._edit_coll_trash()
            sel.trash_tip = t("tip_delete_collection")
            sel.edit = self._edit_coll_edit()
            sel.edit_tip = t("tip_edit_collection")
            sel.dot_colors = self._edit_coll_dots()
            sel._paint()
        sel.on_close = lambda s=sel: self._edit_close_editor(only=s)  # lista zamknięta bez wyboru – usuń pole
        sel.place(x=x, y=y - (px(34) - h) // 2, width=max(w, px(170)), height=px(34))
        self._edit_editor = (sel, "select", iid, idx)
        sel.after(20, sel.open)

    def _edit_select_chosen(self, iid: str, idx: int, choice: int) -> None:
        doc = self.fav_doc
        el = doc.rows[int(iid)]
        self._edit_close_editor()
        if idx == 3:
            self._edit_change_type(el, doc.known_types()[choice])
        else:
            self._edit_change_collection([el], choice)

    def _edit_commit_text(self, iid: str, idx: int, value: str) -> None:
        doc = self.fav_doc
        el = doc.rows[int(iid)]
        if idx == 0:
            doc.set_text(el, "name", value)
        elif idx == 1:
            doc.set_text(el, "description", value)
        else:
            try:
                doc.set_coords(el, value)
            except ValueError:
                self.warn(self.t("edit_coords_bad"))
        self._edit_refresh_row(el)

    def _edit_change_type(self, el, type_id: int) -> None:
        t, doc = self.t, self.fav_doc
        if doc.type_of(el) == type_id:
            return
        owner = doc.type_owner(type_id, el)
        if owner is not None:
            point = (doc.name_of(owner) or doc.description_of(owner)
                     or t("edit_point_unnamed", id=owner.get("id", "")))
            if not self.ask(t("edit_type_used", type=self._type_label(type_id), point=point,
                              other=self._type_label(favedit.TYPE_OTHER)), kind="warning"):
                return  # stan sprzed próby zmiany
            doc.set_type(owner, favedit.TYPE_OTHER)
            self._edit_refresh_row(owner)
        doc.set_type(el, type_id)
        self._edit_refresh_row(el)

    def _edit_change_collection(self, els: list, choice: int) -> None:
        t, doc = self.t, self.fav_doc
        labels = doc.collection_labels()
        if choice >= len(labels):  # „+ Nowa kolekcja…”
            res = self._ask_new_collection()
            if res is None:
                return
            choice = doc.add_collection(*res)
        for el in els:
            doc.move_to(el, choice)
            self._edit_refresh_row(el)

    # ---- nowa kolekcja z wyborem koloru ----------------------------------
    def _ask_new_collection(self):
        """Pyta o nazwę i kolor (paleta AutoMapy) nowej kolekcji; zwraca (nazwa, color_set) albo None."""
        return self._ask_collection("edit_coll_title")

    def _ask_collection(self, title_key: str, initial_name: str = "", initial_color: Optional[int] = None,
                        rename: bool = True, exclude: Optional[int] = None):
        """Okno nazwy i koloru kolekcji (nowa albo edytowana); zwraca (nazwa, color_set) albo None."""
        t, p, doc = self.t, self.pal, self.fav_doc
        dlg, body, footer = dialogs.make_shell(self, t(title_key))
        pad = tk.Frame(body, background=p.card)
        pad.pack(fill="both", expand=True, padx=px(26), pady=px(22))
        ttk.Label(pad, text=t("edit_coll_prompt" if title_key == "edit_coll_title" else "edit_coll_name"),
                  style="Card.TLabel").pack(anchor="w")
        var = tk.StringVar(value=initial_name)
        entry = FEntry(pad, p, var, width=360, bg=p.card)
        entry.pack(anchor="w", pady=(px(8), 0))
        if not rename:
            entry.set_enabled(False)  # nazwa kolekcji głównej jest stała
        ttk.Label(pad, text=t("edit_coll_color"), style="CardMuted.TLabel").pack(anchor="w", pady=(px(14), px(6)))
        size, gap, m = px(34), px(14), px(5)
        cols = 5
        canvas = tk.Canvas(pad, width=cols * (size + gap) - gap + 2 * m, height=2 * (size + gap) - gap + 2 * m,
                           background=p.card, highlightthickness=0, cursor="hand2")
        canvas.pack(anchor="w")
        chosen = [initial_color if initial_color is not None else doc.suggest_color_set()]
        err = tk.StringVar()

        def cell(i: int) -> tuple[int, int]:
            return m + (i % cols) * (size + gap), m + (i // cols) * (size + gap)

        def paint() -> None:
            canvas.delete("all")
            for i, color in enumerate(favedit.COLLECTION_COLORS):
                x, y = cell(i)
                img = widgets.color_dot_image(p, color, i == chosen[0], size, m)
                canvas.create_image(x - m, y - m, anchor="nw", image=img)

        def click(e) -> None:
            for i in range(len(favedit.COLLECTION_COLORS)):
                x, y = cell(i)
                if x - gap // 2 <= e.x <= x + size + gap // 2 and y - gap // 2 <= e.y <= y + size + gap // 2:
                    chosen[0] = i
                    paint()
                    return

        canvas.bind("<Button-1>", click)
        paint()
        ttk.Label(pad, textvariable=err, style="Card.TLabel", foreground=p.err).pack(anchor="w", pady=(px(8), 0))
        result: list = [None]

        def ok() -> None:
            name = var.get().strip()
            if not name:
                return
            others = [x for i, x in enumerate(doc.collection_labels()) if i != exclude]
            if name.casefold() in (x.casefold() for x in others):
                err.set(t("edit_coll_dup"))
                return
            result[0] = (name, chosen[0])
            dlg.destroy()

        frow = tk.Frame(footer, background=p.bg)
        frow.pack(fill="x", padx=px(24), pady=px(16))
        self._btn(frow, t("btn_cancel"), dlg.destroy, bg=p.bg, minwidth=110).pack(side="right", padx=(px(8), 0))
        self._btn(frow, t("btn_ok"), ok, accent=True, bg=p.bg, minwidth=110).pack(side="right")
        dlg.bind("<Return>", lambda e: ok())
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        if rename:
            dlg.after(150, entry.focus_set)
        dialogs.show(self, dlg)
        return result[0]

    # ---- eksport (CSV, GPX, KML) -----------------------------------------
    def _edit_export_menu(self) -> None:
        self._edit_close_editor(commit=True)
        if self.fav_doc is None:
            return
        kinds = ("csv", "gpx", "kml")
        widgets.open_menu(self.edit_export_btn, ["CSV…", "GPX…", "KML…"], lambda i: self._edit_export(kinds[i]))

    def _edit_export_points(self, els: list) -> list[dict]:
        doc = self.fav_doc
        labels = doc.collection_labels()
        out = []
        for el in els:
            geo = el.get("point_geo", "").split()
            if len(geo) != 2:
                continue
            ci = doc.collection_index(el)
            out.append({"name": doc.name_of(el), "desc": doc.description_of(el), "lon": geo[0], "lat": geo[1],
                        "type_name": self._type_label(doc.type_of(el)), "coll": labels[ci],
                        "color": doc.collection_color(ci)})
        return out

    def _edit_export(self, kind: str) -> None:
        """Eksportuje zaznaczone punkty, a gdy nic nie zaznaczono – wszystkie."""
        t, doc = self.t, self.fav_doc
        self._edit_close_editor(commit=True)
        if doc is None:
            return
        els = self._edit_selected() or list(doc.rows)
        names = {"csv": t("edit_csv_filetype"), "gpx": t("edit_gpx_filetype"), "kml": t("edit_kml_filetype")}
        path = filedialog.asksaveasfilename(
            initialfile=f"ulubione.{kind}", defaultextension=f".{kind}",
            filetypes=[(names[kind], f"*.{kind}"), ("*", "*.*")],
        )
        if not path:
            return
        try:
            if kind == "csv":
                headers = [t("csv_type_id"), t("csv_type_name"), t("edit_col_name"), t("edit_col_desc"),
                           t("edit_col_addr"), t("edit_col_coords"), t("edit_col_coll")]
                n = doc.export_csv(Path(path), headers, self._type_label, els)
            else:
                points = self._edit_export_points(els)
                fn = favio.export_gpx if kind == "gpx" else favio.export_kml
                n = fn(Path(path), points, t("edit_export_title"))
        except OSError as e:
            self.error(str(e))
            return
        self.info(t("edit_csv_saved", n=n, path=os.path.normpath(path)))

    # ---- menu „Dodaj punkt” i „Importuj” ---------------------------------
    def _edit_add_menu(self) -> None:
        self._edit_close_editor(commit=True)
        if self.fav_doc is None:
            return
        t = self.t
        actions = (self._edit_add_dialog, lambda: self._edit_load("device", merge=True),
                   lambda: self._edit_load("file", merge=True), lambda: self._edit_load("backup", merge=True))
        widgets.open_menu(self.edit_add_btn, [t("edit_add_new"), t("edit_add_device"), t("edit_add_file"),
                                              t("edit_add_backup")], lambda i: actions[i]())

    def _edit_import_menu(self) -> None:
        self._edit_close_editor(commit=True)
        if self.fav_doc is None:
            return
        kinds = ("csv", "gpx", "kml")
        widgets.open_menu(self.edit_import_btn, ["CSV…", "GPX…", "KML…"], lambda i: self._edit_import_file(kinds[i]))

    # ---- import z CSV / GPX / KML: podgląd i dopasowanie pól ---------------
    def _edit_import_file(self, kind: str) -> None:
        t = self.t
        names = {"csv": t("edit_csv_filetype"), "gpx": t("edit_gpx_filetype"), "kml": t("edit_kml_filetype")}
        path = filedialog.askopenfilename(filetypes=[(names[kind], f"*.{kind}"), ("*", "*.*")])
        if not path:
            return
        fallback = lambda n: t("imp_col_fallback", n=n)  # noqa: E731
        try:
            if kind == "csv":
                table = favio.read_csv(Path(path), True, fallback)
            elif kind == "gpx":
                table = favio.read_gpx(Path(path))
            else:
                table = favio.read_kml(Path(path))
        except (OSError, ET.ParseError, csv.Error, ValueError) as e:
            self.error(t("imp_err_read", err=str(e)))
            return
        if not table.rows and kind != "csv":
            self.warn(t("imp_empty"))
            return
        self._edit_import_wizard(table, os.path.basename(path), kind)

    def _edit_import_wizard(self, table, filename: str, kind: str) -> None:
        t, p, doc = self.t, self.pal, self.fav_doc
        dlg, body, footer = dialogs.make_shell(self, t("imp_title", fmt=kind.upper()))
        pad = tk.Frame(body, background=p.card)
        pad.pack(fill="both", expand=True, padx=px(24), pady=px(18))
        ttk.Label(pad, text=t("imp_intro", file=filename), style="Card.TLabel", wraplength=px(780),
                  justify="left").pack(anchor="w")
        state = {"table": table}
        none_label = t("imp_none")
        head_var = tk.BooleanVar(value=True)
        if kind == "csv":
            self._check(pad, t("imp_header_row"), head_var).pack(anchor="w", pady=(px(8), 0))
        prev_label = ttk.Label(pad, style="CardMuted.TLabel")
        prev_label.pack(anchor="w", pady=(px(10), px(4)))
        holder = tk.Frame(pad, background=p.card, width=px(780), height=px(190))
        holder.pack(anchor="w")
        holder.pack_propagate(False)
        tree = ttk.Treeview(holder, show="headings", height=6)
        hs = FScrollbar(holder, p, "horizontal", tree.xview, bg=p.card)
        vs = FScrollbar(holder, p, "vertical", tree.yview, bg=p.card)
        tree.configure(xscrollcommand=hs.set, yscrollcommand=vs.set)
        hs.pack(side="bottom", fill="x")
        vs.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)

        ttk.Label(pad, text=t("imp_map_head"), style="CardH3.TLabel").pack(anchor="w", pady=(px(14), px(6)))
        grid = tk.Frame(pad, background=p.card)
        grid.pack(anchor="w")
        selects: dict[str, FSelect] = {}
        layout = [("name", 0, 0), ("desc", 1, 0), ("coords", 2, 0), ("lat", 0, 2), ("lon", 1, 2),
                  ("type", 2, 2), ("coll", 3, 2)]
        for f, r, c in layout:
            ttk.Label(grid, text=t(f"imp_f_{f}"), style="Card.TLabel").grid(
                row=r, column=c, sticky="w", padx=(0 if c == 0 else px(24), px(10)), pady=px(4))
            sel = FSelect(grid, p, [none_label], 0, on_change=lambda i: refresh(), bg=p.card, width=230)
            sel.grid(row=r, column=c + 1, sticky="w", pady=px(4))
            selects[f] = sel

        colls = doc.collection_labels()
        default_idx = [next((i for i in range(len(colls)) if doc.is_protected(i)), 0)]
        drow = tk.Frame(pad, background=p.card)
        drow.pack(anchor="w", pady=(px(10), 0))
        ttk.Label(drow, text=t("imp_default_coll"), style="Card.TLabel").pack(side="left", padx=(0, px(10)))

        def coll_changed(i: int) -> None:
            labels = doc.collection_labels()
            if i < len(labels):
                default_idx[0] = i
                refresh()
                return
            res = self._ask_new_collection()
            if res is None:
                coll_sel.select(default_idx[0])
                return
            default_idx[0] = doc.add_collection(*res)
            labels = doc.collection_labels()
            coll_sel.dot_colors = self._edit_coll_dots()
            coll_sel.set_values(labels + [t("edit_new_coll")], default_idx[0])
            coll_sel.emphasis = (len(labels),)
            refresh()

        coll_sel = FSelect(drow, p, colls + [t("edit_new_coll")], default_idx[0], on_change=coll_changed,
                           bg=p.card, width=260)
        coll_sel.emphasis = (len(colls),)
        coll_sel.dot_colors = self._edit_coll_dots()
        coll_sel.pack(side="left")
        skip_var = tk.BooleanVar(value=True)
        self._check(pad, t("imp_skip_dups"), skip_var).pack(anchor="w", pady=(px(10), 0))
        summary = tk.StringVar()
        ttk.Label(pad, textvariable=summary, style="Card.TLabel", wraplength=px(780), justify="left").pack(
            anchor="w", pady=(px(10), 0))
        plan_box: list = [None]

        def current_mapping() -> dict[str, int]:
            return {f: selects[f].index - 1 for f in favio.FIELDS}

        def refresh() -> None:
            tb = state["table"]
            m = current_mapping()
            has_coords = m["coords"] >= 0 or (m["lat"] >= 0 and m["lon"] >= 0)
            if not has_coords:
                plan_box[0] = None
                summary.set(t("imp_need_coords"))
                btn_import.configure(state="disabled")
                return
            plan = favio.build_plan(doc, tb, m, skip_var.get())
            plan_box[0] = plan
            text = t("imp_summary", n=len(plan.items), bad=plan.bad, dup=plan.duplicates, dem=plan.demoted)
            if tb.note:
                text += "\n" + t("imp_note_" + tb.kind, n=tb.note)
            summary.set(text)
            btn_import.configure(state="normal" if plan.items else "disabled")

        def load_table(tb) -> None:
            state["table"] = tb
            tree.delete(*tree.get_children())
            cols = [f"c{i}" for i in range(len(tb.headers))]
            tree.configure(columns=cols)
            for c, h in zip(cols, tb.headers):
                tree.heading(c, text=h)
                tree.column(c, width=px(130), minwidth=px(60), stretch=False)
            for row in tb.rows[:50]:
                tree.insert("", "end", values=row)
            prev_label.configure(text=t("imp_preview", n=min(50, len(tb.rows)), total=len(tb.rows)))
            values = [none_label] + list(tb.headers)
            auto = favio.auto_map(tb)
            for f, sel in selects.items():
                sel.set_values(values, auto[f] + 1)

        def header_toggled(*_a) -> None:
            tb = state["table"]
            if tb.kind == "csv":
                load_table(favio.csv_table(tb.raw, head_var.get(), lambda n: t("imp_col_fallback", n=n)))
                refresh()

        head_var.trace_add("write", header_toggled)
        skip_var.trace_add("write", lambda *a: refresh())
        result: list = [0]

        def do_import() -> None:
            plan = plan_box[0]
            if plan is None or not plan.items:
                return
            result[0] = favio.apply_plan(doc, plan, default_idx[0])
            dlg.destroy()

        frow = tk.Frame(footer, background=p.bg)
        frow.pack(fill="x", padx=px(24), pady=px(16))
        self._btn(frow, t("btn_cancel"), dlg.destroy, bg=p.bg, minwidth=110).pack(side="right", padx=(px(8), 0))
        btn_import = self._btn(frow, t("imp_btn"), do_import, accent=True, bg=p.bg, minwidth=110)
        btn_import.pack(side="right")
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        load_table(table)
        refresh()
        dialogs.show(self, dlg)
        self._edit_populate()  # także po anulowaniu: w oknie mogły powstać kolekcje
        if result[0]:
            self.info(t("imp_done", n=result[0]))

    # ---- mapa ------------------------------------------------------------
    def _edit_map_selected(self) -> None:
        self._edit_show_map(True)

    def _edit_show_map(self, selected_only: bool) -> None:
        t, doc = self.t, self.fav_doc
        self._edit_close_editor(commit=True)
        if doc is None:
            return
        els = self._edit_selected() if selected_only else list(doc.rows)
        if not any(len(el.get("point_geo", "").split()) == 2 for el in els):
            self.warn(t("edit_map_none"))
            return
        self._open_map_window(els)

    def _open_map_window(self, els: list) -> None:
        """Okno z wbudowaną mapą; kolory punktów zależą od kolekcji. Wyszukiwarki adresów i ulubionych oraz
        przycisk dodawania punktu (w wyszukanym miejscu albo wskazanym na mapie)."""
        t, p, doc = self.t, self.pal, self.fav_doc
        old = getattr(self, "_map_win", None)
        if old is not None:
            try:
                old.destroy()
            except tk.TclError:
                pass
        win = tk.Toplevel(self.root)
        win.withdraw()  # pokazane dopiero po ustawieniu paska tytułu (bez błysku jasnego paska)
        self._map_win = win
        win.title(t("edit_map_title"))
        win.configure(background=p.bg)
        win.transient(self.root)
        try:
            if self.root.tk.call("tk", "windowingsystem") == "win32":
                win.iconbitmap(default=str(ROOT / "assets" / "app.ico"))
        except tk.TclError:
            pass
        w, h = px(980), px(700)
        self.root.update_idletasks()
        x = self.root.winfo_rootx() + max((self.root.winfo_width() - w) // 2, 0)
        y = self.root.winfo_rooty() + max((self.root.winfo_height() - h) // 2, 0)
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.minsize(px(760), px(460))
        dark = p.name == "dark"

        def titlebar() -> None:
            if win.winfo_exists():
                theme.set_titlebar(win, dark)

        titlebar()
        browser_labels = {"type": t("edit_col_type"), "desc": t("edit_col_desc"), "coll": t("edit_col_coll"),
                          "coords": t("edit_col_coords")}
        footer = tk.Frame(win, background=p.bg)
        footer.pack(side="bottom", fill="x")
        bar = tk.Frame(win, background=p.bg)
        bar.pack(side="top", fill="x", padx=px(16), pady=(px(10), px(6)))
        view = mapview.MapView(win, p)
        view.pack(side="top", fill="both", expand=True)

        shown: list = []  # elementy odpowiadające kolejnym punktom na mapie
        info = tk.StringVar()
        state: dict = {"points": [], "skipped": 0, "src": None, "results": []}

        def base_info() -> str:
            return t("edit_map_count", n=len(state["points"])) + (
                " " + t("edit_map_skipped", n=state["skipped"]) if state["skipped"] else "")

        def update_info() -> None:
            if view.moving:
                info.set(t("map_move_hint"))
            elif view.pick_mode:
                info.set(t("map_pick_hint"))
            else:
                info.set(base_info())

        def rebuild(refit: bool) -> None:
            labels = doc.collection_labels()
            points, skipped = [], 0
            shown.clear()
            for el in els:
                geo = el.get("point_geo", "").split()
                try:
                    lon, lat = float(geo[0]), float(geo[1])
                except (IndexError, ValueError):
                    skipped += 1
                    continue
                ci = doc.collection_index(el)
                pt = {"lat": lat, "lon": lon, "name": doc.name_of(el), "desc": doc.description_of(el),
                      "type": self._type_label(doc.type_of(el)), "coll": labels[ci], "coll_index": ci,
                      "color": doc.collection_color(ci), "type_id": doc.type_of(el)}
                pt["lines"] = [pt["name"] or pt["type"], f"{browser_labels['type']}: {pt['type']}"]
                if pt["desc"]:
                    pt["lines"].append(f"{browser_labels['desc']}: {pt['desc']}")
                pt["lines"] += [f"{browser_labels['coll']}: {pt['coll']}",
                                f"{browser_labels['coords']}: {pt['lat']}, {pt['lon']}"]
                points.append(pt)
                shown.append(el)
            names: dict[int, tuple[str, int]] = {}
            colors: dict[int, str] = {}
            for pt in points:
                colors[pt["coll_index"]] = pt["color"]
                name, count = names.get(pt["coll_index"], (pt["coll"], 0))
                names[pt["coll_index"]] = (name, count + 1)
            state["points"], state["skipped"] = points, skipped
            view.set_points(points, [(colors[k], f"{n} ({c})", k) for k, (n, c) in sorted(names.items())], refit)
            update_info()

        # ---- zapytania sieciowe w tle ----
        def run_async(fn: Callable[[], Any], done: Callable[[Any, Optional[Exception]], None]) -> None:
            q: queue.Queue = queue.Queue()

            def work() -> None:
                try:
                    q.put((fn(), None))
                except Exception as ex:  # noqa: BLE001
                    q.put((None, ex))

            def poll() -> None:
                if not win.winfo_exists():
                    return
                try:
                    val, err = q.get_nowait()
                except queue.Empty:
                    win.after(80, poll)
                    return
                done(val, err)

            threading.Thread(target=work, daemon=True).start()
            win.after(80, poll)

        def go_place(r: dict) -> None:
            view.set_temp(r["lat"], r["lon"], center=True)
            update_info()

        def go_favorite(el) -> None:
            if el not in els:
                els.append(el)
                rebuild(False)
            if el in shown:
                view.select_point(shown.index(el))

        # ---- wspólna wyszukiwarka: punkty ulubione i adresy; wyniki pod polem, jak w Ustawieniach Windows 11 ----
        q_var = tk.StringVar()
        s_box = FSearch(bar, p, q_var, width=380, bg=p.bg, placeholder=t("map_search_hint"))
        s_box.pack(side="left")
        dd = tk.Frame(win, background=p.flyout, highlightthickness=1, highlightbackground=p.flyout_border)
        dd_cv = tk.Canvas(dd, background=p.flyout, highlightthickness=0, borderwidth=0, width=1, height=1,
                          yscrollincrement=px(30))
        dd_vs = FScrollbar(dd, p, "vertical", dd_cv.yview, bg=p.flyout)
        dd_cv.configure(yscrollcommand=dd_vs.set)
        dd_cv.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(dd_cv, background=p.flyout)
        inner_win = dd_cv.create_window(0, 0, anchor="nw", window=inner)
        dd_cv.bind("<Configure>", lambda e: dd_cv.itemconfigure(inner_win, width=e.width))
        ds: dict = {"rows": [], "sel": -1, "token": 0, "job": None, "addr": None, "status": "idle"}

        def dd_hide() -> None:
            dd.place_forget()

        def dd_select(i: int) -> None:
            ds["sel"] = i
            for k, r in enumerate(ds["rows"]):
                col = p.ctrl_hover if k == i else p.flyout
                r["frame"].configure(background=col)
                for w_ in r["widgets"]:
                    w_.configure(background=col)
                r["bar"].configure(background=p.accent if k == i else col)

        def dd_see(i: int) -> None:
            """Przewija listę tak, aby zaznaczony wiersz był widoczny (nawigacja klawiaturą)."""
            fr = ds["rows"][i]["frame"]
            top, hgt = fr.winfo_y(), fr.winfo_height()
            total = max(inner.winfo_reqheight(), 1)
            view_h = dd_cv.winfo_height()
            vt = dd_cv.canvasy(0)
            if top < vt:
                dd_cv.yview_moveto(top / total)
            elif top + hgt > vt + view_h:
                dd_cv.yview_moveto((top + hgt - view_h) / total)

        def dd_activate(i: int) -> None:
            action = ds["rows"][i]["action"]
            dd_hide()
            action()

        def dd_wheel(e) -> str:
            if inner.winfo_reqheight() > dd_cv.winfo_height():
                dd_cv.yview_scroll(-1 if e.delta > 0 else 1, "units")
            return "break"

        def bind_wheel(w_) -> None:
            w_.bind("<MouseWheel>", dd_wheel)
            for c in w_.winfo_children():
                bind_wheel(c)

        def dd_head(text: str) -> None:
            tk.Label(inner, text=text, background=p.flyout, foreground=p.muted, font=theme.F["small"],
                     anchor="w").pack(fill="x", padx=px(14), pady=(px(8), px(2)))

        def dd_row(text: str, action: Callable[[], None], glyph: str, color: Optional[str] = None,
                   button: Optional[Callable[[], None]] = None) -> None:
            fr = tk.Frame(inner, background=p.flyout, cursor="hand2")
            fr.pack(fill="x", padx=px(4), pady=1)
            mark = tk.Frame(fr, background=p.flyout, width=px(3))
            mark.pack(side="left", fill="y", pady=px(7))
            icon = tk.Label(fr, text=glyph, foreground=color or p.muted, background=p.flyout, font=theme.F["base"],
                            width=2)
            icon.pack(side="left", padx=(px(8), px(4)), pady=(px(8), 0), anchor="n")
            body = tk.Frame(fr, background=p.flyout)
            body.pack(side="left", fill="x", expand=True, padx=(0, px(8)))
            lab = tk.Label(body, text=text, background=p.flyout, foreground=p.fg, font=theme.F["base"], anchor="w",
                           justify="left", wraplength=max(int(s_box.cget("width")) - px(110), px(120)))
            lab.pack(fill="x", pady=(px(8), 0 if button else px(8)))
            extra: list = []
            if button is not None:
                # przycisk „Dodaj punkt” pod podpowiedzią
                def press(_e) -> str:
                    dd_hide()
                    button()
                    return "break"

                add = FButton(body, p, t("map_add_btn"), lambda: press(None), accent=True, bg=p.flyout)
                add._font = theme.F["small"]  # mniejszy przycisk, żeby nie dominował nad podpowiedzią
                add.configure(height=px(26), width=add._font.measure(t("map_add_btn")) + px(26))
                add._paint()
                add.pack(anchor="w", pady=(px(5), px(8)))
                extra.append(add)
            idx = len(ds["rows"])
            ds["rows"].append({"frame": fr, "bar": mark, "widgets": [icon, body, lab] + extra, "action": action})
            for w_ in (fr, icon, body, lab):
                w_.bind("<Enter>", lambda e, i=idx: dd_select(i))
                w_.bind("<ButtonRelease-1>", lambda e, i=idx: dd_activate(i))

        def dd_note(text: str) -> None:
            tk.Label(inner, text=text, background=p.flyout, foreground=p.muted, font=theme.F["base"], anchor="w",
                     justify="left", wraplength=max(int(s_box.cget("width")) - px(60), px(120))).pack(
                fill="x", padx=px(14), pady=(px(2), px(8)))

        def fav_matches(q: str) -> list:
            labels = doc.collection_labels()
            out = []
            for el in doc.rows:
                if len(el.get("point_geo", "").split()) != 2:
                    continue
                ci = doc.collection_index(el)
                hay = " ".join((doc.name_of(el), doc.description_of(el), doc.address_of(el),
                                labels[ci])).casefold()
                if q in hay:
                    out.append((el, doc.name_of(el) or self._type_label(doc.type_of(el)), labels[ci],
                                doc.collection_color(ci)))
                    if len(out) >= 30:
                        break
            return out

        def dd_render() -> None:
            q = q_var.get().strip()
            for ch in inner.winfo_children():
                ch.destroy()
            ds["rows"], ds["sel"] = [], -1
            favs = fav_matches(q.casefold()) if q else []
            if not q or (not favs and ds["status"] == "idle"):
                dd_hide()
                return
            if favs:
                dd_head(t("map_sec_fav"))
                for el, title, coll, color in favs:
                    dd_row(f"{title}  —  {coll}", lambda el=el: go_favorite(el), "●", color)
            if ds["status"] != "idle":
                dd_head(t("map_sec_addr"))
                if ds["status"] == "busy":
                    dd_note(t("map_searching"))
                elif ds["status"] == "err":
                    dd_note(t("map_search_offline"))
                elif not ds["addr"]:
                    dd_note(t("map_search_none"))
                else:
                    for r in ds["addr"]:
                        dd_row(r["name"], lambda r=r: go_place(r), "⌖",
                               button=lambda r=r: (go_place(r), add_at(r["lat"], r["lon"], r.get("short") or r["name"])))
            dd.place(in_=s_box, relx=0, rely=1.0, y=px(4), relwidth=1.0)
            inner.update_idletasks()
            need = max(inner.winfo_reqheight(), 1)
            avail = win.winfo_height() - (bar.winfo_y() + bar.winfo_height()) - footer.winfo_reqheight() - px(30)
            cap = max(px(140), min(avail, px(460)))
            dd_cv.configure(height=min(need, cap), scrollregion=(0, 0, 1, need))
            dd_cv.yview_moveto(0)
            if need > cap:  # dużo wyników: pasek przewijania
                dd_vs.pack(side="right", fill="y")
            else:
                dd_vs.pack_forget()
            bind_wheel(inner)
            bind_wheel(dd_cv)
            dd.lift()
            if ds["rows"]:
                dd_select(0)

        def run_addr() -> None:
            if ds["job"] is not None:
                win.after_cancel(ds["job"])
                ds["job"] = None
            q = q_var.get().strip()
            if len(q) < 2:
                return
            token = ds["token"]
            ds["status"] = "busy"
            dd_render()

            def done(val, err) -> None:
                if token != ds["token"]:
                    return  # w międzyczasie zmieniono tekst
                ds["status"], ds["addr"] = ("err" if err is not None else "done"), val or []
                dd_render()

            run_async(lambda: geocode.search(q, 8), done)

        def q_changed(*_a) -> None:
            if ds["job"] is not None:
                win.after_cancel(ds["job"])
                ds["job"] = None
            ds["token"] += 1  # unieważnia odpowiedzi na poprzedni tekst
            ds["addr"], ds["status"] = None, "idle"
            dd_render()
            if len(q_var.get().strip()) >= 3:  # adresy: po chwili od ostatniego znaku (limit zapytań Nominatim)
                ds["job"] = win.after(700, run_addr)

        def on_enter(_e) -> str:
            shown_now = dd.winfo_ismapped()
            if ds["job"] is not None or (ds["status"] == "idle" and len(q_var.get().strip()) >= 2 and not shown_now):
                run_addr()
            elif not shown_now:
                dd_render()  # Enter przy ukrytej liście pokazuje ją ponownie
            elif ds["sel"] >= 0:
                dd_activate(ds["sel"])
            return "break"

        def on_move(delta: int) -> str:
            if ds["rows"]:
                i = (ds["sel"] + delta) % len(ds["rows"])
                dd_select(i)
                dd_see(i)
            return "break"

        def on_escape(_e) -> Optional[str]:
            if dd.winfo_ismapped():
                dd_hide()
                return "break"
            return None

        def reshow(_e=None) -> None:
            """Kliknięcie pola (także już aktywnego) przywraca ukrytą listę podpowiedzi."""
            if not dd.winfo_ismapped():
                win.after_idle(dd_render)

        q_var.trace_add("write", q_changed)
        s_box.entry.bind("<Return>", on_enter)
        s_box.entry.bind("<Down>", lambda e: on_move(1))
        s_box.entry.bind("<Up>", lambda e: on_move(-1))
        s_box.entry.bind("<Escape>", on_escape)
        s_box.entry.bind("<FocusIn>", lambda e: dd_render(), add="+")
        s_box.entry.bind("<Button-1>", reshow, add="+")
        s_box.bind("<Button-1>", reshow, add="+")
        view.bind("<ButtonPress-1>", lambda e: dd_hide(), add="+")

        # ---- dodawanie punktu ----
        btn_add: list = [None]

        def set_pick(on: bool) -> None:
            view.set_pick_mode(on)
            btn_add[0].set_text(t("map_add_cancel") if on else t("map_add_btn"))
            update_info()

        def add_at(lat: float, lon: float, address: str = "") -> None:
            """Formularz nowego punktu otwiera się od razu. Adres wyniku wyszukiwania jest znany; dla miejsca z mapy
            jest dociągany w tle (geokodowanie odwrotne) i trafia do punktu, gdy tylko nadejdzie."""
            view.set_temp(lat, lon)
            set_pick(False)

            def lookup(setter) -> None:
                def done(found, _err) -> None:
                    if setter(found) and win.winfo_exists():
                        rebuild(False)  # adres dotarł już po dodaniu punktu: odśwież opis w dymku

                run_async(lambda: geocode.reverse(lat, lon), done)

            el = self._edit_add_dialog(coords=f"{lat:.6f}, {lon:.6f}", address=address, lookup=lookup)
            view.temp = None  # znacznik miejsca znika po zamknięciu formularza (także po anulowaniu)
            if el is None:
                view.redraw()
                return
            els.append(el)
            rebuild(False)
            if el in shown:
                view.select_point(shown.index(el))

        def on_add() -> None:
            set_pick(not view.pick_mode)

        view.on_pick = add_at
        moves: list = []  # stos przesunięć (element, poprzednie współrzędne) dla Ctrl+Z

        def moved(i: int, lat: float, lon: float) -> None:
            """Zaznaczony znacznik przeciągnięty w nowe miejsce: zapisuje współrzędne w punkcie."""
            el = shown[i]
            old = doc.coords_of(el)
            try:
                doc.set_coords(el, f"{lat:.6f}, {lon:.6f}")
            except ValueError:
                return
            moves.append((el, old))
            rebuild(False)
            view._selected = i
            view.redraw()
            self._edit_populate()
            info.set(t("map_moved", name=doc.name_of(el) or t("edit_point_unnamed", id=el.get("id", ""))))

        def undo_move(_e=None) -> None:
            if not moves or view._mdrag is not None:
                return
            el, old = moves.pop()
            if el not in els:
                return
            doc.set_coords(el, old)
            rebuild(False)
            if el in shown:
                view._selected = shown.index(el)
                view.redraw()
            self._edit_populate()
            info.set(t("map_move_undone", name=doc.name_of(el) or t("edit_point_unnamed", id=el.get("id", ""))))

        view.on_move = moved

        # ---- menu kontekstowe (prawy przycisk) ----
        menu_anchor: list = [None]
        menu_closed = [False]  # właśnie zamknięto poprzednie menu: nowe otwiera się chwilę później

        def close_menu() -> None:
            a, menu_anchor[0] = menu_anchor[0], None
            if a is not None:
                try:
                    fly = getattr(a, "_flyout", None)
                    if fly is not None:
                        fly.close()
                        menu_closed[0] = True
                    a.destroy()
                except tk.TclError:
                    pass

        def show_menu(x: int, y: int, items: list) -> None:
            close_menu()

            def open_it() -> None:
                if not win.winfo_exists():
                    return
                anchor = tk.Frame(view, width=1, height=1, background=p.bg)
                menu_anchor[0] = anchor
                anchor.place(x=x, y=y)
                anchor.pal = p  # open_menu traktuje kotwicę jak listę wyboru
                win.update_idletasks()
                widgets.open_menu(anchor, [label for label, _ in items], lambda i: win.after(20, items[i][1]))
                anchor.on_close = anchor.destroy

            if menu_closed[0]:  # zamknięcie okna poprzedniego menu wywołuje zdarzenia, które zamknęłyby też nowe
                menu_closed[0] = False
                win.after(120, open_it)
            else:
                open_it()

        def name_of_pt(el) -> str:
            return doc.name_of(el) or doc.description_of(el) or t("edit_point_unnamed", id=el.get("id", ""))

        def copy_coords(lat: float, lon: float) -> None:
            text = f"{lat:.6f}, {lon:.6f}"
            win.clipboard_clear()
            win.clipboard_append(text)
            info.set(t("map_coords_copied", coords=text))

        def edit_point(i: int) -> None:
            el = shown[i]
            if self._edit_add_dialog(edit_el=el) is None:
                return
            rebuild(False)
            if el in shown:
                view._selected = shown.index(el)
                view.redraw()

        def delete_point(i: int) -> None:
            el = shown[i]
            name = name_of_pt(el)
            if not self.ask(t("map_delete_confirm", name=name), kind="warning"):
                return
            doc.delete([el])
            if el in els:
                els.remove(el)
            moves[:] = [m for m in moves if m[0] is not el]
            rebuild(False)
            self._edit_populate()
            info.set(t("map_deleted", name=name))

        def start_move(i: int) -> None:
            view.start_move(i)
            info.set(t("map_move_hint"))

        def context(i, lat: float, lon: float, x: int, y: int) -> None:
            if i is None:
                show_menu(x, y, [(t("map_ctx_add_here"), lambda: add_at(lat, lon)),
                                 (t("map_ctx_copy"), lambda: copy_coords(lat, lon))])
                return
            pt = state["points"][i]
            show_menu(x, y, [(t("map_ctx_edit"), lambda: edit_point(i)),
                             (t("map_ctx_move"), lambda: start_move(i)),
                             (t("map_ctx_delete"), lambda: delete_point(i)),
                             (t("map_ctx_add"), lambda: add_at(lat, lon)),
                             (t("map_ctx_copy"), lambda: copy_coords(pt["lat"], pt["lon"]))])

        view.on_context = context
        view.group_on = self.cfg.map_group != "off"
        view.tips = {"in": t("map_tip_in"), "out": t("map_tip_out"), "fit": t("map_tip_fit"),
                     "collapse": t("map_tip_collapse"), "expand": t("map_tip_expand"),
                     "hide": t("map_tip_hide"), "show": t("map_tip_show")}
        self._map_view = view
        view.on_context_close = close_menu
        win.bind("<Control-z>", undo_move)
        view.legend_title = t("map_legend_title")
        row = tk.Frame(footer, background=p.bg)
        row.pack(fill="x", padx=px(16), pady=px(10))
        # przyciski są pakowane przed podpowiedzią, więc przy wąskim oknie to tekst jest przycinany, a nie przyciski
        self._btn(row, t("btn_close"), win.destroy, bg=p.bg, minwidth=100).pack(side="right")
        btn_full: list = [None]
        icons = bool(theme.ICON_FAMILY)

        def toggle_full(_e=None) -> None:
            on = not bool(win.attributes("-fullscreen"))
            win.attributes("-alpha", 0.0)  # na czas przebudowy ramki okno jest niewidoczne (bez błysku jasnego paska)
            win.attributes("-fullscreen", on)
            win.update_idletasks()
            theme.set_titlebar(win, dark, refresh=True)

            def settle(n: int = 0) -> None:
                if not win.winfo_exists():
                    return
                theme.set_titlebar(win, dark, refresh=True)
                win.update_idletasks()
                if n < 3:
                    win.after(70, lambda: settle(n + 1))  # Windows potrafi cofnąć motyw ramki kilka razy po zmianie stylu
                else:
                    win.after(60, lambda: win.winfo_exists() and win.attributes("-alpha", 1.0))

            win.after(100, settle)
            btn_full[0].set_text(("\ue73f" if icons else "❐") if on else ("\ue740" if icons else "⛶"))
            btn_full[0]._tip = t("map_full_exit") if on else t("map_full")

        btn_full[0] = FIconButton(bar, p, "\ue740", "⛶", toggle_full, bg=p.bg, tip=t("map_full"))
        btn_full[0].pack(side="right")
        btn_add[0] = self._btn(row, t("map_add_btn"), on_add, accent=True, bg=p.bg)
        btn_add[0].pack(side="right", padx=(0, px(8)))
        ttk.Label(row, textvariable=info, style="Muted.TLabel").pack(side="left")
        win.update_idletasks()
        rebuild(True)
        win.deiconify()
        titlebar()
        win.update_idletasks()
        rebuild(True)  # rozmiary płótna są znane dopiero po pokazaniu okna

        def on_escape(_e) -> None:
            if view.cancel_drag():
                return
            if win.attributes("-fullscreen"):
                toggle_full()
            else:
                win.destroy()

        win.bind("<Escape>", on_escape)
        win.bind("<F11>", toggle_full)

    def _map_in_browser(self, points: list[dict], labels: dict) -> None:
        try:
            favmap.open_map(points, self.t("edit_map_title"), labels)
        except OSError as e:
            self.error(str(e))

    # ---- usuwanie kolekcji ---------------------------------------------
    def _edit_coll_trash(self) -> dict:
        doc = self.fav_doc
        return {i: self._edit_delete_collection for i in range(len(doc.collection_labels()))
                if not doc.is_protected(i)}

    def _edit_coll_dots(self) -> list:
        """Kolory kropek dla listy kolekcji (ostatnia pozycja „+ Nowa kolekcja…” nie ma kropki)."""
        doc = self.fav_doc
        return [doc.collection_color(i) for i in range(len(doc.collection_labels()))] + [None]

    def _edit_coll_edit(self) -> dict:
        return {i: self._edit_edit_collection for i in range(len(self.fav_doc.collection_labels()))}

    def _edit_edit_collection(self, index: int) -> None:
        """Zmiana nazwy i koloru kolekcji (ikona ołówka na liście kolekcji)."""
        doc = self.fav_doc
        self._edit_close_editor()
        res = self._ask_collection("edit_coll_edit_title", doc.collection_labels()[index],
                                   doc.collection_color_set(index), rename=not doc.is_protected(index),
                                   exclude=index)
        if res is None:
            return
        doc.update_collection(index, res[0], res[1])
        self._edit_populate(keep=set(self.edit_tree.selection()))

    def _edit_delete_collection(self, index: int) -> None:
        t, doc = self.t, self.fav_doc
        self._edit_close_editor()
        label = doc.collection_labels()[index]
        n = len(doc.collection_points(index))
        if n == 0:
            if not self.ask(t("edit_coll_del_empty", name=label), kind="warning"):
                return
            doc.delete_collection(index)
        else:
            choice = self._ask_collection_delete(label, n, index)
            if choice is None:
                return
            doc.delete_collection(index, choice[1])
        self._edit_populate()

    def _ask_collection_delete(self, label: str, n: int, index: int):
        """Okno z ostrzeżeniem: ('move', indeks kolekcji docelowej), ('delete', None) albo None (anuluj)."""
        t, p, doc = self.t, self.pal, self.fav_doc
        labels = doc.collection_labels()
        targets = [i for i in range(len(labels)) if i != index]
        start = next((k for k, i in enumerate(targets) if doc.is_protected(i)), 0)
        dlg, body, footer = dialogs.make_shell(self, t("edit_coll_del_title"))
        pad = tk.Frame(body, background=p.card)
        pad.pack(fill="both", expand=True, padx=px(26), pady=px(22))
        ttk.Label(pad, text=t("edit_coll_del_warn", name=label, n=n), style="Card.TLabel",
                  wraplength=px(470), justify="left").pack(anchor="w")
        ttk.Label(pad, text=t("edit_coll_del_move_to"), style="CardMuted.TLabel").pack(
            anchor="w", pady=(px(14), px(6)))
        sel = FSelect(pad, p, [labels[i] for i in targets], start, bg=p.card, width=360)
        sel.pack(anchor="w")
        result: list = [None]

        def move() -> None:
            result[0] = ("move", targets[sel.index])
            dlg.destroy()

        def remove() -> None:
            result[0] = ("delete", None)
            dlg.destroy()

        frow = tk.Frame(footer, background=p.bg)
        frow.pack(fill="x", padx=px(24), pady=px(16))
        self._btn(frow, t("btn_cancel"), dlg.destroy, bg=p.bg, minwidth=110).pack(side="right", padx=(px(8), 0))
        self._btn(frow, t("edit_coll_del_btn_all"), remove, bg=p.bg).pack(side="right", padx=(px(8), 0))
        self._btn(frow, t("edit_coll_del_btn_move"), move, accent=True, bg=p.bg).pack(side="right")
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dialogs.show(self, dlg)
        return result[0]

    # ---- import (menu) i dodawanie punktu ------------------------------
    def _edit_add_dialog(self, coords: str = "", address: str = "", lookup: Optional[Callable] = None,
                         edit_el: Optional[ET.Element] = None) -> Optional[ET.Element]:
        """Okno nowego punktu; ``coords`` i ``address`` (np. z mapy) wstępnie wypełniają dane.
        Zwraca dodany punkt albo None po anulowaniu.
        ``lookup(setter)`` – opcjonalne dociąganie adresu w tle: wywołuje ``setter(adres)``, gdy adres jest znany
        (okno otwiera się od razu; ``setter`` zwraca True, gdy adres trafił do już dodanego punktu)."""
        t, p, doc = self.t, self.pal, self.fav_doc
        self._edit_close_editor(commit=True)
        if doc is None:
            return None
        dlg, body, footer = dialogs.make_shell(self, t("edit_point_title" if edit_el is not None else "edit_add_title"),
                                               width=560)
        pad = tk.Frame(body, background=p.card)
        pad.pack(fill="both", expand=True, padx=px(26), pady=px(22))
        pad.columnconfigure(1, weight=1)
        editing = edit_el is not None  # edycja istniejącego punktu (z menu na mapie) zamiast dodawania
        if editing:
            nv, dv = tk.StringVar(value=doc.name_of(edit_el)), tk.StringVar(value=doc.description_of(edit_el))
            cv = tk.StringVar(value=doc.coords_of(edit_el))
        else:
            nv, dv, cv = tk.StringVar(), tk.StringVar(), tk.StringVar(value=coords)
        types = doc.known_types()
        err = tk.StringVar()
        state = {"coll": doc.collection_index(edit_el) if editing else
                 next((i for i in range(len(doc.collection_labels())) if doc.is_protected(i)), 0)}

        def label(row: int, key: str) -> None:
            ttk.Label(pad, text=t(key), style="Card.TLabel").grid(row=row, column=0, sticky="w",
                                                                   padx=(0, px(14)), pady=px(6))

        entries = {}
        for row, (key, var) in enumerate((("edit_add_name", nv), ("edit_col_desc", dv),
                                          ("edit_col_coords", cv))):
            label(row, key)
            entries[key] = FEntry(pad, p, var, width=340, bg=p.card)
            entries[key].grid(row=row, column=1, sticky="w", pady=px(6))
        saved_name = [""]

        def type_changed(i: int) -> None:
            """Typ inny niż „Inne”: nazwa = nazwa typu i nie można jej zmienić (pole wyszarzone)."""
            ne = entries["edit_add_name"]
            if editing:
                return  # przy edycji nazwa pozostaje taka, jak ją wpisano
            if types[i] != favedit.TYPE_OTHER:
                if ne.entry.cget("state") == "normal":
                    saved_name[0] = nv.get()
                nv.set(self._type_label(types[i]))
                ne.set_enabled(False)
            else:
                ne.set_enabled(True)
                nv.set(saved_name[0])
                saved_name[0] = ""

        label(3, "edit_col_type")
        type_sel = FSelect(pad, p, [self._type_label(x) for x in types],
                           types.index(doc.type_of(edit_el) if editing else favedit.TYPE_OTHER),
                           on_change=type_changed, bg=p.card, width=340)
        type_sel.type_ids = list(types)
        type_sel._paint()
        type_sel.grid(row=3, column=1, sticky="w", pady=px(6))
        label(4, "edit_col_coll")

        def delete_here(index: int) -> None:
            before = len(doc.collection_labels())
            self._edit_delete_collection(index)
            if len(doc.collection_labels()) != before:  # kolekcja usunięta: wróć do „Moje ulubione”
                refresh_coll(next((i for i in range(len(doc.collection_labels())) if doc.is_protected(i)), 0))

        def edit_here(index: int) -> None:
            self._edit_edit_collection(index)
            refresh_coll(state["coll"])

        def refresh_coll(index: int) -> None:
            labels = doc.collection_labels()
            state["coll"] = index
            coll_sel.dot_colors = self._edit_coll_dots()
            coll_sel.set_values(labels + [t("edit_new_coll")], index)
            coll_sel.emphasis = (len(labels),)
            coll_sel.trash = {i: delete_here for i in range(len(labels)) if not doc.is_protected(i)}
            coll_sel.trash_tip = t("tip_delete_collection")
            coll_sel.edit = {i: edit_here for i in range(len(labels))}
            coll_sel.edit_tip = t("tip_edit_collection")

        def coll_changed(i: int) -> None:
            labels = doc.collection_labels()
            if i < len(labels):
                state["coll"] = i
                return
            res = self._ask_new_collection()
            if res is None:
                coll_sel.select(state["coll"])
            else:
                refresh_coll(doc.add_collection(*res))

        coll_sel = FSelect(pad, p, [], 0, on_change=coll_changed, bg=p.card, width=340)
        coll_sel.grid(row=4, column=1, sticky="w", pady=px(6))
        refresh_coll(state["coll"])
        ttk.Label(pad, textvariable=err, style="Card.TLabel", foreground=p.err, wraplength=px(440),
                  justify="left").grid(row=5, column=0, columnspan=2, sticky="w", pady=(px(8), 0))
        ttk.Label(pad, text=t("edit_add_hint"), style="CardMuted.TLabel", wraplength=px(440),
                  justify="left").grid(row=6, column=0, columnspan=2, sticky="w", pady=(px(4), 0))
        result: list = [None]
        addr = {"v": address}

        def set_address(found: Optional[str]) -> bool:
            if not found or addr["v"]:
                return False
            addr["v"] = found
            if result[0] is None:
                return False  # formularz nadal otwarty: adres zostanie zapisany razem z punktem
            doc.set_address(result[0], found)  # punkt już dodany: adres dociągnięty po zamknięciu formularza
            return True

        def ok() -> None:
            name, coords = nv.get().strip(), cv.get().strip()
            if not name and (not editing or (doc.name_of(edit_el)
                                              and types[type_sel.index] == favedit.TYPE_OTHER)):
                err.set(t("edit_add_need_name"))  # przy edycji blokada tylko dla punktu, który miał nazwę
                return
            try:
                favedit.FavDoc.parse_coords(coords)
            except ValueError:
                err.set(t("edit_coords_bad"))
                return
            type_id = types[type_sel.index]
            if editing:
                if type_id != doc.type_of(edit_el):
                    owner = doc.type_owner(type_id, edit_el)
                    if owner is not None:
                        point = (doc.name_of(owner) or doc.description_of(owner)
                                 or t("edit_point_unnamed", id=owner.get("id", "")))
                        if not self.ask(t("edit_type_used", type=self._type_label(type_id), point=point,
                                          other=self._type_label(favedit.TYPE_OTHER)), kind="warning"):
                            return
                        doc.set_type(owner, favedit.TYPE_OTHER)
                    doc.set_type(edit_el, type_id)
                doc.set_text(edit_el, "name", name)
                doc.set_text(edit_el, "description", dv.get().strip())
                doc.set_coords(edit_el, coords)
                doc.move_to(edit_el, state["coll"])
                result[0] = edit_el
                dlg.destroy()
                return
            owner = doc.type_owner(type_id, None)
            if owner is not None:
                point = (doc.name_of(owner) or doc.description_of(owner)
                         or t("edit_point_unnamed", id=owner.get("id", "")))
                if not self.ask(t("edit_type_used_new", type=self._type_label(type_id), point=point,
                                  other=self._type_label(favedit.TYPE_OTHER)), kind="warning"):
                    return
            result[0] = doc.add_point(name, coords, dv.get().strip(), type_id, state["coll"])
            if addr["v"]:
                doc.set_address(result[0], addr["v"])
            dlg.destroy()

        frow = tk.Frame(footer, background=p.bg)
        frow.pack(fill="x", padx=px(24), pady=px(16))
        self._btn(frow, t("btn_cancel"), dlg.destroy, bg=p.bg, minwidth=110).pack(side="right", padx=(px(8), 0))
        self._btn(frow, t("edit_save_btn" if editing else "edit_add_btn"), ok, accent=True, bg=p.bg,
                  minwidth=110).pack(side="right")
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        if lookup is not None and not address:
            lookup(set_address)
        dialogs.show(self, dlg)
        self._edit_populate()  # także po anulowaniu: w oknie mogły powstać lub zniknąć kolekcje
        el = result[0]
        if el is not None:
            iid = str(doc.rows.index(el))
            self.edit_tree.selection_set(iid)
            self.edit_tree.see(iid)
        return el

    # ---- działania na zaznaczonych punktach ----------------------------
    def _edit_delete_selected(self) -> None:
        self._edit_close_editor(commit=True)
        els = self._edit_selected() if self.fav_doc else []
        if not els:
            return
        if not self.ask(self.t("edit_delete_confirm", n=len(els)), kind="warning"):
            return
        self.fav_doc.delete(els)
        self._edit_populate()

    def _edit_move_menu(self) -> None:
        self._edit_close_editor(commit=True)
        els = self._edit_selected() if self.fav_doc else []
        if not els:
            return
        labels = self.fav_doc.collection_labels()
        widgets.open_menu(self.edit_tools[1], labels + [self.t("edit_new_coll")],
                          lambda i: self._edit_change_collection(self._edit_selected(), i),
                          emphasis=(len(labels),), trash=self._edit_coll_trash(),
                          trash_tip=self.t("tip_delete_collection"), edit=self._edit_coll_edit(),
                          edit_tip=self.t("tip_edit_collection"), dot_colors=self._edit_coll_dots())

    def _edit_save_selection(self) -> None:
        t = self.t
        self._edit_close_editor(commit=True)
        els = self._edit_selected() if self.fav_doc else []
        if not els:
            return
        path = filedialog.asksaveasfilename(
            initialfile="default.fav.xml", defaultextension=".xml",
            filetypes=[(t("fav_xml_filetype"), "*.fav.xml"), ("*", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(self.fav_doc.subset_xml(els))
        except OSError as e:
            self.error(str(e))
            return
        self.info(t("edit_saved_selection", n=len(els), path=os.path.normpath(path)))

    # ---- wczytywanie i scalanie ----------------------------------------
    def _edit_can_replace(self) -> bool:
        doc = self.fav_doc
        return not (doc is not None and doc.dirty) or bool(self.ask(self.t("edit_discard"), kind="warning"))

    def _fav_device_display(self) -> str:
        return f"{self.t('storage_where_internal')}: " + favorites.device_path().removeprefix("/sdcard/")

    def _edit_deliver(self, text: str, source: str, merge: bool) -> None:
        """Przyjmuje wczytany tekst pliku: otwiera go do edycji albo scala z bieżącym."""
        t = self.t
        try:
            other = favedit.FavDoc.from_text(text, source)
        except favorites.FavError as e:
            self.error(t("edit_err_read", err=str(e)))
            return
        if not merge or self.fav_doc is None:
            self.fav_doc = other
            self._edit_populate()
            return
        doc = self.fav_doc
        choices: dict[int, str] = {}
        for type_id, cur, new in doc.merge_conflicts(other):
            def label(el) -> str:
                return doc.name_of(el) or doc.description_of(el) or t("edit_point_unnamed", id=el.get("id", ""))

            answer = dialogs.dialog(
                self, "warning", t("edit_merge_conflict_title"),
                t("edit_merge_conflict", type=self._type_label(type_id), cur=label(cur), new=label(new),
                  other=self._type_label(favedit.TYPE_OTHER)),
                [(t("edit_use_current"), "cur"), (t("edit_use_added"), "new"), (t("btn_cancel"), None)],
                cancel_value=None)
            if answer is None:
                return  # przerwano scalanie – nic nie zostało zmienione
            choices[type_id] = answer
        added, updated = doc.merge_from(other, choices)
        doc.source = f"{doc.source} + {source}"
        self._edit_populate()
        self.info(t("edit_merged", added=added, updated=updated))

    def _edit_load(self, source: str, merge: bool) -> None:
        t = self.t
        self._edit_close_editor(commit=True)
        if merge and self.fav_doc is None:
            return
        if source == "device":
            dev = self.ready_device()
            if not dev or not self.adb:
                self.warn(t("err_no_device"))
                return
            if not merge and not self._edit_can_replace():
                return
            try:
                text = favorites.pull_from_device(self.adb, dev.serial)  # tymczasowa kopia na czas wczytania
            except (AdbError, OSError) as e:
                self.error(t("edit_err_read", err=str(e)))
                return
            if text is None:
                self.warn(t("edit_no_file_device", path=self._fav_device_display()))
                return
            self._edit_deliver(text, t("edit_src_device", dev=dev.name), merge)
        elif source == "file":
            if not merge and not self._edit_can_replace():
                return
            start = self.cfg.last_edit_file
            path = filedialog.askopenfilename(
                initialdir=os.path.dirname(start) if start else None,
                filetypes=[(t("fav_xml_filetype"), "*.fav.xml *.xml"), ("*", "*.*")],
            )
            if not path:
                return
            try:
                text = favorites._read_text(Path(path))
            except OSError as e:
                self.error(t("edit_err_read", err=str(e)))
                return
            self.cfg.last_edit_file = path
            self.cfg.save()
            self._edit_deliver(text, os.path.normpath(path), merge)
        else:
            if not merge and not self._edit_can_replace():
                return
            start = self.r_file_var.get()
            path = filedialog.askopenfilename(
                initialdir=os.path.dirname(start) if start else self.dest_var.get() or None,
                filetypes=[("AutoMapa backup", "*.7z *.zip *.tar.gz *.tgz *.tar.xz *.txz"), ("*", "*.*")],
            )
            if not path:
                return
            arch = Path(path)

            def work(prog, log, cancel):
                prog(t("edit_load_backup"), None)
                member = favedit.find_member(archive.list_archive(arch))
                if member is None:
                    raise AdbError(t("edit_no_fav_backup"))
                tmp = Path(tempfile.mkdtemp(prefix="amm_fav_"))
                try:
                    return favorites._read_text(archive.extract_member(arch, member, tmp, cancel))
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)

            self._start_op(t("edit_load_backup"), work,
                           lambda text: self._edit_deliver(text, t("edit_src_backup", name=arch.name), merge))

    # ---- zapis ---------------------------------------------------------
    def _edit_send(self) -> None:
        t, doc = self.t, self.fav_doc
        self._edit_close_editor(commit=True)
        dev = self.ready_device()
        if doc is None:
            return
        if not dev or not self.adb:
            self.warn(t("err_no_device"))
            return
        shown = self._fav_device_display()
        xml = doc.serialize()
        serial = dev.serial

        def work() -> str:
            backup = favorites.backup_device_file(self.adb, serial)
            favorites.push_to_device(self.adb, serial, xml)
            text = t("edit_sent", path=shown)
            if backup is not None:
                text += chr(10) * 2 + t("edit_sent_backup", path=os.path.normpath(str(backup)))
            return text

        longest = (t("edit_sent", path=shown) + chr(10) * 2 + t("edit_sent_backup", path=os.path.normpath(
            str(favorites.backup_dir() / "default.fav.xml.20260101-000000"))))
        result = dialogs.run_task(
            self, t("edit_send_confirm", dev=dev.name, path=shown), longest, work, t("edit_sending"),
            {"confirm": t("confirm"), "done": t("info"), "error": t("error")},
            {"yes": t("btn_yes"), "no": t("btn_no"), "ok": t("btn_ok")},
            lambda e: t("fav_dev_err", err=str(e)))
        if result == "ok":
            doc.dirty = False
            self._edit_update_status()

    # ------------------------------------------------------------------
    # strona: Ulubione -> Konwertuj (.fav -> .fav.xml)
    # ------------------------------------------------------------------
    def _build_convert(self, page) -> None:
        t, p = self.t, self.pal
        self._title(page, "page_convert")
        info = self._card(page)
        self._wl(info, t("fav_intro")).grid(row=0, column=0, sticky="w")

        card = self._card(page)
        ttk.Label(card, text=t("fav_src"), style="CardH3.TLabel").grid(row=0, column=0, sticky="w", pady=(0, px(8)))
        self._path_row(card, 1, self.fav_var, self._browse_fav)
        self._wl(card, style="CardMuted.TLabel", textvariable=self.fav_info).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(px(10), 0))

        dest = self._card(page)
        ttk.Label(dest, text=t("fav_dest"), style="CardH3.TLabel").grid(row=0, column=0, sticky="w", pady=(0, px(8)))
        self._path_row(dest, 1, self.fav_out_var, self._browse_fav_out)

        bar = tk.Frame(page, background=p.bg)
        bar.pack(fill="x", pady=(px(2), px(14)))
        self.btn_convert = self._btn(bar, t("btn_convert"), self._on_convert, accent=True, bg=p.bg, minwidth=120)
        self.btn_convert.pack(side="left")

    def _fav_path(self) -> Optional[Path]:
        text = self.fav_var.get().strip().strip('"')
        if not text:
            return None
        p = Path(text)
        return p if p.is_file() else None

    def _browse_fav(self) -> None:
        start = self.fav_var.get()
        path = filedialog.askopenfilename(
            initialdir=os.path.dirname(start) if start else None,
            filetypes=[(self.t("fav_filetype"), "*.fav"), ("*", "*.*")],
        )
        if path:
            self.fav_var.set(os.path.normpath(path))

    def _browse_fav_out(self) -> None:
        start = self.fav_out_var.get()
        path = filedialog.asksaveasfilename(
            initialdir=os.path.dirname(start) if start else None,
            initialfile=os.path.basename(start) if start else "default.fav.xml",
            defaultextension=".xml",
            filetypes=[(self.t("fav_xml_filetype"), "*.fav.xml"), ("*", "*.*")],
        )
        if path:
            self.fav_out_var.set(os.path.normpath(path))

    def _on_fav_changed(self) -> None:
        t = self.t
        src = self._fav_path()
        if src is None:
            self.fav_info.set(t("fav_choose"))
            return
        self.fav_out_var.set(str(favorites.default_output(src)))
        try:
            n = len(favorites.parse_fav(src))
        except (favorites.FavError, OSError, ValueError) as e:
            self.fav_info.set(t("fav_info_bad", err=str(e)))
        else:
            self.fav_info.set(t("fav_info_ok", name=src.name, n=n))

    def _on_convert(self) -> None:
        t = self.t
        src = self._fav_path()
        if src is None:
            self.warn(t("fav_err_src"))
            return
        out = self.fav_out_var.get().strip().strip('"')
        if not out:
            self.warn(t("fav_err_dest"))
            return
        dest = Path(out)
        if dest.exists() and not self.ask(t("fav_confirm_overwrite", path=str(dest)), kind="warning"):
            return
        try:
            result, n = favorites.convert_file(src, dest)
        except (favorites.FavError, OSError, ValueError) as e:
            self.error(t("fav_err_convert", err=str(e)))
            return
        self.cfg.last_fav_file = str(src)
        self.cfg.save()
        self.info(t("fav_done", n=n, path=str(result)))
        dev = self.ready_device()
        if dev and self.adb:
            self._offer_device_update(dev, favorites.parse_fav(src))

    def _offer_device_update(self, dev: Device, new: list) -> None:
        """Po konwersji proponuje zaktualizowanie default.fav.xml w pamięci wewnętrznej urządzenia."""
        t = self.t
        shown = f"{t('storage_where_internal')}: " + favorites.device_path().removeprefix("/sdcard/")
        if not self.ask(t("fav_dev_offer", dev=dev.name, path=shown)):
            return
        serial = dev.serial
        notes: list[str] = []
        try:
            old_text = favorites.pull_from_device(self.adb, serial)
            tree = None
            if old_text is not None:
                try:
                    tree = favorites.parse_xml(old_text)
                except favorites.FavError:
                    notes.append(t("fav_dev_replace_note"))
            if tree is None:
                xml_text = favorites.build_xml(new)  # brak pliku albo nie da się go scalić – zastępujemy
                total = len(new)
            else:
                conflicts = favorites.core_conflicts(tree, new)
                overwrite = False
                if conflicts:
                    names = ", ".join(t(f"fav_type_{c}") for c in conflicts)
                    overwrite = bool(self.ask(t("fav_dev_overwrite_core", names=names), kind="warning"))
                total = favorites.merge(tree, new, overwrite)
                xml_text = favorites.serialize(tree)
        except (AdbError, OSError, favorites.FavError) as e:
            self.error(t("fav_dev_err", err=str(e)))
            return

        def work() -> str:
            backup = favorites.backup_device_file(self.adb, serial)
            favorites.push_to_device(self.adb, serial, xml_text)
            parts = [t("fav_dev_done", path=shown, n=total)] + notes
            if backup is not None:
                parts.append(t("edit_sent_backup", path=os.path.normpath(str(backup))))
            return (chr(10) * 2).join(parts)

        longest = (chr(10) * 2).join([t("fav_dev_done", path=shown, n=total)] + notes + [t("edit_sent_backup", path=os.path.normpath(
            str(favorites.backup_dir() / "default.fav.xml.20260101-000000")))])
        dialogs.run_task(
            self, t("fav_dev_working", dev=dev.name, path=shown), longest, work, t("edit_sending"),
            {"confirm": t("fav_dev_title"), "done": t("info"), "error": t("error")},
            {"yes": t("btn_yes"), "no": t("btn_no"), "ok": t("btn_ok")},
            lambda e: t("fav_dev_err", err=str(e)), autostart=True)

    # ------------------------------------------------------------------
    # strona: Ustawienia
    # ------------------------------------------------------------------
    def _setting_row(self, card, row: int, title: str, desc: str, make_control: Callable, last=False) -> None:
        text = tk.Frame(card, background=self.pal.card)
        text.grid(row=row * 2, column=0, sticky="w", pady=px(6))
        ttk.Label(text, text=title, style="Card.TLabel").pack(anchor="w")
        ttk.Label(text, text=desc, style="CardMuted.TLabel").pack(anchor="w")
        make_control(card).grid(row=row * 2, column=1, sticky="e", padx=(px(16), 0))
        if not last:
            FLine(card, self.pal).grid(row=row * 2 + 1, column=0, columnspan=2, sticky="ew", pady=px(4))

    def _build_settings(self, page) -> None:
        t, p = self.t, self.pal
        self._title(page, "page_settings")
        card = self._card(page)

        def select(values, current, handler):
            return lambda parent: FSelect(parent, p, values, current, on_change=handler, bg=p.card, width=250)

        langs = [t("opt_system"), t("opt_pl"), t("opt_en")]
        themes = [t("opt_system"), t("theme_light"), t("theme_dark")]
        self._fmt_codes = ["auto"] + archive.available_formats()
        fmts = [t("fmt_auto", fmt=archive.resolve_format("auto"))] + archive.available_formats()
        consoles = [t("opt_on"), t("opt_off")]
        idx = lambda codes, value: codes.index(value) if value in codes else 0
        self._setting_row(card, 0, t("lbl_language").rstrip(":"), t("set_language_desc"),
                          select(langs, idx(LANG_CODES, self.cfg.language), self._on_lang))
        self._setting_row(card, 1, t("lbl_theme").rstrip(":"), t("set_theme_desc"),
                          select(themes, idx(THEME_CODES, self.cfg.theme), self._on_theme))
        self._setting_row(card, 2, t("lbl_arch_format").rstrip(":"), t("set_format_desc"),
                          select(fmts, idx(self._fmt_codes, self.cfg.archive_format), self._on_fmt))
        self._setting_row(card, 3, t("set_console"), t("set_console_desc"),
                          select(consoles, idx(CONSOLE_CODES, self.cfg.console), self._on_console))
        self._setting_row(card, 4, t("set_map_group"), t("set_map_group_desc"),
                          select(consoles, idx(CONSOLE_CODES, self.cfg.map_group), self._on_map_group), last=True)

        adb_card = self._card(page)
        ttk.Label(adb_card, text=t("grp_adb"), style="CardH3.TLabel").grid(row=0, column=0, sticky="w")
        path = self.adb.path if self.adb else t("adb_not_found")
        ver = self.adb.version() if self.adb else ""
        self._wl(adb_card, f"{path}" + (f"  (v{ver})" if ver else ""), "CardMuted.TLabel").grid(
            row=1, column=0, sticky="w", pady=(px(6), 0))

    # ------------------------------------------------------------------
    # strona: O programie
    # ------------------------------------------------------------------
    def _build_about(self, page) -> None:
        t, p = self.t, self.pal
        self._title(page, "page_about")
        card = self._card(page)
        head = tk.Frame(card, background=p.card)
        head.grid(row=0, column=0, columnspan=2, sticky="w")
        try:
            img = tk.PhotoImage(file=str(ROOT / "assets" / "icon-48.png"))
            self._images.append(img)
            tk.Label(head, image=img, background=p.card).pack(side="left", padx=(0, px(14)))
        except tk.TclError:
            pass
        names = tk.Frame(head, background=p.card)
        names.pack(side="left")
        ttk.Label(names, text=t("app_title"), style="Title.TLabel").pack(anchor="w")
        ttk.Label(names, text=t("about_third"), style="CardMuted.TLabel").pack(anchor="w")
        self._sep(card, 1, pady=(14, 8))

        ver = self.adb.version() if self.adb else ""
        rows = [
            (t("about_version"), lambda par: ttk.Label(par, text=__version__, style="Card.TLabel")),
            (t("about_adb"), lambda par: ttk.Label(par, text=ver or "–", style="Card.TLabel")),
            (t("about_7zip"), lambda par: ttk.Label(par, text=archive.sevenzip_version() or "–", style="Card.TLabel")),
            (t("about_author"), lambda par: self._author_cell(par)),
            (t("about_license"), lambda par: self._license_cell(par)),
            (t("about_source"), lambda par: FLink(par, p, "github.com/likot180/AutoMapa-Android-Manager", URL_GITHUB, bg=p.card)),
        ]
        for i, (label, make) in enumerate(rows):
            r = 2 + i
            ttk.Label(card, text=label, style="CardMuted.TLabel").grid(row=r, column=0, sticky="w", pady=px(5))
            make(card).grid(row=r, column=1, sticky="e")

        donate = self._card(page)
        self._wl(donate, t("about_donate")).grid(row=0, column=0, sticky="w")
        logos = tk.Frame(donate, background=p.card)
        logos.grid(row=1, column=0, sticky="w", pady=(px(8), px(4)))
        size = 60 if widgets._scale >= 1.4 else 40
        for name, url in (("buycoffee", URL_BUYCOFFEE), ("revolut", URL_REVOLUT)):
            try:
                img = tk.PhotoImage(file=str(ROOT / "assets" / f"{name}-{p.name}-{size}.png"))
            except tk.TclError:
                continue
            self._images.append(img)
            FImageLink(logos, p, img, url, bg=p.card).pack(side="left", padx=(0, px(14)))
        ttk.Label(donate, text=t("about_thanks"), style="CardBold.TLabel").grid(row=2, column=0, sticky="w", pady=(px(4), 0))

    def _author_cell(self, parent):
        f = tk.Frame(parent, background=self.pal.card)
        ttk.Label(f, text="Piotr Deres", style="Card.TLabel").pack(side="left")
        FLink(f, self.pal, "likoton.pl", URL_AUTHOR, bg=self.pal.card).pack(side="left", padx=(px(6), 0))
        return f

    def _license_cell(self, parent):
        f = tk.Frame(parent, background=self.pal.card)
        ttk.Label(f, text=self.t("about_license_name"), style="Card.TLabel").pack(side="left", padx=(0, px(12)))
        self._btn(f, self.t("btn_read_license"), self._show_license).pack(side="left")
        return f

    def _show_license(self) -> None:
        """Jedno okno: licencja aplikacji (AGPL), wykaz składników zewnętrznych i pełne teksty ich licencji."""
        t = self.t
        parts: list[str] = []
        # po spakowaniu licencje leżą obok pliku .exe (jedna kopia), ze źródeł – w folderze aplikacji
        base = Path(sys.executable).parent if getattr(sys, "frozen", False) else ROOT
        rule = "\n\n" + "=" * 78 + "\n"
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.txt"):
            try:
                parts.append((base / name).read_text(encoding="utf-8").strip("\n"))
            except OSError:
                pass
        folder = base / "licenses"
        if folder.is_dir():
            for f in sorted(folder.iterdir()):
                try:
                    parts.append(f"{f.name}\n{'-' * len(f.name)}\n" + f.read_text(encoding="utf-8", errors="replace").strip("\n"))
                except OSError:
                    pass
        text = rule.join(parts) if parts else t("license_missing")
        dialogs.show_text(self, t("license_title"), text, t("btn_close"))

    # ------------------------------------------------------------------
    # ustawienia – obsługa
    # ------------------------------------------------------------------
    def _on_lang(self, i: int) -> None:
        if LANG_CODES[i] != self.cfg.language:
            self._apply_appearance(lang=LANG_CODES[i])

    def _on_theme(self, i: int) -> None:
        if THEME_CODES[i] != self.cfg.theme:
            self._apply_appearance(theme_=THEME_CODES[i])

    def _on_console(self, i: int) -> None:
        if CONSOLE_CODES[i] != self.cfg.console:
            if CONSOLE_CODES[i] == "on":
                self.cfg.console_collapsed = "1"  # po włączeniu dziennik jest domyślnie ukryty
            self._apply_appearance(console=CONSOLE_CODES[i])

    def _on_map_group(self, i: int) -> None:
        self.cfg.map_group = CONSOLE_CODES[i]
        self.cfg.save()
        view = getattr(self, "_map_view", None)
        try:  # otwarty podgląd mapy stosuje ustawienie od razu
            if view is not None and view.winfo_exists():
                view.group_on = self.cfg.map_group != "off"
                view._spread = None
                view.redraw()
        except tk.TclError:
            pass

    def _on_fmt(self, i: int) -> None:
        self.cfg.archive_format = self._fmt_codes[i]
        self.cfg.save()
        self._update_format_label()

    def _apply_appearance(self, lang: Optional[str] = None, theme_: Optional[str] = None,
                          console: Optional[str] = None) -> None:
        if self.busy:
            self.info(self.t("err_busy_settings"))
            self.root.after(30, lambda: self._rebuild_frozen())  # przywraca poprzednie wartości w polach
            return
        if lang is not None:
            self.cfg.language = lang
            self.i18n.set_language(lang)
        if theme_ is not None:
            self.cfg.theme = theme_
        if console is not None:
            self.cfg.console = console
        self.cfg.save()

        def rebuild():
            with self._frozen():
                self.pal = theme.apply(self.root, self.cfg.theme)
                theme.set_titlebar(self.root, self.pal.name == "dark")
                self._build_and_render()

        self.root.after(30, rebuild)

    @contextlib.contextmanager
    def _frozen(self):
        """Wstrzymuje rysowanie okna na czas przebudowy interfejsu. Bez tego Windows maluje pośrednie stany
        (stare kontrolki z nowymi kolorami, czarne prostokąty po zniszczonych oknach potomnych)."""
        hwnd = None
        if os.name == "nt":
            try:
                import ctypes

                user32 = ctypes.windll.user32
                hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
                if not user32.LockWindowUpdate(hwnd):
                    hwnd = None
            except Exception:  # noqa: BLE001
                hwnd = None
        try:
            yield
            if hwnd:
                self.root.update()  # układ i zdarzenia Configure dokończone, gdy rysowanie jest jeszcze wstrzymane
        finally:
            if hwnd:
                import ctypes

                ctypes.windll.user32.LockWindowUpdate(0)
                # INVALIDATE | ERASE | ALLCHILDREN | UPDATENOW: pełne, jednorazowe odświeżenie okna i kontrolek
                ctypes.windll.user32.RedrawWindow(hwnd, None, None, 0x0001 | 0x0004 | 0x0080 | 0x0100)

    def _rebuild_frozen(self) -> None:
        with self._frozen():
            self._build_and_render()

    def _build_and_render(self) -> None:
        self._build()
        self._render_status()
        self._refresh_states()

    def _update_format_label(self) -> None:
        if hasattr(self, "format_label"):
            self.format_label.configure(
                text=self.t("lbl_format", fmt=archive.resolve_format(self.cfg.archive_format)))

    # ------------------------------------------------------------------
    # stan urządzenia
    # ------------------------------------------------------------------
    def _on_dev_selected(self, idx: int) -> None:
        if 0 <= idx < len(self.devices):
            self.serial = self.devices[idx].serial
            self._on_devices(self.devices, self.dev_error)

    def _render_status(self) -> None:
        if not hasattr(self, "status_title"):
            return
        t, p = self.t, self.pal
        dev = self.current_device()
        wifi_text = ""
        show_instr = False
        side = (t("sidebar_no_device"), p.err)  # (tekst, kolor wypełnienia kropki)
        if self.adb is None:
            kind, title, detail = "Err", t("st_adb_missing_title"), t("st_adb_missing_detail")
        elif self.dev_error:
            kind, title, detail = "Err", t("st_adb_error_title"), self.dev_error
        elif dev is None:
            kind, title, detail = "Warn", t("st_nodev_title"), t("st_nodev_short")
            show_instr = True
        elif dev.state == "unauthorized":
            kind, title, detail = "Warn", t("st_unauth_title"), t("st_unauth_detail")
            side = (t("st_unauth_title"), p.warn)
        elif dev.state == "offline":
            kind, title, detail = "Warn", t("st_offline_title"), t("st_offline_detail")
        elif dev.state == "no permissions":
            kind, title, detail = "Warn", t("st_perm_title"), t("st_perm_detail")
        elif not dev.ready:
            kind, title, detail = "Warn", t("st_other_title", state=dev.state), ""
        else:
            info = self.probe.get(dev.serial, {})
            name = " ".join(x for x in (info.get("manufacturer", ""), info.get("model", "")) if x) or dev.name
            kind, title = "Ok", t("st_ready_title", name=name)
            detail = t("st_ready_detail", release=info.get("release") or "?", sdk=info.get("sdk") or "?",
                       transport=t("transport_" + dev.transport), serial=dev.serial)
            ip = info.get("ip", "")
            if dev.transport == "wifi" or info.get("wifi_debug") or info.get("tcp_port") not in (None, "", "0"):
                wifi_text = t("wifi_on", ip=ip) if ip else t("wifi_on_noip")
            elif info:
                wifi_text = t("wifi_possible", ip=ip) if ip else t("wifi_none")
            side = (name, p.ok)
        self.status_title.configure(text=title, style=f"{kind}.Title.TLabel")
        self.status_detail.configure(text=detail)
        (self.status_detail.grid if detail else self.status_detail.grid_remove)()
        self.status_wifi.configure(text=wifi_text)
        (self.status_wifi.grid if wifi_text else self.status_wifi.grid_remove)()
        if show_instr:
            if not self.instr_holder.winfo_ismapped():
                self.instr_holder.pack(fill="x")
        else:
            self.instr_holder.pack_forget()
        if dev is not None and not dev.ready and dev.state != "unauthorized":
            side = (title, p.warn)  # offline, brak uprawnień itp.
        self.side_dot.configure(image=widgets.dot_image(side[1]))
        self.side_dev.configure(text=side[0], foreground=p.fg if side[1] != p.err else p.muted)
        if len(self.devices) > 1:
            labels = [f"{d.name} · {d.serial} · {d.state}" for d in self.devices]
            idx = next((i for i, d in enumerate(self.devices) if d.serial == self.serial), 0)
            self.dev_select.set_values(labels, idx)
            self.dev_row.grid()
        else:
            self.dev_row.grid_remove()

    # ------------------------------------------------------------------
    # etykiety rozmiarów i stany kontrolek
    # ------------------------------------------------------------------
    def _hs(self, n: Optional[int]) -> str:
        return backup.human_size(n, self.i18n.decimal_comma)

    def _update_size_labels(self, failed: bool = False) -> None:
        t = self.t
        res = self.scan_result
        ready = self.ready_device() is not None
        for key in ITEM_KEYS + ["__all__"]:
            if res is None:
                self.size_vars[key].set("?" if failed else (t("size_scanning") if ready else ""))
            elif key == "__all__":
                self.size_vars[key].set(self._hs(res.total) if res.dir_exists else t("size_missing"))
            else:
                info = res.items.get(key)
                self.size_vars[key].set(self._hs(info.size) if info and info.exists else t("size_missing"))
        if res is not None and res.extra_size is not None:
            self.extra_info.set(t("lbl_total_extra", size=self._hs(res.extra_size)))
        else:
            self.extra_info.set("")

    def _item_exists(self, key: str) -> bool:
        if self.scan_result is None:
            return True
        info = self.scan_result.items.get(key)
        return bool(info and info.exists)

    def _refresh_states(self) -> None:
        if not hasattr(self, "btn_backup"):
            return
        ready = self.ready_device() is not None
        idle = not self.busy
        on = lambda c: "normal" if c else "disabled"
        self.btn_backup.configure(state=on(ready and idle))
        self.btn_rescan.configure(state=on(ready and idle))
        self.btn_wifi.configure(state=on(self.adb is not None))
        self.btn_disable.configure(state=on(ready and idle))
        self.btn_refresh.configure(state=on(self.adb is not None and idle))
        for key, cb in self.item_checks.items():
            cb.configure(state=on(idle and self.mode.get() == "selected" and self._item_exists(key)))
        data_selected = self.mode.get() == "all" or self.item_vars["data"].get()
        self.extra_chk.configure(state=on(idle and data_selected))
        c = self.content
        self.btn_load.configure(state=on(idle))
        self.btn_restore.configure(state=on(ready and idle and c is not None))
        for key, cb in self.r_checks.items():
            cb.configure(state=on(idle and c is not None and key in c.items and self.r_mode.get() == "selected"))
        has_extra = c is not None and (c.has_android_data or c.has_private)
        self.r_extra_chk.configure(state=on(idle and has_extra))
        self.btn_install.configure(state=on(ready and idle and self._apk_path() is not None))
        self.btn_maps.configure(state=on(ready and idle and self._map_path() is not None and bool(self.map_name_var.get().strip())))
        self.storage_select.configure(state=on(idle))

    # ------------------------------------------------------------------
    # operacje w tle
    # ------------------------------------------------------------------
    def _log(self, msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        self.log_lines.append(line)
        if self.footer_log is not None:
            self.footer_log.configure(state="normal")
            self.footer_log.insert("end", line + "\n")
            self.footer_log.configure(state="disabled")
            self.footer_log.see("end")

    def _set_progress(self, text: str, frac: Optional[float]) -> None:
        if not self.busy:
            return
        self._op_status = text
        self.footer_status.configure(text=text)
        if frac is None:
            self.footer_pct.configure(text="")
            if self.footer.winfo_ismapped():
                self.footer_bar.start()
        else:
            self.footer_pct.configure(text=f"{int(frac * 100)}%")
            self.footer_bar.set(frac)

    def _start_op(self, title: str, work: Callable, on_ok: Callable) -> None:
        if self.busy:
            self.info(self.t("err_busy"))
            return
        self.busy = True
        self.cancel_event = threading.Event()
        cancel = self.cancel_event
        dev = self.ready_device()
        serial = dev.serial if dev else None
        self.log_lines = []
        if self.footer_log is not None:
            self.footer_log.configure(state="normal")
            self.footer_log.delete("1.0", "end")
            self.footer_log.configure(state="disabled")
        self._log(title)
        self._schedule_footer(title)
        self._set_progress(title, None)
        self._refresh_states()

        def prog(text, frac=None):
            self.post(self._set_progress, text, frac)

        def log(msg):
            self.post(self._log, msg)

        def runner():
            try:
                result = work(prog, log, cancel)
            except Cancelled:
                self.post(self._op_done, "cancel", None, on_ok)
            except Exception as e:  # noqa: BLE001
                if serial and self._device_gone(serial):
                    self.post(self._op_done, "disconnected", e, on_ok)  # komunikaty adb byłyby tylko szumem
                else:
                    self.post(self._op_done, "error", e, on_ok)
            else:
                self.post(self._op_done, "ok", result, on_ok)

        threading.Thread(target=runner, daemon=True).start()

    def _device_gone(self, serial: str) -> bool:
        """Czy urządzenie, na którym szła operacja, zniknęło lub przestało odpowiadać (wywoływane w wątku)."""
        try:
            devs = self.adb.devices()
        except Exception:  # noqa: BLE001
            return True
        return not any(d.serial == serial and d.ready for d in devs)

    def _op_done(self, status: str, result, on_ok: Callable) -> None:
        t = self.t
        self.busy = False
        self._hide_footer()
        self._refresh_states()
        if status == "cancel":
            self._log(t("log_cancelled"))
        elif status == "disconnected":
            self._log(t("err_disconnected"))
            self.warn(t("err_disconnected"))
            self._refresh_now()
        elif status == "error":
            self._log(t("log_failed", err=str(result).splitlines()[0] if str(result) else ""))
            self.error(str(result))
        else:
            on_ok(result)
        if self.ready_device() and status not in ("cancel", "disconnected"):
            self._rescan()

    # ------------------------------------------------------------------
    # kopia
    # ------------------------------------------------------------------
    def _browse_dest(self) -> None:
        d = filedialog.askdirectory(initialdir=self.dest_var.get() or None, mustexist=False)
        if d:
            self.dest_var.set(os.path.normpath(d))

    def _on_backup(self) -> None:
        t = self.t
        dev = self.ready_device()
        if not dev:
            self.warn(t("err_no_device"))
            return
        dest = self.dest_var.get().strip()
        if not dest:
            self.warn(t("err_no_dest"))
            return
        if self.mode.get() == "all":
            selection: backup.Selection = "all"
        else:
            selection = {k for k in ITEM_KEYS if self.item_vars[k].get() and self._item_exists(k)}
            if not selection:
                self.warn(t("err_no_items"))
                return
        extra = self.extra_var.get() and (selection == "all" or "data" in selection)
        fmt = archive.resolve_format(self.cfg.archive_format)
        self.cfg.last_backup_dir = dest
        self.cfg.save()
        info = dict(self.probe.get(dev.serial, {}))
        info["serial"] = dev.serial
        serial = dev.serial

        def work(prog, log, cancel):
            return backup.run_backup(self.adb, serial, selection, Path(dest), fmt, extra,
                                     prog, log, cancel, info, t)

        def ok(path: Path):
            size = self._hs(path.stat().st_size)
            self.info(t("done_backup", path=str(path), size=size))

        self._start_op(t("op_backup"), work, ok)

    # ------------------------------------------------------------------
    # przywracanie
    # ------------------------------------------------------------------
    def _browse_archive(self) -> None:
        start = self.r_file_var.get()
        path = filedialog.askopenfilename(
            initialdir=os.path.dirname(start) if start else self.dest_var.get() or None,
            filetypes=[("AutoMapa backup", "*.7z *.zip *.tar.gz *.tgz *.tar.xz *.txz"), ("*", "*.*")],
        )
        if path:
            self.r_file_var.set(os.path.normpath(path))
            self._load_archive()

    def _update_restore_labels(self) -> None:
        t = self.t
        c = self.content
        for k in ITEM_KEYS:
            if c is None:
                self.r_size_vars[k].set("")
            else:
                self.r_size_vars[k].set(self._hs(c.items[k]) if k in c.items else t("size_missing"))
        if c is None:
            self.restore_info.set(t("restore_hint"))
            return
        lines = [t("content_summary", size=self._hs(c.total))]
        if c.others:
            lines.append(t("content_others", names=", ".join(c.others[:6])))
        what = [n for n, f in (("Android/data", c.has_android_data), ("run-as", c.has_private)) if f]
        if what:
            lines.append(t("content_extra", what=", ".join(what)))
        if not c.items and not c.others:
            lines = [t("content_empty")]
        self.restore_info.set("\n".join(lines))

    def _load_archive(self) -> None:
        t = self.t
        path = Path(self.r_file_var.get().strip())
        if not path.is_file():
            self.warn(t("err_no_file"))
            return
        self.cfg.last_restore_file = str(path)
        self.cfg.save()

        def work(prog, log, cancel):
            prog(t("p_loading"), None)
            return backup.analyse(path)

        def ok(content):
            self.content = content
            for k in ITEM_KEYS:
                self.r_item_vars[k].set(k in content.items)
            self.r_extra_var.set(content.has_android_data or content.has_private)
            self._update_restore_labels()
            self._refresh_states()

        self.content = None
        self._update_restore_labels()
        self._start_op(t("p_loading"), work, ok)

    def _on_restore(self) -> None:
        t = self.t
        dev = self.ready_device()
        c = self.content
        if not dev:
            self.warn(t("err_no_device"))
            return
        path = Path(self.r_file_var.get().strip())
        if c is None or not path.is_file():
            self.warn(t("err_no_file"))
            return
        if self.r_mode.get() == "all":
            selection: backup.Selection = "all"
            names = t("all_items")
        else:
            selection = {k for k in ITEM_KEYS if self.r_item_vars[k].get() and k in c.items}
            if not selection:
                self.warn(t("err_no_items"))
                return
            names = ", ".join(backup.ITEM_BY_KEY[k].name for k in ITEM_KEYS if k in selection)
        replace = self.replace_var.get()
        extra = self.r_extra_var.get() and (c.has_android_data or c.has_private)
        msg = t("confirm_restore", name=dev.name, items=names,
                replace=t("confirm_replace_yes" if replace else "confirm_replace_no"))
        if not self.ask(msg, kind="warning"):
            return
        serial = dev.serial

        def work(prog, log, cancel):
            return backup.run_restore(self.adb, serial, path, c, selection, extra, replace,
                                      prog, log, cancel, t)

        self._start_op(t("op_restore"), work, lambda n: self.info(t("done_restore", n=n)))

    # ------------------------------------------------------------------
    # instalacja APK
    # ------------------------------------------------------------------
    def _apk_path(self) -> Optional[Path]:
        raw = self.apk_var.get().strip()
        p = Path(raw) if raw else None
        return p if p and p.is_file() and p.suffix.lower() == ".apk" else None

    def _browse_apk(self) -> None:
        start = self.apk_var.get()
        path = filedialog.askopenfilename(
            initialdir=os.path.dirname(start) if start else None,
            filetypes=[("Android package", "*.apk"), ("*", "*.*")],
        )
        if path:
            self.apk_var.set(os.path.normpath(path))

    def _on_apk_changed(self) -> None:
        t = self.t
        p = self._apk_path()
        if p is None:
            self.apk_info.set(t("inst_choose"))
        else:
            self.apk_info.set(
                t("inst_file_info", name=p.name, size=self._hs(p.stat().st_size)) + "\n"
                + t("inst_command", cmd=install.command_text(p.name))
            )
        self._refresh_states()

    def _on_install(self) -> None:
        t = self.t
        dev = self.ready_device()
        if not dev:
            self.warn(t("err_no_device"))
            return
        apk = self._apk_path()
        if apk is None:
            self.warn(t("err_apk"))
            return
        if not self.ask(t("confirm_install", name=apk.name, dev=dev.name), kind="warning"):
            return
        self.cfg.last_apk_file = str(apk)
        self.cfg.save()
        serial = dev.serial

        def work(prog, log, cancel):
            try:
                return install.run_install(self.adb, serial, apk, prog, log, cancel, t)
            except install.DowngradeError:
                return install.DOWNGRADE  # decyzję o odinstalowaniu podejmuje użytkownik (w wątku GUI)

        def done(result):
            if result is install.DOWNGRADE:
                self._offer_reinstall(apk, serial)
            else:
                self.info(t("done_install"))

        self._start_op(t("op_install"), work, done)

    def _offer_reinstall(self, apk: Path, serial: str) -> None:
        """Android nie pozwala na obniżenie wersji – proponujemy odinstalowanie obecnej i instalację wybranej."""
        t = self.t
        if not self.ask(t("confirm_reinstall", name=apk.name), kind="warning"):
            return

        def work(prog, log, cancel):
            install.run_reinstall(self.adb, serial, apk, prog, log, cancel, t)

        self._start_op(t("op_reinstall"), work, lambda _: self.info(t("done_install")))

    # ------------------------------------------------------------------
    # wgrywanie map
    # ------------------------------------------------------------------
    def _map_path(self) -> Optional[Path]:
        raw = self.map_file_var.get().strip()
        p = Path(raw) if raw else None
        return p if p and p.is_file() and p.suffix.lower() == ".zip" else None

    def _browse_map(self) -> None:
        start = self.map_file_var.get()
        path = filedialog.askopenfilename(
            initialdir=os.path.dirname(start) if start else None,
            filetypes=[("ZIP", "*.zip"), ("*", "*.*")],
        )
        if path:
            self.map_file_var.set(os.path.normpath(path))

    def _storage(self) -> maps.Storage:
        return self.storages[min(self.storage_idx, len(self.storages) - 1)]

    def _storage_labels(self) -> list[str]:
        t = self.t
        labels = []
        for s in self.storages:
            free = self._hs(s.free) if s.free is not None else "?"
            labels.append(t("storage_internal", free=free) if s.kind == "internal"
                          else t("storage_sd", id=s.ident, free=free))
        return labels

    def _set_storages(self, storages: list) -> None:
        self.storages = storages or [maps.Storage("internal", "/sdcard")]
        self.storage_idx = 0
        if hasattr(self, "storage_select"):
            self.storage_select.set_values(self._storage_labels(), 0)
        self._update_storage_note()
        self._update_map_target()

    def _update_storage_note(self) -> None:
        has_sd = any(s.kind == "sd" for s in self.storages)
        self.storage_note.set(self.t("storage_sd_found") if has_sd else self.t("storage_no_sd"))

    def _on_storage_selected(self, idx: int) -> None:
        self.storage_idx = idx
        self._update_map_target()

    def _on_map_file_changed(self) -> None:
        t = self.t
        p = self._map_path()
        if p is None:
            self.map_info.set(t("maps_choose"))
        else:
            try:
                info = maps.identify_map(p)
            except Exception as e:  # noqa: BLE001
                self.map_name_var.set("")
                self.map_info.set(t("maps_zip_error", err=str(e)))
            else:
                self.map_name_var.set(info.name or "")
                text = t("maps_file_info", count=info.count, size=self._hs(info.size))
                if info.name:
                    text += "\n" + t("maps_recognized", name=info.name, source=t("maps_src_" + info.source))
                else:
                    text += "\n" + t("maps_not_recognized")
                self.map_info.set(text)
        self._update_storage_note()
        self._update_map_target()
        self._refresh_states()

    def _update_map_target(self) -> None:
        name = self.map_name_var.get().strip()
        st = self._storage()
        if name:
            # /sdcard to w Androidzie nazwa pamięci wewnętrznej (nie karty), więc pokazujemy nośnik słownie
            where = (self.t("storage_where_internal") if st.kind == "internal"
                     else self.t("storage_where_sd", id=st.ident))
            path = f"{where} › {maps.MAPS_SUBPATH}/{name}"
        else:
            path = "–"
        self.map_target.set(self.t("maps_target_label") + " " + path)
        self._refresh_states()

    def _on_install_map(self) -> None:
        t = self.t
        dev = self.ready_device()
        if not dev:
            self.warn(t("err_no_device"))
            return
        zpath = self._map_path()
        name = self.map_name_var.get().strip()
        if zpath is None:
            self.warn(t("err_map_zip"))
            return
        if not name:
            self.warn(t("err_map_name"))
            return
        storage = self._storage()
        target = maps.target_dir(storage.root, name)
        if not self.ask(t("confirm_maps", name=zpath.name, dev=dev.name, path=target), kind="warning"):
            return
        self.cfg.last_map_file = str(zpath)
        self.cfg.save()
        serial = dev.serial

        def work(prog, log, cancel):
            return maps.run_install_map(self.adb, serial, zpath, storage, name, prog, log, cancel, t)

        self._start_op(t("op_maps"), work, lambda path: self.info(t("done_maps", path=path)))

    # ------------------------------------------------------------------
    # okna: Wi-Fi i wyłączanie debugowania
    # ------------------------------------------------------------------
    def _open_wifi(self) -> None:
        t, p = self.t, self.pal
        dlg, body, footer = dialogs.make_shell(self, t("wifi_title"))
        pad = tk.Frame(body, background=p.card)
        pad.pack(fill="both", expand=True, padx=px(26), pady=px(22))
        W = px(560)
        usb = next((d for d in self.devices if d.ready and d.transport == "usb"), None)
        info = self.probe.get(usb.serial, {}) if usb else {}
        ip = info.get("ip", "")
        out = tk.StringVar()

        def head(text):
            ttk.Label(pad, text=text, style="CardH3.TLabel").pack(anchor="w")

        def hint(text):
            ttk.Label(pad, text=text, style="CardMuted.TLabel", wraplength=W, justify="left").pack(anchor="w", pady=(px(2), 0))

        head(t("wifi_usb_head"))
        hint(t("wifi_usb_intro"))
        ttk.Label(pad, text=t("wifi_usb_none") if not usb else (t("wifi_usb_ip", ip=ip) if ip else t("wifi_usb_noip")),
                  style="Card.TLabel").pack(anchor="w", pady=(px(6), 0))
        row = tk.Frame(pad, background=p.card)
        row.pack(anchor="w", pady=px(8))
        ttk.Label(row, text=t("wifi_port"), style="Card.TLabel").pack(side="left")
        port = tk.StringVar(value="5555")
        FEntry(row, p, port, width=80, bg=p.card).pack(side="left", padx=px(10))
        btn_enable = self._btn(row, t("wifi_enable"), lambda: None)
        btn_enable.pack(side="left")
        if not (usb and ip):
            btn_enable.configure(state="disabled")

        FLine(pad, p).pack(fill="x", pady=px(12))
        head(t("wifi_conn_head"))
        hint(t("wifi_conn_hint"))
        row2 = tk.Frame(pad, background=p.card)
        row2.pack(anchor="w", pady=px(8))
        addr = tk.StringVar(value=f"{ip}:5555" if ip else "")
        FEntry(row2, p, addr, width=230, bg=p.card).pack(side="left")
        btn_conn = self._btn(row2, t("wifi_connect"), lambda: None)
        btn_conn.pack(side="left", padx=px(8))
        btn_disc = self._btn(row2, t("wifi_disconnect"), lambda: None)
        btn_disc.pack(side="left")

        FLine(pad, p).pack(fill="x", pady=px(12))
        head(t("wifi_pair_head"))
        hint(t("wifi_pair_hint"))
        row3 = tk.Frame(pad, background=p.card)
        row3.pack(anchor="w", pady=px(8))
        paddr, pcode = tk.StringVar(), tk.StringVar()
        ttk.Label(row3, text=t("wifi_pair_addr"), style="Card.TLabel").pack(side="left")
        FEntry(row3, p, paddr, width=200, bg=p.card).pack(side="left", padx=px(8))
        ttk.Label(row3, text=t("wifi_pair_code"), style="Card.TLabel").pack(side="left")
        FEntry(row3, p, pcode, width=90, bg=p.card).pack(side="left", padx=px(8))
        btn_pair = self._btn(row3, t("wifi_pair"), lambda: None)
        btn_pair.pack(side="left")

        FLine(pad, p).pack(fill="x", pady=px(12))
        head(t("wifi_qr_head"))
        hint(t("wifi_qr_hint"))
        row4 = tk.Frame(pad, background=p.card)
        row4.pack(anchor="w", pady=px(8))
        btn_qr = self._btn(row4, t("wifi_qr_show"), lambda: None)
        btn_qr.pack(side="left")

        ttk.Label(pad, textvariable=out, style="Card.TLabel", wraplength=W, justify="left").pack(anchor="w", pady=(px(10), 0))
        frow = tk.Frame(footer, background=p.bg)
        frow.pack(fill="x", padx=px(24), pady=px(16))
        self._btn(frow, t("btn_close"), dlg.destroy, accent=True, bg=p.bg, minwidth=110).pack(side="right")
        dlg.bind("<Escape>", lambda e: dlg.destroy())

        all_btns = (btn_enable, btn_conn, btn_disc, btn_pair, btn_qr)

        def run(fn: Callable[[], str]) -> None:
            out.set(t("wifi_working"))
            for b in all_btns:
                b.configure(state="disabled")

            def work():
                try:
                    msg = fn()
                except Exception as e:  # noqa: BLE001
                    msg = str(e)

                def fin():
                    if not dlg.winfo_exists():
                        return
                    out.set(translate_adb_message(msg, t))
                    btn_enable.configure(state="normal" if (usb and ip) else "disabled")
                    for b in (btn_conn, btn_disc, btn_pair, btn_qr):
                        b.configure(state="normal")
                    self._wake.set()

                self.post(fin)

            threading.Thread(target=work, daemon=True).start()

        def do_enable():
            try:
                prt = int(port.get())
            except ValueError:
                return t("wifi_need_addr")
            ok, msg = self.adb.tcpip(usb.serial, prt)
            if not ok:
                return msg
            time.sleep(2.5)
            return msg + "\n" + self.adb.connect(f"{ip}:{prt}")[1]

        def valid(a: str) -> bool:
            return ":" in a and a.rsplit(":", 1)[1].isdigit()

        btn_enable.configure(command=lambda: run(do_enable))
        btn_conn.configure(command=lambda: run(lambda: self.adb.connect(addr.get().strip())[1])
                           if valid(addr.get().strip()) else out.set(t("wifi_need_addr")))
        btn_disc.configure(command=lambda: run(lambda: self.adb.disconnect(addr.get().strip())[1]))
        btn_pair.configure(command=lambda: run(lambda: self.adb.pair(paddr.get().strip(), pcode.get().strip())[1])
                           if valid(paddr.get().strip()) else out.set(t("wifi_need_addr")))
        def do_qr() -> None:
            self._open_qr_pair(dlg, out)
            self._wake.set()

        btn_qr.configure(command=do_qr)
        dialogs.show(self, dlg)

    def _open_qr_pair(self, parent_dlg: tk.Toplevel, out: tk.StringVar) -> None:
        """Okno z kodem QR: telefon (Debugowanie bezprzewodowe -> Sparuj urządzenie za pomocą kodu QR) skanuje
        kod, ogłasza się w sieci (mDNS), a aplikacja paruje się z nim i łączy."""
        t, p = self.t, self.pal
        if not self.adb:
            return
        alphabet = string.ascii_letters + string.digits
        name = "studio-" + "".join(secrets.choice(alphabet) for _ in range(10))
        password = "".join(secrets.choice(alphabet) for _ in range(12))
        matrix = qr.make_matrix(f"WIFI:T:ADB;S:{name};P:{password};;")

        dlg, body, footer = dialogs.make_shell(self, t("wifi_qr_title"))
        pad = tk.Frame(body, background=p.card)
        pad.pack(fill="both", expand=True, padx=px(26), pady=px(22))
        ttk.Label(pad, text=t("wifi_qr_title"), style="CardH3.TLabel").pack(anchor="w")
        ttk.Label(pad, text=t("wifi_qr_steps"), style="CardMuted.TLabel", wraplength=px(420), justify="left").pack(
            anchor="w", pady=(px(4), px(12)))
        quiet, n = 4, len(matrix)
        cell = max(px(7), 1)
        size = (n + 2 * quiet) * cell
        canvas = tk.Canvas(pad, width=size, height=size, background="white", highlightthickness=0, borderwidth=0)
        canvas.pack(pady=(0, px(12)))
        for r, row in enumerate(matrix):  # ciemne moduły; łączymy sąsiednie w poziome pasy
            c = 0
            while c < n:
                if row[c]:
                    start = c
                    while c < n and row[c]:
                        c += 1
                    canvas.create_rectangle((start + quiet) * cell, (r + quiet) * cell, (c + quiet) * cell,
                                            (r + quiet + 1) * cell, fill="black", outline="black")
                else:
                    c += 1
        status = tk.StringVar(value=t("wifi_qr_waiting"))
        ttk.Label(pad, textvariable=status, style="Card.TLabel", wraplength=px(420), justify="left").pack(anchor="w")

        cancel = threading.Event()
        closed = threading.Event()
        frow = tk.Frame(footer, background=p.bg)
        frow.pack(fill="x", padx=px(24), pady=px(16))

        def close() -> None:
            closed.set()
            cancel.set()
            if dlg.winfo_exists():
                dlg.destroy()

        btn_close = self._btn(frow, t("btn_cancel"), close, accent=True, bg=p.bg, minwidth=110)
        btn_close.pack(side="right")
        dlg.bind("<Escape>", lambda e: close())
        dlg.protocol("WM_DELETE_WINDOW", close)

        def work() -> None:
            try:
                ok, msg = self.adb.pair_by_qr(
                    name, password, cancel, 120,
                    on_status=lambda s: self.post(lambda: dlg.winfo_exists() and status.set(t("wifi_qr_pairing"))))
            except Cancelled:
                return
            except Exception as e:  # noqa: BLE001
                ok, msg = False, str(e)

            def fin() -> None:
                if closed.is_set():
                    return
                if msg == "timeout":
                    text = t("wifi_qr_timeout")
                else:
                    text = translate_adb_message(msg.replace("no-connect-service", ""), t)
                    if msg.endswith("no-connect-service"):
                        text += "\n" + t("wifi_qr_noconnect")
                    if not ok and not text:
                        text = t("wifi_qr_failed")
                if dlg.winfo_exists():
                    dlg.destroy()
                out.set(text)
                self._wake.set()

            self.post(fin)

        threading.Thread(target=work, daemon=True).start()
        dialogs.show(self, dlg)
        cancel.set()
        try:
            parent_dlg.grab_set()
        except tk.TclError:
            pass

    def _open_disable(self) -> None:
        t, p = self.t, self.pal
        dev = self.ready_device()
        if not dev:
            return
        dlg, body, footer = dialogs.make_shell(self, t("dis_title"))
        pad = tk.Frame(body, background=p.card)
        pad.pack(fill="both", expand=True, padx=px(26), pady=px(22))
        ttk.Label(pad, text=t("dis_title"), style="CardH3.TLabel").pack(anchor="w")
        ttk.Label(pad, text=t("dis_intro"), style="CardMuted.TLabel", wraplength=px(500), justify="left").pack(
            anchor="w", pady=(px(4), px(10)))
        opts = [
            ("adb_wifi_enabled", t("dis_wifi"), tk.BooleanVar(value=False)),
            ("development_settings_enabled", t("dis_dev"), tk.BooleanVar(value=False)),
            ("adb_enabled", t("dis_usb"), tk.BooleanVar(value=True)),
        ]
        checks = {}
        for name, label, var in opts:
            checks[name] = self._check(pad, label, var)
            checks[name].pack(anchor="w")
        out = tk.StringVar()
        ttk.Label(pad, textvariable=out, style="Card.TLabel", wraplength=px(500), justify="left").pack(
            anchor="w", pady=(px(10), 0))
        frow = tk.Frame(footer, background=p.bg)
        frow.pack(fill="x", padx=px(24), pady=px(16))
        self._btn(frow, t("btn_close"), dlg.destroy, bg=p.bg, minwidth=110).pack(side="right", padx=(px(8), 0))
        btn = self._btn(frow, t("dis_run"), lambda: None, accent=True, bg=p.bg, minwidth=110)
        btn.pack(side="right")
        dlg.bind("<Escape>", lambda e: dlg.destroy())

        def run():
            chosen = [(n, l) for n, l, v in opts if v.get()]
            if not chosen:
                out.set(t("dis_none"))
                return
            btn.configure(state="disabled")
            serial = dev.serial

            def work():
                lines, done = [], []
                for name, label in chosen:  # adb_enabled jest ostatnie
                    try:
                        ok, msg = self.adb.settings_put(serial, name, 0)
                    except AdbError as e:
                        ok, msg = False, str(e)
                    if ok:
                        done.append(name)
                    lines.append(t("dis_ok", name=label) if ok else t("dis_fail", name=label, err=msg))

                def fin():
                    if dlg.winfo_exists():
                        out.set(t("dis_done", lines="\n".join(lines)))
                        for name in done:  # wykonane pozycje odznaczamy i blokujemy; resztę można od razu wyłączyć
                            for o_name, _, var in opts:
                                if o_name == name:
                                    var.set(False)
                            checks[name].configure(state="disabled")
                        btn.configure(state="normal")
                    self._wake.set()

                self.post(fin)

            threading.Thread(target=work, daemon=True).start()

        btn.configure(command=run)
        dialogs.show(self, dlg)


def _set_app_icon(root: tk.Tk) -> None:
    assets = ROOT / "assets"
    try:
        root._icon_img = tk.PhotoImage(file=str(assets / "icon.png"))  # type: ignore[attr-defined]
        root.iconphoto(True, root._icon_img)  # type: ignore[attr-defined]
    except tk.TclError:
        pass
    if os.name == "nt":
        try:
            root.iconbitmap(default=str(assets / "app.ico"))
        except tk.TclError:
            pass
        _set_window_icons(root, assets / "app.ico")


def _set_window_icons(root: tk.Tk, ico: Path) -> None:
    """Ikona w pasku tytułu i na pasku zadań ustawiona wprost (WM_SETICON) w rozmiarach pasujących do DPI –
    sama iconphoto/iconbitmap potrafi zostawić pasek tytułu z ikoną domyślną."""
    try:
        import ctypes

        u = ctypes.windll.user32
        u.LoadImageW.restype = ctypes.c_void_p
        u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        root.update_idletasks()
        hwnd = u.GetParent(root.winfo_id()) or root.winfo_id()
        for kind, metric in ((0, 49), (1, 11)):  # ICON_SMALL / SM_CXSMICON, ICON_BIG / SM_CXICON
            size = u.GetSystemMetrics(metric)
            handle = u.LoadImageW(None, str(ico), 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
            if handle:
                u.SendMessageW(hwnd, 0x0080, kind, handle)  # WM_SETICON
                root._win_icons = getattr(root, "_win_icons", []) + [handle]  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass


def main() -> None:
    from .adb import Adb, locate_adb

    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            if not getattr(sys, "frozen", False):
                # uruchomienie ze źródeł: własna ikona na pasku zadań zamiast ikony python.exe.
                # W wersji spakowanej Windows bierze nazwę i ikonę prosto z pliku .exe (informacje o wersji).
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Likoton.AutoMapaAndroidManager")
        except Exception:
            pass
    root = tk.Tk()
    _set_app_icon(root)
    # okno dopasowane do ekranu; zawartość przewija się, gdy okno jest niskie
    w = min(1180, root.winfo_screenwidth() - 60)
    h = min(820, root.winfo_screenheight() - 120)
    root.geometry(f"{w}x{h}+{max((root.winfo_screenwidth() - w) // 2, 0)}+20")
    root.minsize(min(980, w), 480)
    path = locate_adb()
    App(root, Config.load(), Adb(path) if path else None)
    root.mainloop()
