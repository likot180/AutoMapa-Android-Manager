"""Wbudowana mapa (kafelki OpenStreetMap) jako widżet Tkintera – bez dodatkowych zależności.

Kafelki są pobierane w tle (urllib), a obrazy PNG wczytuje sam Tk. Obsługa: przeciąganie, kółko myszy
i podwójne kliknięcie (powiększanie), przyciski +/−, kliknięcie znacznika pokazuje jego opis."""
from __future__ import annotations

import base64
import math
import queue
import tkinter as tk
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from . import theme
from .widgets import _circle, px, render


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
USER_AGENT = "AutoMapaAndroidManager/1.1 (desktop favorites viewer)"
ATTRIBUTION = "© OpenStreetMap contributors"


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
        super().__init__(parent, background="#e5e3df", highlightthickness=0, borderwidth=0, cursor="fleur")
        self.pal = pal
        self.zoom = 3
        self.cx, self.cy = _world(20.0, 0.0, self.zoom)  # środek widoku (piksele świata)
        self.points: list[dict] = []  # lat, lon, color, lines (lista wierszy opisu)
        self.legend: list[tuple[str, str]] = []  # (kolor, tekst)
        self.tiles: dict[tuple, tk.PhotoImage] = {}
        self._requested: set[tuple] = set()
        self._queue: queue.Queue = queue.Queue()
        self._pool = ThreadPoolExecutor(max_workers=4)
        self._dead = False
        self._press: Optional[tuple[int, int]] = None
        self._moved = False
        self._selected: Optional[int] = None
        self._buttons: list[tuple[int, int, int, int, int]] = []  # x0, y0, x1, y1, zmiana powiększenia
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Double-Button-1>", self._on_double)
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Button-4>", lambda e: self._zoom_at(1, e.x, e.y))
        self.bind("<Button-5>", lambda e: self._zoom_at(-1, e.x, e.y))
        self.bind("<Destroy>", self._on_destroy)
        self.after(100, self._pump)

    # ---- dane -----------------------------------------------------------
    def set_points(self, points: list[dict], legend: list[tuple[str, str]]) -> None:
        self.points, self.legend, self._selected = points, legend, None
        self.fit()

    def fit(self) -> None:
        """Dobiera środek i powiększenie tak, aby wszystkie punkty były widoczne."""
        if not self.points:
            return
        w, h = max(self.winfo_width(), 200), max(self.winfo_height(), 200)
        lats = [p["lat"] for p in self.points]
        lons = [p["lon"] for p in self.points]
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
        try:
            req = urllib.request.Request(TILE_URL.format(z=z, x=x, y=y), headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=12) as r:
                self._queue.put((key, r.read()))
        except Exception:  # noqa: BLE001 - brak sieci / blokada: kafelek zostaje pusty
            self._queue.put((key, None))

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
        for i, pt in enumerate(self.points):
            sx, sy = self._screen(pt["lat"], pt["lon"])
            if -20 < sx < w + 20 and -20 < sy < h + 20:
                self.create_image(sx, sy, image=marker_image(pt["color"], i == self._selected))
        if self._selected is not None:
            self._draw_popup(self.points[self._selected])
        self._draw_ui(w, h)

    def _draw_popup(self, pt: dict) -> None:
        p = self.pal
        sx, sy = self._screen(pt["lat"], pt["lon"])
        title, *rest = pt["lines"]
        pad = px(8)
        t1 = self.create_text(0, 0, text=title, anchor="nw", font=theme.F["bold"], fill=p.fg, width=px(300))
        t2 = self.create_text(0, 0, text="\n".join(rest), anchor="nw", font=theme.F["small"], fill=p.muted,
                              width=px(300))
        b1, b2 = self.bbox(t1), self.bbox(t2)
        bw = max(b1[2] - b1[0], b2[2] - b2[0] if rest else 0) + 2 * pad
        bh = (b1[3] - b1[1]) + ((b2[3] - b2[1]) + px(4) if rest else 0) + 2 * pad
        w, h = self.winfo_width(), self.winfo_height()
        x = min(max(sx - bw / 2, px(6)), w - bw - px(6))
        y = sy - px(16) - bh
        if y < px(6):
            y = sy + px(16)
        box = self.create_rectangle(x, y, x + bw, y + bh, fill=p.flyout, outline=p.flyout_border)
        self.coords(t1, x + pad, y + pad)
        self.coords(t2, x + pad, y + pad + (b1[3] - b1[1]) + px(4))
        self.tag_lower(box, t1)

    def _draw_ui(self, w: int, h: int) -> None:
        p = self.pal
        self._buttons = []
        s = px(32)
        for k, (label, delta) in enumerate((("+", 1), ("−", -1))):
            x0, y0 = px(10), px(10) + k * (s + px(4))
            self.create_rectangle(x0, y0, x0 + s, y0 + s, fill=p.flyout, outline=p.flyout_border)
            self.create_text(x0 + s / 2, y0 + s / 2, text=label, fill=p.fg, font=theme.F["bold"])
            self._buttons.append((x0, y0, x0 + s, y0 + s, delta))
        if self.legend:
            pad, row = px(8), px(20)
            texts = [self.create_text(0, 0, text=t, anchor="w", font=theme.F["small"], fill=p.fg)
                     for _, t in self.legend]
            tw = max(self.bbox(t)[2] - self.bbox(t)[0] for t in texts)
            bw, bh = tw + px(30) + 2 * pad, row * len(texts) + 2 * pad
            x, y = px(10), h - bh - px(10)
            box = self.create_rectangle(x, y, x + bw, y + bh, fill=p.flyout, outline=p.flyout_border)
            self.tag_lower(box, texts[0])
            for i, ((color, _), t) in enumerate(zip(self.legend, texts)):
                cy = y + pad + row * i + row / 2
                self.create_image(x + pad + px(7), cy, image=marker_image(color, False, True))
                self.coords(t, x + pad + px(18), cy)
        a = self.create_text(w - px(6), h - px(4), text=ATTRIBUTION, anchor="se", font=theme.F["small"], fill="#333333")
        bb = self.bbox(a)
        bg = self.create_rectangle(bb[0] - 3, bb[1] - 1, bb[2] + 3, bb[3] + 1, fill="#f4f4f4",
                                   outline="")
        self.tag_lower(bg, a)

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
        if not self._hit_button(e.x, e.y) and self._marker_at(e.x, e.y) is None:
            self._zoom_at(1, e.x, e.y)

    def _hit_button(self, x: int, y: int) -> Optional[int]:
        for x0, y0, x1, y1, delta in self._buttons:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return delta
        return None

    def _marker_at(self, x: int, y: int) -> Optional[int]:
        best, dist = None, px(12) ** 2
        for i, pt in enumerate(self.points):
            sx, sy = self._screen(pt["lat"], pt["lon"])
            d = (sx - x) ** 2 + (sy - y) ** 2
            if d <= dist:
                best, dist = i, d
        return best

    def _on_press(self, e) -> None:
        self._press, self._moved = (e.x, e.y), False

    def _on_drag(self, e) -> None:
        if self._press is None:
            return
        dx, dy = e.x - self._press[0], e.y - self._press[1]
        if not self._moved and abs(dx) + abs(dy) < 4:
            return
        self._moved = True
        self.cx -= dx
        self.cy -= dy
        n = TILE * 2 ** self.zoom
        self.cy = max(0, min(self.cy, n))
        self._press = (e.x, e.y)
        self.redraw()

    def _on_release(self, e) -> None:
        if self._moved:
            return
        delta = self._hit_button(e.x, e.y)
        if delta:
            self._zoom_at(delta, self.winfo_width() / 2, self.winfo_height() / 2)
            return
        hit = self._marker_at(e.x, e.y)
        self._selected = None if hit == self._selected else hit
        self.redraw()
