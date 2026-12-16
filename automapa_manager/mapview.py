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

import tkinter.font as tkfont

from . import __version__, theme, typeicons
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
        self._dead = False
        self._press: Optional[tuple[int, int]] = None
        self._moved = False
        self._selected: Optional[int] = None
        self._buttons: list[tuple[int, int, int, int, str]] = []  # x0, y0, x1, y1, rodzaj: in / out / fit
        self.temp: Optional[tuple[float, float]] = None  # wyszukane / wybrane miejsce (lat, lon)
        self.pick_mode = False  # kliknięcie mapy wybiera miejsce nowego punktu
        self.on_pick = None  # callback(lat, lon) w trybie wyboru
        self.on_filter = None  # callback po zmianie filtra kolekcji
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
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda e: (self._set_cursor("arrow"), self._set_hover(None)))
        self.bind("<Double-Button-1>", self._on_double)
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Button-4>", lambda e: self._zoom_at(1, e.x, e.y))
        self.bind("<Button-5>", lambda e: self._zoom_at(-1, e.x, e.y))
        self.bind("<Destroy>", self._on_destroy)
        self.after(100, self._pump)

    # ---- dane -----------------------------------------------------------
    def set_points(self, points: list[dict], legend: list[tuple[str, str, int]], refit: bool = True) -> None:
        """``legend``: (kolor, tekst, coll_index) – klikalne pozycje filtrujące po kolekcji."""
        self.points, self.legend, self._selected = points, legend, None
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
            if pt["coll_index"] in self.hidden:
                continue
            sx, sy = self._screen(pt["lat"], pt["lon"])
            if -20 < sx < w + 20 and -20 < sy < h + 20:
                if "type_id" in pt:
                    img = typeicons.marker_image(pt["color"], px(32 if i == self._selected else 26), pt["type_id"])
                else:
                    img = marker_image(pt["color"], i == self._selected)
                self.create_image(sx, sy, image=img)
        if self.temp is not None:
            sx, sy = self._screen(*self.temp)
            if -20 < sx < w + 20 and -20 < sy < h + 20:
                self.create_image(sx, sy, image=marker_image(TEMP_COLOR, True))
        if self._selected is not None:
            self._draw_popup(self.points[self._selected])
        self._draw_ui(w, h)

    def _draw_popup(self, pt: dict) -> None:
        """Dymek punktu: ciemniejsze tło z nazwą i jaśniejsza sekcja z opisem (jak tło i karty w aplikacji);
        etykiety są przygaszone, a wartości pogrubione."""
        p = self.pal
        sx, sy = self._screen(pt["lat"], pt["lon"])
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
        if self._hit_button(x, y) or self._inside(self._legend_head, x, y):
            return "hand2"
        if any(self._inside(hit[:4], x, y) for hit in self._legend_hits):
            return "hand2"
        if self._inside(self._legend_box, x, y) or (self._selected is not None and self._inside(self._popup_box, x, y)):
            return "arrow"
        if self.pick_mode:
            return "crosshair"
        return "hand2" if self._marker_at(int(x), int(y)) is not None else "arrow"

    def _on_motion(self, e) -> None:
        self._ptr = (e.x, e.y)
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
            if pt["coll_index"] in self.hidden:
                continue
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
        self._drag_active = True
        self._set_cursor("fleur")
        self.cx -= dx
        self.cy -= dy
        n = TILE * 2 ** self.zoom
        self.cy = max(0, min(self.cy, n))
        self._press = (e.x, e.y)
        self.redraw()

    def _on_release(self, e) -> None:
        self._drag_active = False
        self._ptr = (e.x, e.y)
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
        hit = self._marker_at(e.x, e.y)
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
