"""Wbudowana mapa (kafelki OpenStreetMap) jako widżet Tkintera – bez dodatkowych zależności.

Kafelki są pobierane w tle (urllib), a obrazy PNG wczytuje sam Tk. Obsługa: przeciąganie, kółko myszy
i podwójne kliknięcie (powiększanie), przyciski +/−, kliknięcie znacznika pokazuje jego opis."""
from __future__ import annotations

import base64
import math
import os
import time
import queue
import tkinter as tk
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

import tkinter.font as tkfont

from . import __version__, theme, typeicons
from .config import config_dir
from .widgets import _circle, draw_chevron, draw_round, px, render


def marker_image(color: str, selected: bool, legend: bool = False):
    """Wygładzony znacznik (kółko z białą obwódką i cieniem) – rysowany z antyaliasingiem jako obrazek."""
    d = px(26 if selected else 20) if not legend else px(14)
    c = d / 2.0
    ring = c - 1.0
    ww = max(px(2), 2) * (0.75 if legend else 1.0)
    shapes = [("#6b6b6b", _circle(c, c, ring + 0.9)),  # cienka ciemna krawędź, żeby biała obwódka była widoczna na jasnej mapie
              ("#ffffff", _circle(c, c, ring)),
              (color, _circle(c, c, ring - ww))]
    return render(("mapdot", color, selected, legend, d), d, d, shapes)

TILE = 256
MIN_ZOOM, MAX_ZOOM = 2, 19
TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
USER_AGENT = f"AutoMapaAndroidManager/{__version__} (desktop favorites viewer)"
TEMP_COLOR = "#d32f2f"
ATTRIBUTION ="© OpenStreetMap contributors"
CACHE_MAX_AGE = 14 * 86400  # świeży kafelek z dysku nie wymaga pobierania
CACHE_MAX_BYTES = 300 * 1024 * 1024
_pruned = False


def _cache_path(key: tuple):
    z, x, y = key
    return config_dir() / "tiles" / str(z) / str(x) / f"{y}.png"


def _prune_cache() -> None:
    """Przy pierwszym użyciu usuwa najstarsze kafelki, gdy pamięć podręczna przekracza limit."""
    global _pruned
    if _pruned:
        return
    _pruned = True
    try:
        files = []
        total = 0
        for root, _dirs, names in os.walk(config_dir() / "tiles"):
            for n in names:
                fp = os.path.join(root, n)
                st = os.stat(fp)
                files.append((st.st_mtime, st.st_size, fp))
                total += st.st_size
        if total <= CACHE_MAX_BYTES:
            return
        for _mt, size, fp in sorted(files):
            os.remove(fp)
            total -= size
            if total <= CACHE_MAX_BYTES * 0.8:
                break
    except OSError:
        pass


def _world(lat: float, lon: float, zoom: int) -> tuple[float, float]:
    """Współrzędne geograficzne -> piksele „świata” przy danym powiększeniu."""
    size = TILE * (2 ** zoom)
    lat = max(min(lat, 85.0511), -85.0511)
    x = (lon + 180.0) / 360.0 * size
    s = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * size
    return x, y


def _geo(x: float, y: float, zoom: int) -> tuple[float, float]:
    size = TILE * (2 ** zoom)
    lon = x / size * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / size))))
    return lat, lon


class MapView(tk.Canvas):
    def __init__(self, parent, pal: theme.Palette):
        super().__init__(parent, background="#e5e3df", highlightthickness=0, borderwidth=0, cursor="arrow")
        self.pal = pal
        self.zoom = 3
        self.cx, self.cy = _world(20.0, 0.0, self.zoom)  # środek widoku (piksele świata)
        self.points: list[dict] = []  # lat, lon, color, lines (lista wierszy opisu)
        self.legend: list[tuple[str, str, int]] = []  # (kolor, tekst, coll_index)
        self.tiles: dict[tuple, tk.PhotoImage] = {}
        self._requested: set[tuple] = set()
        self._queue: queue.Queue = queue.Queue()
        self._pool = ThreadPoolExecutor(max_workers=4)
        self._pool.submit(_prune_cache)
        self._dead = False
        self._press: Optional[tuple[int, int]] = None
        self._moved = False
        self._selected: Optional[int] = None
        self._buttons: list[tuple[int, int, int, int, str]] = []  # x0, y0, x1, y1, rodzaj: in / out / fit
        self.temp: Optional[tuple[float, float]] = None  # wyszukane / wybrane miejsce (lat, lon)
        self.pick_mode = False  # kliknięcie mapy wybiera miejsce nowego punktu
        self.on_pick = None  # callback(lat, lon) w trybie wyboru
        self.on_filter = None  # callback po zmianie filtra kolekcji
        self.on_move = None  # callback(indeks, lat, lon) po przeciągnięciu zaznaczonego znacznika
        self.on_context = None  # callback(indeks lub None, lat, lon) po kliknięciu prawym przyciskiem
        self.on_context_close = None  # callback: zamknięcie otwartego menu kontekstowego
        self.tips: dict[str, str] = {}  # podpowiedzi przycisków (ustawiane przez aplikację w bieżącym języku)
        self._tip_job = None
        self.group_on = True  # grupowanie nakładających się znaczników
        self._groups: list[tuple[float, float, list[int]]] = []  # (x, y, indeksy) widocznych grup na ekranie
        self._grouped: set[int] = set()
        self._spread: Optional[tuple[tuple[float, float], dict[int, tuple[float, float]], int]] = None
        self._mpressed = False
        self._mmode: Optional[int] = None  # tryb „Przesuń” z menu: punkt podąża za wskaźnikiem do kliknięcia
        self._mcand = False  # wciśnięto zaznaczony znacznik: przeciągnięcie przesuwa punkt, a nie mapę
        self._mdrag: Optional[int] = None  # indeks przeciąganego punktu
        self._mdrag_pos: Optional[tuple[float, float]] = None
        self._moff = (0, 0)  # odstęp wskaźnika od środka znacznika w chwili chwycenia
        self.hidden: set[int] = set()  # ukryte kolekcje (coll_index) – filtr w legendzie
        self.legend_title = ""
        self._legend_box: Optional[tuple[float, float, float, float]] = None
        self._popup_box: Optional[tuple[float, float, float, float]] = None
        self._cursor = "arrow"
        self._ptr: Optional[tuple[int, int]] = None
        self._drag_active = False
        # mniejsza ikona oka w legendzie
        self._eye_font = tkfont.Font(font=theme.F["icon"] if theme.ICON_FAMILY else theme.F["small"])
        self._eye_font.configure(size=int(self._eye_font.cget("size") * 0.78) or -10)
        self._small_bold = tkfont.Font(font=theme.F["small"])
        self._small_bold.configure(weight="bold")
        self.legend_collapsed = False
        self._legend_head: Optional[tuple[float, float, float, float]] = None
        self._legend_hits: list[tuple[float, float, float, float, int]] = []
        self._hov_targets: dict = {}  # klucz -> (x0, y0, x1, y1, promień, element nad którym leży podświetlenie)
        self._hovkey = None  # element interfejsu pod wskaźnikiem (przycisk, nagłówek legendy, wiersz legendy)
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<ButtonPress-3>", self._on_context)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda e: (self._set_cursor("arrow"), self._set_hover(None)))
        self.bind("<Double-Button-1>", self._on_double)
        self.bind("<Triple-Button-1>", self._on_press)
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Button-4>", lambda e: self._zoom_at(1, e.x, e.y))
        self.bind("<Button-5>", lambda e: self._zoom_at(-1, e.x, e.y))
        self.bind("<Destroy>", self._on_destroy)
        self.after(100, self._pump)

    # ---- dane -----------------------------------------------------------
    def _ll(self, i: int) -> tuple[float, float]:
        if i == self._mdrag and self._mdrag_pos is not None:
            return self._mdrag_pos
        pt = self.points[i]
        return pt["lat"], pt["lon"]

    def _pos(self, i: int) -> tuple[float, float]:
        """Położenie punktu na ekranie; punkty rozsuniętej grupy leżą na okręgu wokół jej środka."""
        if self._spread is not None and i in self._spread[1] and i != self._mdrag:
            cx, cy = self._screen(*self._spread[0])
            dx, dy = self._spread[1][i]
            return cx + dx, cy + dy
        return self._screen(*self._ll(i))

    def _make_groups(self, w: int, h: int) -> None:
        """Łączy znaczniki, które na ekranie zachodzą na siebie (zaznaczony i przesuwany zostają osobno)."""
        self._groups, self._grouped = [], set()
        if not self.group_on:
            return
        r2 = px(24) ** 2
        clusters: list[list] = []
        for i, pt in enumerate(self.points):
            if pt["coll_index"] in self.hidden or i == self._selected or i == self._mdrag:
                continue
            if self._spread is not None and i in self._spread[1]:
                continue
            sx, sy = self._screen(*self._ll(i))
            if not (-40 < sx < w + 40 and -40 < sy < h + 40):
                continue
            for c in clusters:
                if (c[0] - sx) ** 2 + (c[1] - sy) ** 2 <= r2:
                    c[2].append(i)
                    n = len(c[2])
                    c[0] += (sx - c[0]) / n
                    c[1] += (sy - c[1]) / n
                    break
            else:
                clusters.append([sx, sy, [i]])
        self._groups = [(c[0], c[1], c[2]) for c in clusters if len(c[2]) > 1]
        self._grouped = {i for g in self._groups for i in g[2]}

    def _group_at(self, x: float, y: float):
        for g in self._groups:
            if (g[0] - x) ** 2 + (g[1] - y) ** 2 <= px(17) ** 2:
                return g
        return None

    def _open_group(self, g) -> None:
        """Kliknięcie grupy: przybliża mapę tak, by punkty się rozdzieliły; punkty w tym samym miejscu rozsuwa wachlarzem."""
        idx = g[2]
        lats = [self.points[i]["lat"] for i in idx]
        lons = [self.points[i]["lon"] for i in idx]
        w, h = max(self.winfo_width(), 200), max(self.winfo_height(), 200)
        xa, ya = _world(max(lats), min(lons), MAX_ZOOM)
        xb, yb = _world(min(lats), max(lons), MAX_ZOOM)
        if max(abs(xb - xa), abs(yb - ya)) < px(24):  # praktycznie to samo miejsce – zbliżenie nic nie da
            center = (sum(lats) / len(idx), sum(lons) / len(idx))
            n = len(idx)
            rad = px(26) + px(3) * n
            offs = {i: (rad * math.cos(-math.pi / 2 + 2 * math.pi * k / n), rad * math.sin(-math.pi / 2 + 2 * math.pi * k / n))
                    for k, i in enumerate(idx)}
            self._spread = (center, offs, self.zoom)
            self.redraw()
            return
        target = min(self.zoom + 1, MAX_ZOOM)
        for z in range(MAX_ZOOM, self.zoom, -1):
            xa, ya = _world(max(lats), min(lons), z)
            xb, yb = _world(min(lats), max(lons), z)
            if abs(xb - xa) <= w - px(140) and abs(yb - ya) <= h - px(140):
                target = z
                break
        self.zoom = target
        xa, ya = _world(max(lats), min(lons), target)
        xb, yb = _world(min(lats), max(lons), target)
        self.cx, self.cy = (xa + xb) / 2, (ya + yb) / 2
        self.redraw()

    def cancel_drag(self) -> bool:
        """Przerywa przesuwanie znacznika (Esc); True, gdy coś przerwano."""
        if self._mdrag is None:
            return False
        self._mdrag = self._mdrag_pos = self._mmode = None
        self._mcand = False
        self._drag_active = False
        self.redraw()
        self._refresh_cursor()
        return True

    @property
    def moving(self) -> bool:
        return self._mmode is not None

    def start_move(self, index: int) -> None:
        """Tryb „Przesuń”: znacznik podąża za wskaźnikiem, a kliknięcie ustawia go w nowym miejscu (Esc anuluje)."""
        self._selected = index
        self._mmode = self._mdrag = index
        pt = self.points[index]
        self._mdrag_pos = (pt["lat"], pt["lon"])  # punkt zostaje na miejscu; rusza dopiero za wskaźnikiem
        self._moff = None
        self._mpressed = False
        self._press, self._moved = None, False  # stare naciśnięcie nie może wpływać na nowe przesuwanie
        self.redraw()
        # wskaźnik myszy staje na punkcie, więc przesuwanie zaczyna się od jego bieżącego położenia
        sx, sy = self._screen(*self._mdrag_pos)
        sx = int(max(1, min(sx, self.winfo_width() - 2)))
        sy = int(max(1, min(sy, self.winfo_height() - 2)))
        try:
            self.event_generate("<Motion>", warp=True, x=sx, y=sy)
        except tk.TclError:
            pass
        self._refresh_cursor()

    def _move_pos(self, e) -> tuple[float, float]:
        """Położenie przesuwanego punktu przy wskaźniku: zachowuje odstęp, w jakim wskaźnik znalazł się nad mapą."""
        if self._moff is None and self._mdrag_pos is not None:
            sx, sy = self._screen(*self._mdrag_pos)
            self._moff = (sx - e.x, sy - e.y)
        off = self._moff or (0, 0)
        return self.latlon_at(e.x + off[0], e.y + off[1])

    def _on_context(self, e) -> None:
        """Prawy przycisk: menu punktu (na znaczniku) albo menu miejsca na mapie; w trybach wyboru i przesuwania – nic."""
        if self.on_context_close is not None:
            self.on_context_close()  # nowe menu zastępuje poprzednie
        if (self.on_context is None or self.pick_mode or self._mmode is not None or self._hit_button(e.x, e.y)
                or self._inside(self._legend_box, e.x, e.y)
                or (self._selected is not None and self._inside(self._popup_box, e.x, e.y))):
            return
        if self._group_at(e.x, e.y) is not None:
            return
        hit = self._marker_at(e.x, e.y)
        if hit is not None:
            self._selected = hit
            self.redraw()
        lat, lon = self.latlon_at(e.x, e.y)
        self.on_context(hit, lat, lon, e.x, e.y)

    def set_points(self, points: list[dict], legend: list[tuple[str, str, int]], refit: bool = True) -> None:
        """``legend``: (kolor, tekst, coll_index) – klikalne pozycje filtrujące po kolekcji."""
        self.points, self.legend, self._selected = points, legend, None
        self._spread = None
        if refit:
            self.fit()
        else:
            self.redraw()

    def fit(self) -> None:
        """Dobiera środek i powiększenie tak, aby wszystkie punkty widocznych kolekcji były w kadrze."""
        pts = [p for p in self.points if p["coll_index"] not in self.hidden] or self.points
        if not pts:
            return
        w, h = max(self.winfo_width(), 200), max(self.winfo_height(), 200)
        lats = [p["lat"] for p in pts]
        lons = [p["lon"] for p in pts]
        lat0, lat1, lon0, lon1 = min(lats), max(lats), min(lons), max(lons)
        zoom = 15 if (lat0 == lat1 and lon0 == lon1) else MIN_ZOOM
        if zoom != 15:
            for z in range(MAX_ZOOM, MIN_ZOOM - 1, -1):
                xa, ya = _world(lat1, lon0, z)
                xb, yb = _world(lat0, lon1, z)
                if abs(xb - xa) <= w - px(120) and abs(yb - ya) <= h - px(120):
                    zoom = z
                    break
        self.zoom = zoom
        xa, ya = _world(lat1, lon0, zoom)
        xb, yb = _world(lat0, lon1, zoom)
        self.cx, self.cy = (xa + xb) / 2, (ya + yb) / 2
        self.redraw()

    # ---- kafelki --------------------------------------------------------
    def _fetch(self, key: tuple) -> None:
        z, x, y = key
        path = _cache_path(key)
        stale = None
        try:  # kafelek z dysku: świeży od razu, przeterminowany tylko gdy nie uda się pobrać nowego
            data = path.read_bytes()
            if data and time.time() - path.stat().st_mtime < CACHE_MAX_AGE:
                self._queue.put((key, data))
                return
            stale = data or None
        except OSError:
            pass
        try:
            req = urllib.request.Request(TILE_URL.format(z=z, x=x, y=y), headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=12) as r:
                data = r.read()
            self._queue.put((key, data))
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(data)
                os.replace(tmp, path)
            except OSError:
                pass
        except Exception:  # noqa: BLE001 - brak sieci / blokada: stary kafelek albo pusty
            self._queue.put((key, stale))

    def _pump(self) -> None:
        if self._dead:
            return
        changed = False
        try:
            while True:
                key, data = self._queue.get_nowait()
                if data:
                    try:
                        self.tiles[key] = tk.PhotoImage(data=base64.b64encode(data))
                        changed = True
                    except tk.TclError:
                        pass
        except queue.Empty:
            pass
        if changed:
            self.redraw()
        self.after(80, self._pump)

    def _on_destroy(self, e) -> None:
        if e.widget is self:
            self._dead = True
            self._pool.shutdown(wait=False, cancel_futures=True)

    # ---- rysowanie ------------------------------------------------------
    def _screen(self, lat: float, lon: float) -> tuple[float, float]:
        wx, wy = _world(lat, lon, self.zoom)
        return wx - self.cx + self.winfo_width() / 2, wy - self.cy + self.winfo_height() / 2

    def redraw(self) -> None:
        if self._dead:
            return
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10 or h < 10:
            return
        n = 2 ** self.zoom
        x0, y0 = self.cx - w / 2, self.cy - h / 2
        if len(self.tiles) > 350:  # prosta kontrola pamięci
            self.tiles = {k: v for k, v in self.tiles.items() if k[0] == self.zoom}
            self._requested = {k for k in self._requested if k in self.tiles}
        for ty in range(max(int(y0 // TILE), 0), min(int((y0 + h) // TILE), n - 1) + 1):
            for tx in range(int(x0 // TILE), int((x0 + w) // TILE) + 1):
                key = (self.zoom, tx % n, ty)
                sx, sy = tx * TILE - x0, ty * TILE - y0
                img = self.tiles.get(key)
                if img is not None:
                    self.create_image(sx, sy, anchor="nw", image=img)
                else:
                    self.create_rectangle(sx, sy, sx + TILE, sy + TILE, fill="#e5e3df", outline="#d6d3cc")
                    if key not in self._requested:
                        self._requested.add(key)
                        self._pool.submit(self._fetch, key)
        if self._spread is not None and self._spread[2] != self.zoom:
            self._spread = None  # rozsunięcie dotyczy tylko bieżącego powiększenia
        self._make_groups(w, h)
        if self._spread is not None:
            cx, cy = self._screen(*self._spread[0])
            for dx, dy in self._spread[1].values():
                self.create_line(cx, cy, cx + dx, cy + dy, fill="#6b6b6b", width=1)
            self.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill="#6b6b6b", outline="")
        for i, pt in enumerate(self.points):
            if pt["coll_index"] in self.hidden or i in self._grouped:
                continue
            sx, sy = self._pos(i)
            if -20 < sx < w + 20 and -20 < sy < h + 20:
                if "type_id" in pt:
                    img = typeicons.marker_image(pt["color"], px(32 if i == self._selected else 26), pt["type_id"])
                else:
                    img = marker_image(pt["color"], i == self._selected)
                self.create_image(sx, sy, image=img)
        for gx, gy, idx in self._groups:
            r = px(15)
            self.create_oval(gx - r - 1, gy - r - 1, gx + r + 1, gy + r + 1, fill="#6b6b6b", outline="")
            self.create_oval(gx - r, gy - r, gx + r, gy + r, fill=self.pal.accent, outline="#ffffff", width=px(2))
            self.create_text(gx, gy, text=str(len(idx)), fill=self.pal.accent_fg, font=theme.F["bold"])
        if self.temp is not None:
            sx, sy = self._screen(*self.temp)
            if -20 < sx < w + 20 and -20 < sy < h + 20:
                self.create_image(sx, sy, image=marker_image(TEMP_COLOR, True))
        if self._selected is not None and self._mdrag is None:
            self._draw_popup(self.points[self._selected])
        self._draw_ui(w, h)

    def _draw_popup(self, pt: dict) -> None:
        """Dymek punktu: ciemniejsze tło z nazwą i jaśniejsza sekcja z opisem (jak tło i karty w aplikacji);
        etykiety są przygaszone, a wartości pogrubione."""
        p = self.pal
        sx, sy = self._pos(self._selected) if self._selected is not None else self._screen(pt["lat"], pt["lon"])
        title, *rest = pt["lines"]
        side, gap = px(14), px(3)
        small = theme.F["small"]
        t1 = self.create_text(0, 0, text=title, anchor="nw", font=theme.F["bold"], fill=p.fg, width=px(420))
        b1 = self.bbox(t1)
        tw, th = b1[2] - b1[0], b1[3] - b1[1]
        rows = []  # (etykieta, wartość, szerokość etykiety, wysokość wiersza)
        body_w = 0
        for line in rest:
            label, sep, value = line.partition(": ")
            if not sep:
                label, value = "", line
            lab_text = (label + ": ") if label else ""
            li = self.create_text(0, 0, text=lab_text, anchor="nw", font=small, fill=p.muted)
            vi = self.create_text(0, 0, text=value, anchor="nw", font=self._small_bold, fill=p.fg, width=px(380))
            lw = small.measure(lab_text)
            vb = self.bbox(vi)
            rows.append((li, vi, lw, max(small.metrics("linespace"), vb[3] - vb[1])))
            body_w = max(body_w, lw + vb[2] - vb[0])
        bw = max(tw, body_w) + 2 * side
        head_h = px(12) + th + px(12)
        inner_h = sum(r[3] for r in rows) + gap * max(len(rows) - 1, 0)
        body_h = (px(8) + inner_h + px(8)) if rows else 0
        bh = head_h + (body_h + px(8) if rows else 0)
        w, h = self.winfo_width(), self.winfo_height()
        x = min(max(sx - bw / 2, px(6)), w - bw - px(6))
        y = sy - px(18) - bh
        if y < px(6):
            y = sy + px(18)
        self._popup_box = (x, y, x + bw, y + bh)
        draw_round(self, int(x), int(y), int(x + bw), int(y + bh), px(8), p.bg, p.flyout_border, tag="pbg")
        self.coords(t1, x + side, y + px(12))
        if rows:
            cx0, cy0 = int(x + px(6)), int(y + head_h)
            draw_round(self, cx0, cy0, int(x + bw - px(6)), cy0 + body_h, px(6), p.card, tag="pcard")
            yy = cy0 + px(8)
            for li, vi, lw, lh in rows:
                self.coords(li, x + side, yy)
                self.coords(vi, x + side + lw, yy)
                yy += lh + gap
        self.tag_lower("pbg", t1)
        if rows:
            self.tag_lower("pcard", t1)

    def _draw_ui(self, w: int, h: int) -> None:
        p = self.pal
        icons = bool(theme.ICON_FAMILY)
        ifont = theme.F["icon"] if icons else theme.F["small"]
        self._buttons = []
        self._hov_targets = {}
        self._tip_job = None
        s = px(32)
        fit_glyph = "\ue81d" if icons else "\u2316"  # lokalizacja / celownik
        for k, (label, kind) in enumerate((("+", "in"), ("−", "out"), (fit_glyph, "fit"))):
            x0, y0 = px(10), px(10) + k * (s + px(4))
            draw_round(self, x0, y0, x0 + s, y0 + s, px(4), p.bg, p.flyout_border, tag="zbg")  # kolor jak legenda
            glyph = self.create_text(x0 + s / 2, y0 + s / 2, text=label, fill=p.fg,
                                     font=ifont if kind == "fit" else theme.F["bold"])
            self._buttons.append((x0, y0, x0 + s, y0 + s, kind))
            self._hov_targets[("btn", kind)] = (x0, y0, x0 + s, y0 + s, px(4), glyph)
        self._legend_hits = []
        self._legend_head = None
        self._legend_box = None
        if self.legend:
            # legenda = filtr: oko przy kolekcji (lub kliknięcie wiersza) ukrywa / pokazuje jej punkty
            side, row, bs, eye_w = px(14), px(24), px(22), px(18)
            head = self.create_text(0, 0, text=self.legend_title, anchor="w", font=theme.F["bold"], fill=p.fg)
            texts = []
            for _color, label, ci in ([] if self.legend_collapsed else self.legend):
                texts.append(self.create_text(0, 0, text=label, anchor="w", font=theme.F["small"],
                                              fill=p.muted if ci in self.hidden else p.fg))
            hw = self.bbox(head)[2] - self.bbox(head)[0]
            rw = max([self.bbox(t)[2] - self.bbox(t)[0] for t in texts], default=0) + px(18)
            bw = max(hw + px(14) + bs, rw + px(10) + eye_w) + 2 * side
            head_h = px(10) + row + px(8)
            card_pad = px(6)
            body_h = (row * len(texts) + 2 * card_pad) if texts else 0
            bh = head_h + (body_h + px(8) if texts else px(4))
            x, y = px(10), h - bh - px(10)
            self._legend_box = (x, y, x + bw, y + bh)
            draw_round(self, x, y, x + bw, y + bh, px(8), p.bg, p.flyout_border, tag="lbg")
            self.tag_lower("lbg", head)
            hy = y + px(10) + row / 2
            self.coords(head, x + side, hy)
            self._legend_head = (x, y, x + bw, y + head_h)
            # przycisk zwijania / rozwijania – jak minimalizacja i maksymalizacja okna
            bx, by = x + bw - side - bs, int(hy - bs / 2)
            draw_round(self, bx, by, bx + bs, by + bs, px(4), p.ctrl, p.ctrl_border, tag="lbtn")
            draw_chevron(self, bx + bs / 2, by + bs / 2, self.legend_collapsed, p.fg, tag="lchev")  # V / ^
            self._hov_targets[("head",)] = (bx, by, bx + bs, by + bs, px(4), "lchev")
            if texts:
                cx0, cy0 = x + px(6), y + head_h
                draw_round(self, cx0, cy0, x + bw - px(6), cy0 + body_h, px(6), p.card, tag="lcard")
                self.tag_lower("lcard", head)
                self.tag_lower("lbg", "lcard")
            for i, ((color, _, ci), t) in enumerate(zip(self.legend, texts)):
                cy = y + head_h + card_pad + row * i + row / 2
                off = ci in self.hidden
                self.create_image(x + side + px(7), cy, image=marker_image("#b8b8b8" if off else color, False, True))
                self.coords(t, x + side + px(18), cy)
                # oko po prawej (mniejsze): widoczna / ukryta kolekcja
                eye = ("" if off else "") if icons else ("○" if off else "◉")
                eye_id = self.create_text(x + bw - side - eye_w / 2, cy, text=eye, fill=p.muted if off else p.fg,
                                          font=self._eye_font)
                eh = px(11)
                self._hov_targets[("row", ci)] = (x + bw - side - eye_w / 2 - eh, cy - eh,
                                                  x + bw - side - eye_w / 2 + eh, cy + eh, px(4), eye_id)
                self._legend_hits.append((x + px(6), cy - row / 2, x + bw - px(6), cy + row / 2, ci))
        a = self.create_text(w - px(6), h - px(4), text=ATTRIBUTION, anchor="se", font=theme.F["small"], fill="#333333")
        bb = self.bbox(a)
        bg = self.create_rectangle(bb[0] - 3, bb[1] - 1, bb[2] + 3, bb[3] + 1, fill="#f4f4f4",
                                   outline="")
        self.tag_lower(bg, a)
        self._apply_hover()

    # ---- wyróżnienie po najechaniu ----------------------------------------
    def _hover_key_at(self, x: float, y: float):
        kind = self._hit_button(x, y)
        if kind:
            return ("btn", kind)
        if self._inside(self._legend_head, x, y):
            return ("head",)
        for x0, y0, x1, y1, ci in self._legend_hits:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return ("row", ci)
        return None

    def _apply_hover(self) -> None:
        """Rysuje podświetlenie pod ikoną najechanego elementu (bez przerysowywania całej mapy)."""
        self.delete("hov")
        target = self._hov_targets.get(self._hovkey) if self._hovkey else None
        if target is None:
            return
        x0, y0, x1, y1, r, anchor = target
        p = self.pal
        draw_round(self, int(x0), int(y0), int(x1), int(y1), r, p.ctrl_hover, p.ctrl_border, tag="hov")
        self.tag_lower("hov", anchor)

    def _set_hover(self, key) -> None:
        if key != self._hovkey:
            self._hovkey = key
            self._apply_hover()
            self._tip_hide()
            if key is not None and self.tips:
                self._tip_job = self.after(450, lambda k=key: self._tip_show(k))

    def _tip_hide(self) -> None:
        if self._tip_job is not None:
            try:
                self.after_cancel(self._tip_job)
            except tk.TclError:
                pass
            self._tip_job = None
        self.delete("tip")

    def _tip_text(self, key) -> str:
        if key[0] == "btn":
            return self.tips.get(key[1], "")
        if key[0] == "head":
            return self.tips.get("expand" if self.legend_collapsed else "collapse", "")
        if key[0] == "row":
            return self.tips.get("show" if key[1] in self.hidden else "hide", "")
        return ""

    def _tip_show(self, key) -> None:
        """Podpowiedź narysowana na płótnie obok najechanego przycisku (po prawej stronie, w obrębie mapy)."""
        self._tip_job = None
        if key != self._hovkey or self._drag_active:
            return
        text, target = self._tip_text(key), self._hov_targets.get(key)
        if not text or target is None:
            return
        p = self.pal
        cy = (target[1] + target[3]) / 2
        left = self._legend_box[2] if key[0] != "btn" and self._legend_box else target[2]
        tid = self.create_text(left + px(16), cy, text=text, anchor="w", font=theme.F["small"], fill=p.fg, tags="tip")
        x0, y0, x1, y1 = self.bbox(tid)
        shift = min(0, self.winfo_width() - px(6) - (x1 + px(8)))
        if shift:
            self.move(tid, shift, 0)
            x0, y0, x1, y1 = self.bbox(tid)
        box = self.create_rectangle(x0 - px(8), y0 - px(4), x1 + px(8), y1 + px(4), fill=p.flyout,
                                    outline=p.flyout_border, tags="tip")
        self.tag_lower(box, tid)

    # ---- kursor zależny od akcji ----------------------------------------
    def _set_cursor(self, name: str) -> None:
        if name != self._cursor:
            self._cursor = name
            self.configure(cursor=name)

    @staticmethod
    def _inside(box, x, y) -> bool:
        return box is not None and box[0] <= x <= box[2] and box[1] <= y <= box[3]

    def _hover_cursor(self, x: float, y: float) -> str:
        """Rączka nad przyciskami, legendą i znacznikami; celownik przy wyborze miejsca; reszta – strzałka."""
        if self._mmode is not None:
            return "crosshair"
        if self._hit_button(x, y) or self._inside(self._legend_head, x, y):
            return "hand2"
        if any(self._inside(hit[:4], x, y) for hit in self._legend_hits):
            return "hand2"
        if self._inside(self._legend_box, x, y) or (self._selected is not None and self._inside(self._popup_box, x, y)):
            return "arrow"
        if self.pick_mode:
            return "crosshair"
        if self._group_at(x, y) is not None:
            return "hand2"
        hit = self._marker_at(int(x), int(y))
        if hit is not None and hit == self._selected and self.on_move is not None:
            return "fleur"  # zaznaczony znacznik można przeciągnąć
        return "hand2" if hit is not None else "arrow"

    def _on_motion(self, e) -> None:
        self._ptr = (e.x, e.y)
        if self._mmode is not None:
            self._mdrag_pos = self._move_pos(e)
            self.redraw()
        if not self._drag_active:
            self._set_cursor(self._hover_cursor(e.x, e.y))
            self._set_hover(self._hover_key_at(e.x, e.y))
        else:
            self._set_hover(None)

    def _refresh_cursor(self) -> None:
        if self._ptr is not None and not self._drag_active:
            self._set_cursor(self._hover_cursor(*self._ptr))

    # ---- sterowanie -----------------------------------------------------
    def _zoom_at(self, delta: int, ex: float, ey: float) -> None:
        z = self.zoom + delta
        if not MIN_ZOOM <= z <= MAX_ZOOM:
            return
        w, h = self.winfo_width(), self.winfo_height()
        lat, lon = _geo(self.cx - w / 2 + ex, self.cy - h / 2 + ey, self.zoom)
        self.zoom = z
        wx, wy = _world(lat, lon, z)
        self.cx, self.cy = wx - (ex - w / 2), wy - (ey - h / 2)
        self.redraw()

    def _on_wheel(self, e) -> str:
        self._zoom_at(1 if e.delta > 0 else -1, e.x, e.y)
        return "break"

    def _on_double(self, e) -> None:
        self._on_press(e)  # Tk dostarcza szybkie drugie i trzecie kliknięcie wyłącznie jako Double/Triple
        if not self._hit_button(e.x, e.y) and self._marker_at(e.x, e.y) is None:
            self._zoom_at(1, e.x, e.y)

    def _hit_button(self, x: int, y: int) -> Optional[str]:
        for x0, y0, x1, y1, kind in self._buttons:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return kind
        return None

    def _marker_at(self, x: int, y: int) -> Optional[int]:
        best, dist = None, px(14) ** 2
        for i, pt in enumerate(self.points):
            if pt["coll_index"] in self.hidden or i in self._grouped:
                continue
            sx, sy = self._pos(i)
            d = (sx - x) ** 2 + (sy - y) ** 2
            if d <= dist:
                best, dist = i, d
        return best

    def _on_press(self, e) -> None:
        self._press, self._moved = (e.x, e.y), False
        self._mpressed = self._mmode is not None  # w trybie „Przesuń” liczy się tylko kliknięcie wykonane na mapie
        # zaznaczony znacznik można przesunąć (tylko zaznaczony – zwykłe przeciąganie przesuwa mapę)
        self._mcand = False
        sel = self._selected
        if (sel is not None and self.on_move is not None and not self.pick_mode and self._mmode is None and not self._hit_button(e.x, e.y)
                and not self._inside(self._legend_box, e.x, e.y) and self._marker_at(e.x, e.y) == sel):
            sx, sy = self._pos(sel)
            self._moff = (sx - e.x, sy - e.y)
            self._mcand = True

    def _on_drag(self, e) -> None:
        if self._press is None:
            return
        dx, dy = e.x - self._press[0], e.y - self._press[1]
        if not self._moved and abs(dx) + abs(dy) < 4:
            return
        self._moved = True
        self._drag_active = True
        self._set_cursor("fleur")
        if self._mmode is not None:
            self._mdrag_pos = self._move_pos(e)  # po przesunięciu mapy punkt dalej podąża za wskaźnikiem
        if self._mcand:
            self._mdrag = self._selected
            self._mdrag_pos = self.latlon_at(e.x + self._moff[0], e.y + self._moff[1])
            self.redraw()
            return
        self.cx -= dx
        self.cy -= dy
        n = TILE * 2 ** self.zoom
        self.cy = max(0, min(self.cy, n))
        self._press = (e.x, e.y)
        self.redraw()

    def _on_release(self, e) -> None:
        self._drag_active = False
        self._ptr = (e.x, e.y)
        self._press = None  # bez naciśnięcia na mapie ruch z wciśniętym przyciskiem nie może przesuwać widoku
        if self._mmode is not None:
            if self._moved:
                self._mdrag_pos = self._move_pos(e)
                self.redraw()
                self._refresh_cursor()
                return
            if (self._mpressed and not self._hit_button(e.x, e.y)
                    and not self._inside(self._legend_box, e.x, e.y)):
                i, pos = self._mmode, self._move_pos(e)
                self._mmode = self._mdrag = self._mdrag_pos = None
                if self.on_move is not None:
                    self.on_move(i, pos[0], pos[1])
                self.redraw()
                self._refresh_cursor()
                return
            self._refresh_cursor()
            return  # puszczenie przycisku bez wcześniejszego naciśnięcia na mapie (np. po kliknięciu pozycji menu)
        if self._mdrag is not None:
            i, pos = self._mdrag, self._mdrag_pos
            self._mdrag = self._mdrag_pos = None
            self._mcand = False
            if pos is not None and self.on_move is not None:
                self.on_move(i, pos[0], pos[1])
            self.redraw()
            self._refresh_cursor()
            return
        if self._moved:
            self._refresh_cursor()
            return
        kind = self._hit_button(e.x, e.y)
        if kind == "fit":
            self.fit()
            return
        if kind:
            self._zoom_at(1 if kind == "in" else -1, self.winfo_width() / 2, self.winfo_height() / 2)
            return
        if self._legend_head is not None:
            x0, y0, x1, y1 = self._legend_head
            if x0 <= e.x <= x1 and y0 <= e.y <= y1:
                self.legend_collapsed = not self.legend_collapsed
                self.redraw()
                return
        for x0, y0, x1, y1, ci in self._legend_hits:
            if x0 <= e.x <= x1 and y0 <= e.y <= y1:
                self.hidden.symmetric_difference_update({ci})
                if self._selected is not None and self.points[self._selected]["coll_index"] in self.hidden:
                    self._selected = None
                self.redraw()
                if self.on_filter is not None:
                    self.on_filter()
                return
        if self.pick_mode and self.on_pick is not None:
            lat, lon = self.latlon_at(e.x, e.y)
            self.on_pick(lat, lon)
            return
        grp = self._group_at(e.x, e.y)
        if grp is not None:
            self._selected = None
            self._open_group(grp)
            self._refresh_cursor()
            return
        hit = self._marker_at(e.x, e.y)
        if self._spread is not None and hit not in self._spread[1]:
            self._spread = None  # kliknięcie poza rozsuniętą grupą zwija ją
        if hit is None:
            self.temp = None  # kliknięcie w puste miejsce usuwa znacznik wyszukanego miejsca
        self._selected = None if hit == self._selected else hit
        self.redraw()
        self._refresh_cursor()

    # ---- wyszukiwanie i wybór miejsca -------------------------------------
    def latlon_at(self, x: float, y: float) -> tuple[float, float]:
        w, h = self.winfo_width(), self.winfo_height()
        lat, lon = _geo(self.cx - w / 2 + x, self.cy - h / 2 + y, self.zoom)
        return lat, ((lon + 180.0) % 360.0) - 180.0

    def center_on(self, lat: float, lon: float, zoom: Optional[int] = None) -> None:
        if zoom is not None:
            self.zoom = max(MIN_ZOOM, min(MAX_ZOOM, zoom))
        self.cx, self.cy = _world(lat, lon, self.zoom)
        self.redraw()

    def select_point(self, index: Optional[int]) -> None:
        self._selected = index
        if index is not None:
            if self.points[index]["coll_index"] in self.hidden:  # wybrany punkt ma być widoczny
                self.hidden.discard(self.points[index]["coll_index"])
                if self.on_filter is not None:
                    self.on_filter()
            self.center_on(self.points[index]["lat"], self.points[index]["lon"], max(self.zoom, 15))
        else:
            self.redraw()

    def set_temp(self, lat: float, lon: float, center: bool = False) -> None:
        """Tymczasowy znacznik (wyszukane / wybrane miejsce, w którym można dodać punkt)."""
        self.temp = (lat, lon)
        if center:
            self.center_on(lat, lon, max(self.zoom, 16))
        else:
            self.redraw()

    def set_pick_mode(self, on: bool) -> None:
        self.pick_mode = on
        self._refresh_cursor()
