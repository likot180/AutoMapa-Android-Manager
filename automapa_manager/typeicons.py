"""Ikony typów punktów ulubionych (Dom, Praca, Samochód…) – kółka w kolorze kolekcji z ikoną w środku.

Ikony pochodzą z plików SVG (katalog ``icons``), z których wygenerowano maski przezroczystości 96x96 zapisane w
``assets/typeicons.bin`` (skompresowane zlib, kolejność jak w ``ORDER``). Dzięki temu aplikacja nie potrzebuje
żadnej biblioteki do SVG: maska jest skalowana (uśrednianie pikseli) do dowolnego rozmiaru i nakładana na kółko."""
from __future__ import annotations

import base64
import tkinter as tk
import zlib
from typing import Optional

from .adb import ROOT
from .widgets import _png, px

SRC = 96
# kolejność masek w pliku: samochód, trening, dom, zajęcia, działka, przedszkole, szkoła, praca, inne
ORDER = (3, 5, 1, 6, 8, 7, 4, 2, 63)
_masks: Optional[list[bytes]] = None
_sums: dict[int, list[list[int]]] = {}
_scaled_cache: dict[tuple[int, int], bytes] = {}
_img_cache: dict[tuple, tk.PhotoImage] = {}


def _load() -> list[bytes]:
    global _masks
    if _masks is None:
        try:
            raw = zlib.decompress((ROOT / "assets" / "typeicons.bin").read_bytes())
            step = SRC * SRC
            _masks = [raw[i * step:(i + 1) * step] for i in range(len(ORDER))]
        except (OSError, zlib.error):
            _masks = []
    return _masks


def has_icon(type_id: int) -> bool:
    return type_id in ORDER and len(_load()) == len(ORDER)


def _integral(idx: int) -> list[list[int]]:
    ii = _sums.get(idx)
    if ii is None:
        src = _load()[idx]
        ii = [[0] * (SRC + 1) for _ in range(SRC + 1)]
        for y in range(SRC):
            run = 0
            for x in range(SRC):
                run += src[y * SRC + x]
                ii[y + 1][x + 1] = ii[y][x + 1] + run
        _sums[idx] = ii
    return ii


def mask(type_id: int, size: int) -> bytes:
    """Maska przezroczystości ikony typu w rozmiarze size x size (uśrednianie pikseli maski źródłowej)."""
    idx = ORDER.index(type_id)
    key = (idx, size)
    out = _scaled_cache.get(key)
    if out is None:
        ii = _integral(idx)
        f = SRC / size
        out = bytearray(size * size)
        for y in range(size):
            y0 = min(int(y * f), SRC - 1)
            y1 = min(max(int((y + 1) * f + 0.5), y0 + 1), SRC)
            for x in range(size):
                x0 = min(int(x * f), SRC - 1)
                x1 = min(max(int((x + 1) * f + 0.5), x0 + 1), SRC)
                total = ii[y1][x1] - ii[y0][x1] - ii[y1][x0] + ii[y0][x0]
                out[y * size + x] = total // ((x1 - x0) * (y1 - y0))
        _scaled_cache[key] = out = bytes(out)
    return out


def _rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def type_dot_image(color: str, size: int, type_id: int, ratio: float = 0.66) -> tk.PhotoImage:
    """Wygładzone kółko w kolorze kolekcji z ikoną typu (biała lub ciemna – zależnie od jasności koloru)."""
    key = (color, size, type_id, ratio)
    img = _img_cache.get(key)
    if img is not None:
        return img
    r, g, b = _rgb(color)
    glyph = (255, 255, 255) if (0.299 * r + 0.587 * g + 0.114 * b) / 255 < 0.72 else (26, 26, 26)
    gsize, m = 0, b""
    if has_icon(type_id):
        gsize = max(int(round(size * ratio)), 6)
        m = mask(type_id, gsize)
    off = (size - gsize) // 2
    c, rad, ss = size / 2.0, size / 2.0, 4
    out = bytearray()
    for y in range(size):
        for x in range(size):
            hit = 0
            for sy in range(ss):
                dy = y + (sy + 0.5) / ss - c
                for sx in range(ss):
                    dx = x + (sx + 0.5) / ss - c
                    if dx * dx + dy * dy <= rad * rad:
                        hit += 1
            if not hit:
                out += b"\x00\x00\x00\x00"
                continue
            a = 0
            gx, gy = x - off, y - off
            if gsize and 0 <= gx < gsize and 0 <= gy < gsize:
                a = m[gy * gsize + gx]
            k = a / 255.0
            out += bytes((int(r * (1 - k) + glyph[0] * k), int(g * (1 - k) + glyph[1] * k),
                          int(b * (1 - k) + glyph[2] * k), 255 * hit // (ss * ss)))
    img = tk.PhotoImage(data=base64.b64encode(_png(size, size, bytes(out))))
    _img_cache[key] = img
    return img


def marker_image(color: str, size: int, type_id: int) -> tk.PhotoImage:
    """Znacznik punktu na mapie: kółko w kolorze kolekcji z białą obwódką, cieniem i ikoną typu w środku."""
    key = ("marker", color, size, type_id)
    img = _img_cache.get(key)
    if img is not None:
        return img
    r, g, b = _rgb(color)
    glyph = (255, 255, 255) if (0.299 * r + 0.587 * g + 0.114 * b) / 255 < 0.72 else (26, 26, 26)
    c = size / 2.0
    ring = c - 1.0
    ww = max(px(2), 2)
    r_col, r_white, r_edge = ring - ww, ring, ring + 0.9
    gsize, m = 0, b""
    if has_icon(type_id):
        gsize = max(int(round(2 * r_col * 0.74)), 6)
        m = mask(type_id, gsize)
    off = (size - gsize) // 2
    ss = 3
    total = ss * ss
    out = bytearray()
    for y in range(size):
        for x in range(size):
            k = 0.0
            if gsize and 0 <= x - off < gsize and 0 <= y - off < gsize:
                k = m[(y - off) * gsize + (x - off)] / 255.0
            col = (int(r * (1 - k) + glyph[0] * k), int(g * (1 - k) + glyph[1] * k), int(b * (1 - k) + glyph[2] * k))
            sr = sg = sb = cnt = 0
            for sy in range(ss):
                dy = y + (sy + 0.5) / ss - c
                for sx in range(ss):
                    dx = x + (sx + 0.5) / ss - c
                    d2 = dx * dx + dy * dy
                    if d2 <= r_col * r_col:
                        cr, cg, cb = col
                    elif d2 <= r_white * r_white:
                        cr = cg = cb = 255
                    elif d2 <= r_edge * r_edge:
                        cr, cg, cb = 0x6B, 0x6B, 0x6B
                    else:
                        continue
                    sr += cr
                    sg += cg
                    sb += cb
                    cnt += 1
            if cnt:
                out += bytes((sr // cnt, sg // cnt, sb // cnt, 255 * cnt // total))
            else:
                out += b"\x00\x00\x00\x00"
    img = tk.PhotoImage(data=base64.b64encode(_png(size, size, bytes(out))))
    _img_cache[key] = img
    return img
