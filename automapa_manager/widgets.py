"""Własne kontrolki w stylu Fluent / Windows 11, rysowane na Canvas.

Tk nie ma zaokrągleń ani wygładzania, więc rogi i znaczniki są renderowane do małych
obrazków RGBA (supersampling 4x, czysty Python) i składane na płótnie.
"""
from __future__ import annotations

import base64
import contextlib
import math
import struct
import sys
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
import zlib
from typing import Callable, Optional, Sequence

from . import theme

# ----------------------------------------------------------------------
# skalowanie DPI
# ----------------------------------------------------------------------
_scale = 1.0


def init_scale(root: tk.Misc) -> None:
    global _scale
    try:
        _scale = max(root.winfo_fpixels("1i") / 96.0, 1.0)
    except tk.TclError:
        _scale = 1.0


def px(value: float) -> int:
    return max(int(round(value * _scale)), 1)


def draw_chevron(c: tk.Canvas, cx: float, cy: float, up: bool, color: str, tag: str = "") -> None:
    """Mała strzałka rozwijania (V lub ^): glifem Segoe Fluent (wygładzona), a bez niego zaokrągloną linią."""
    if theme.ICON_FAMILY:
        c.create_text(cx, cy, text="" if up else "", fill=color, font=theme.F["chev"], tags=tag)
    else:
        d = px(4)
        k = -d // 2 if up else d // 2
        c.create_line(cx - d, cy - k, cx, cy + k, cx + d, cy - k, fill=color, width=max(px(1.6), 1),
                      capstyle="round", joinstyle="round", tags=tag)


_freeze_depth = 0


@contextlib.contextmanager
def frozen(widget):
    """Wstrzymuje rysowanie okna na czas przebudowy układu (Windows: WM_SETREDRAW), a potem odświeża je za
    jednym razem. Dzięki temu przy zmianie strony nie widać „niedorysowanych” kontrolek (ciemnych bloków)."""
    global _freeze_depth
    hwnd = user32 = None
    if sys.platform.startswith("win"):
        try:
            import ctypes

            user32 = ctypes.windll.user32
            top = widget.winfo_toplevel()
            hwnd = user32.GetParent(top.winfo_id()) or top.winfo_id()
        except Exception:  # noqa: BLE001
            hwnd = None
    if hwnd and _freeze_depth == 0:
        try:
            user32.SendMessageW(hwnd, 0x000B, 0, 0)  # WM_SETREDRAW = FALSE
        except Exception:  # noqa: BLE001
            hwnd = None
    _freeze_depth += 1
    try:
        yield
        try:
            widget.update_idletasks()  # układ liczony przy wstrzymanym rysowaniu
        except tk.TclError:
            pass
    finally:
        _freeze_depth -= 1
        if hwnd and _freeze_depth == 0:
            try:
                user32.SendMessageW(hwnd, 0x000B, 1, 0)  # WM_SETREDRAW = TRUE
                # RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW
                user32.RedrawWindow(hwnd, None, None, 0x0001 | 0x0004 | 0x0080 | 0x0100)
            except Exception:  # noqa: BLE001
                pass


# ----------------------------------------------------------------------
# mały rasteryzator (RGBA, antyaliasing przez supersampling)
# ----------------------------------------------------------------------
def _rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _png(w: int, h: int, rgba: bytes) -> bytes:
    raw = bytearray()
    for y in range(h):
        raw += b"\x00" + rgba[y * w * 4:(y + 1) * w * 4]

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


# kształty: funkcje (x, y) -> bool, współrzędne w pikselach obrazka
def _rrect(x0, y0, x1, y1, r):
    def inside(x, y):
        if x < x0 or x > x1 or y < y0 or y > y1:
            return False
        cx = x0 + r if x < x0 + r else (x1 - r if x > x1 - r else None)
        cy = y0 + r if y < y0 + r else (y1 - r if y > y1 - r else None)
        if cx is None or cy is None:
            return True
        return (x - cx) ** 2 + (y - cy) ** 2 <= r * r

    return inside


def _circle(cx, cy, r):
    return lambda x, y: (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def _stroke(points, width):
    half = width / 2.0

    def inside(x, y):
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            dx, dy = bx - ax, by - ay
            ln = dx * dx + dy * dy
            t = 0.0 if ln == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / ln))
            qx, qy = ax + t * dx, ay + t * dy
            if (x - qx) ** 2 + (y - qy) ** 2 <= half * half:
                return True
        return False

    return inside


_img_cache: dict = {}
TYPE_ICON_BG = "#6c7a89"  # tło ikon typów w listach wyboru (neutralne w jasnym i ciemnym motywie)


def render(key, w: int, h: int, shapes: Sequence[tuple[str, Callable]], ox: float = 0, oy: float = 0, ss: int = 4):
    """shapes: lista (kolor, test) rysowana w kolejności; zwraca tk.PhotoImage z alfą (z pamięci podręcznej)."""
    cache_key = (key, w, h, tuple(c for c, _ in shapes), ox, oy)
    if cache_key in _img_cache:
        return _img_cache[cache_key]
    colors = [_rgb(c) for c, _ in shapes]
    tests = [t for _, t in shapes]
    out = bytearray()
    total = ss * ss
    for y in range(h):
        for x in range(w):
            r = g = b = cov = 0
            for sy in range(ss):
                py = y + (sy + 0.5) / ss + oy
                for sx in range(ss):
                    pxx = x + (sx + 0.5) / ss + ox
                    for idx in range(len(tests) - 1, -1, -1):  # od góry
                        if tests[idx](pxx, py):
                            cr, cg, cb = colors[idx]
                            r += cr
                            g += cg
                            b += cb
                            cov += 1
                            break
            if cov:
                out += bytes((r // cov, g // cov, b // cov, int(255 * cov / total)))
            else:
                out += b"\x00\x00\x00\x00"
    img = tk.PhotoImage(data=base64.b64encode(_png(w, h, bytes(out))))
    _img_cache[cache_key] = img
    return img


def dot_image(color: str, size: int = 10) -> tk.PhotoImage:
    """Wypełniona kropka (wskaźnik stanu) z wygładzonymi brzegami."""
    s = px(size)
    return render(("dot", color, s), s, s, [(color, _circle(s / 2.0, s / 2.0, s / 2.0))])


def corner_images(r: int, fill: str, outline: Optional[str], bw: int):
    """Cztery ćwiartki zaokrąglonego prostokąta (nw, ne, sw, se) o rozmiarze r x r."""
    shapes = []
    size = 2 * r
    if outline:
        shapes.append((outline, _rrect(0, 0, size, size, r)))
        shapes.append((fill, _rrect(bw, bw, size - bw, size - bw, max(r - bw, 0))))
    else:
        shapes.append((fill, _rrect(0, 0, size, size, r)))
    key = ("corner", r, fill, outline, bw)
    return {
        "nw": render(key + ("nw",), r, r, shapes, 0, 0),
        "ne": render(key + ("ne",), r, r, shapes, r, 0),
        "sw": render(key + ("sw",), r, r, shapes, 0, r),
        "se": render(key + ("se",), r, r, shapes, r, r),
    }


def draw_round(canvas: tk.Canvas, x0: int, y0: int, x1: int, y1: int, r: int, fill: str,
               outline: Optional[str] = None, bw: int = 1, tag: str = "bg") -> None:
    """Zaokrąglony prostokąt [x0,x1) x [y0,y1) z wygładzonymi rogami."""
    r = max(min(r, (x1 - x0) // 2, (y1 - y0) // 2), 0)
    if r < 1:
        canvas.create_rectangle(x0, y0, x1, y1, fill=fill, outline=outline or fill, width=bw if outline else 0, tags=tag)
        return
    imgs = corner_images(r, fill, outline, bw)
    band = outline or fill
    canvas.create_rectangle(x0 + r, y0, x1 - r, y1, fill=band, outline="", tags=tag)
    canvas.create_rectangle(x0, y0 + r, x0 + r, y1 - r, fill=band, outline="", tags=tag)
    canvas.create_rectangle(x1 - r, y0 + r, x1, y1 - r, fill=band, outline="", tags=tag)
    if outline:
        canvas.create_rectangle(x0 + r, y0 + bw, x1 - r, y1 - bw, fill=fill, outline="", tags=tag)
        canvas.create_rectangle(x0 + bw, y0 + r, x0 + r, y1 - r, fill=fill, outline="", tags=tag)
        canvas.create_rectangle(x1 - r, y0 + r, x1 - bw, y1 - r, fill=fill, outline="", tags=tag)
    canvas.create_image(x0, y0, image=imgs["nw"], anchor="nw", tags=tag)
    canvas.create_image(x1 - r, y0, image=imgs["ne"], anchor="nw", tags=tag)
    canvas.create_image(x0, y1 - r, image=imgs["sw"], anchor="nw", tags=tag)
    canvas.create_image(x1 - r, y1 - r, image=imgs["se"], anchor="nw", tags=tag)


class RoundRect:
    """Zaokrąglony prostokąt jako stały zestaw elementów płótna.

    W odróżnieniu od ``draw_round`` zmiana rozmiaru tylko przesuwa współrzędne istniejących elementów
    (bez kasowania i tworzenia ich od nowa), więc jest tania i nie powoduje migotania podczas
    zmiany rozmiaru okna."""

    def __init__(self, canvas: tk.Canvas, r: int, fill: str, outline: Optional[str] = None, bw: int = 1,
                 tag: str = "bg"):
        self.c, self.r, self.bw, self.has_outline = canvas, max(r, 1), bw, bool(outline)
        imgs = corner_images(self.r, fill, outline, bw)

        def rect(color):
            return canvas.create_rectangle(0, 0, 0, 0, fill=color, outline="", tags=tag)

        self.outer = [rect(outline or fill) for _ in range(3)]
        self.inner = [rect(fill) for _ in range(3)] if outline else []
        self.corners = [canvas.create_image(0, 0, image=imgs[k], anchor="nw", tags=tag) for k in ("nw", "ne", "sw", "se")]
        self._last = None

    def resize(self, w: int, h: int) -> None:
        if (w, h) == self._last or w < 2 * self.r or h < 2 * self.r:
            return
        self._last = (w, h)
        r, bw, c = self.r, self.bw, self.c
        o = self.outer
        c.coords(o[0], r, 0, w - r, h)
        c.coords(o[1], 0, r, r, h - r)
        c.coords(o[2], w - r, r, w, h - r)
        if self.inner:
            i = self.inner
            c.coords(i[0], r, bw, w - r, h - bw)
            c.coords(i[1], bw, r, r, h - r)
            c.coords(i[2], w - r, r, w - bw, h - r)
        for item, (x, y) in zip(self.corners, ((0, 0), (w - r, 0), (0, h - r), (w - r, h - r))):
            c.coords(item, x, y)


# ----------------------------------------------------------------------
# karta (zaokrąglona sekcja)
# ----------------------------------------------------------------------
class RoundFrame(tk.Canvas):
    """Zaokrąglone tło z ramką ``inner`` na dzieci. Wysokość dopasowuje się do zawartości."""

    def __init__(self, parent, fill: str, page_bg: str, radius: float = 8, pad: float = 16,
                 outline: Optional[str] = None):
        # Wysokość startowa musi obejmować punkt wstawienia okna (pad) – inaczej Tk go nie mapuje
        # i nie powstaje zdarzenie <Configure>, od którego zależy dopasowanie wysokości.
        super().__init__(parent, background=page_bg, highlightthickness=0, borderwidth=0,
                         height=2 * px(pad) + px(40))
        self.fill, self.outline, self.radius, self.pad = fill, outline, px(radius), px(pad)
        self._shape = RoundRect(self, self.radius, fill, outline)
        self.inner = tk.Frame(self, background=fill)
        self._win = self.create_window(self.pad, self.pad, anchor="nw", window=self.inner)
        self._width = 0
        self.inner.bind("<Configure>", self._on_inner)
        self.bind("<Configure>", self._on_self)

    def _on_inner(self, e) -> None:
        h = e.height + 2 * self.pad  # wysokość ramki z zdarzenia – bez wymuszania przeliczania geometrii
        if int(self.cget("height")) != h:
            self.configure(height=h)

    def _on_self(self, e) -> None:
        if e.width != self._width:
            self._width = e.width
            self.itemconfigure(self._win, width=max(e.width - 2 * self.pad, 1))
        self._shape.resize(e.width, e.height)


class FLine(tk.Frame):
    """Cienka pozioma linia rozdzielająca (kolor obramowania motywu)."""

    def __init__(self, parent, pal: theme.Palette):
        super().__init__(parent, height=max(px(1), 1), background=pal.border)


# ----------------------------------------------------------------------
# przycisk
# ----------------------------------------------------------------------
def draw_focus_ring(canvas: tk.Canvas, w: int, h: int, r: int, color: str) -> None:
    """Biała (w jasnym motywie czarna) ramka fokusu klawiatury, jak w ustawieniach Windows 11."""
    try:
        if canvas.focus_get() is not canvas:
            return
    except (KeyError, tk.TclError):
        return
    x0, y0, x1, y1 = 1, 1, w - 2, h - 2
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
           x0, y1 - r, x0, y0 + r, x0, y0]
    canvas.create_polygon(pts, smooth=True, outline=color, fill="", width=max(px(2), 2), tags="focusring")


def attach_focus(widget: tk.Canvas, repaint: Callable, activate: Optional[Callable] = None) -> None:
    """Pozwala przechodzić do kontrolki klawiszem Tab (rysuje ramkę), a Spacja/Enter ją uruchamiają.
    Kliknięcie myszą zdejmuje ramkę, bo fokus wraca do okna."""
    widget.configure(takefocus=1)
    widget.bind("<FocusIn>", lambda e: repaint(), add="+")
    widget.bind("<FocusOut>", lambda e: repaint(), add="+")
    widget.bind("<ButtonPress-1>", lambda e: widget.winfo_toplevel().focus_set(), add="+")
    if activate is not None:
        widget.bind("<space>", lambda e: activate(), add="+")
        widget.bind("<Return>", lambda e: activate(), add="+")


class FButton(tk.Canvas):
    def __init__(self, parent, pal: theme.Palette, text: str, command: Optional[Callable] = None,
                 accent: bool = False, bg: Optional[str] = None, minwidth: int = 0, subtle: bool = False):
        self.pal, self.accent, self.command, self.subtle = pal, accent, command, subtle
        self._text, self._state, self._hover, self._down = text, "normal", False, False
        self._font = theme.F["bold"] if accent else theme.F["base"]
        w = max(self._font.measure(text) + px(40), px(minwidth))
        super().__init__(parent, width=w, height=px(34), background=bg or pal.card,
                         highlightthickness=0, borderwidth=0, cursor="hand2")
        self.bind("<Enter>", lambda e: self._set(hover=True))
        self.bind("<Leave>", lambda e: self._set(hover=False, down=False))
        self.bind("<ButtonPress-1>", lambda e: self._set(down=True))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Configure>", lambda e: self._paint())
        attach_focus(self, self._paint)  # Spacja i Enter są obsługiwane niżej
        self.bind("<space>", lambda e: self._invoke())
        self.bind("<Return>", lambda e: self._invoke())
        self._paint()

    def set_text(self, text: str) -> None:
        self._text = text
        self.configure(width=max(self._font.measure(text) + px(40), int(self.cget("width"))))
        self._paint()

    def _set(self, hover=None, down=None) -> None:
        if hover is not None:
            self._hover = hover
        if down is not None:
            self._down = down
        self._paint()

    def _release(self, e) -> None:
        was = self._down
        self._down = False
        self._paint()
        if was and 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
            self._invoke()

    def _invoke(self) -> None:
        if self._state == "normal" and self.command:
            self.command()

    def _paint(self) -> None:
        p = self.pal
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4:
            w, h = int(self.cget("width")), int(self.cget("height"))
        disabled = self._state == "disabled"
        if self.accent:
            fill = p.ctrl_press if disabled else (p.accent_press if self._down else p.accent_hover if self._hover else p.accent)
            fg = p.muted if disabled else p.accent_fg
            outline = None
        elif self.subtle:
            fill = p.card if disabled else (p.ctrl_press if self._down else p.ctrl_hover if self._hover else p.card)
            fg = p.muted if disabled else p.fg
            outline = None
        else:
            fill = p.bg if disabled else (p.ctrl_press if self._down else p.ctrl_hover if self._hover else p.ctrl)
            fg = p.muted if disabled else p.fg
            outline = p.ctrl_border
        draw_round(self, 0, 0, w, h, px(4), fill, outline)
        self.create_text(w // 2, h // 2, text=self._text, fill=fg, font=self._font)
        draw_focus_ring(self, w, h, px(4), p.fg)
        self.configure(cursor="arrow" if disabled else "hand2")

    def configure(self, cnf=None, **kw):  # type: ignore[override]
        if cnf:
            kw.update(cnf)
        repaint = False
        for name in ("state", "text", "command"):
            if name in kw:
                value = kw.pop(name)
                if name == "state":
                    self._state = "disabled" if value == "disabled" else "normal"
                elif name == "text":
                    self._text = value
                    super().configure(width=max(self._font.measure(value) + px(40), 1))
                else:
                    self.command = value
                repaint = True
        if kw:
            super().configure(**kw)
        if repaint:
            self._paint()

    config = configure


# ----------------------------------------------------------------------
# pole wyboru / opcja
# ----------------------------------------------------------------------
def _check_image(p: theme.Palette, checked: bool, hover: bool, disabled: bool, card_bg: str):
    s = px(20)
    k = s / 20.0
    gap = px(10)  # przezroczysty odstęp między znacznikiem a tekstem
    if checked:
        fill = p.ctrl if disabled else (p.accent_hover if hover else p.accent)
        shapes = [(fill, _rrect(1 * k, 1 * k, 19 * k, 19 * k, 4 * k)),
                  (p.muted if disabled else p.accent_fg,
                   _stroke([(5.6 * k, 10.4 * k), (8.8 * k, 13.6 * k), (14.6 * k, 6.8 * k)], 1.9 * k))]
    else:
        border = p.border if disabled else p.check_border
        inner = p.ctrl_hover if (hover and not disabled) else card_bg
        shapes = [(border, _rrect(1 * k, 1 * k, 19 * k, 19 * k, 4 * k)),
                  (inner, _rrect(2.2 * k, 2.2 * k, 17.8 * k, 17.8 * k, 3 * k))]
    return render(("check", checked, hover, disabled, card_bg, p.name), s + gap, s, shapes)


def tree_check_image(p: theme.Palette, checked: bool):
    """Pole wyboru w tabeli (ten sam wygląd co FCheck). Zaznaczony wiersz ma tło akcentu, więc znacznik jest odwrócony."""
    if not checked or p.name == "dark":  # w ciemnym motywie zaznaczony wiersz jest ciemny – zwykły znacznik
        return _check_image(p, checked, False, False, p.field)
    s = px(20)
    k = s / 20.0
    shapes = [(p.accent_fg, _rrect(1 * k, 1 * k, 19 * k, 19 * k, 4 * k)),
              (p.accent, _stroke([(5.6 * k, 10.4 * k), (8.8 * k, 13.6 * k), (14.6 * k, 6.8 * k)], 1.9 * k))]
    return render(("treecheck", p.name), s + px(10), s, shapes)


def color_dot_image(p: theme.Palette, color: str, selected: bool, size: int, margin: int):
    """Wygładzone kółko z kolorem; zaznaczone ma obwódkę w kolorze tekstu (z przerwą od koloru)."""
    w = size + 2 * margin
    c = w / 2.0
    r = size / 2.0
    shapes = []
    if selected:
        outer = r + margin - 0.6
        shapes += [(p.fg, _circle(c, c, outer)), (p.card, _circle(c, c, outer - 2.2))]
    shapes.append((color, _circle(c, c, r)))
    return render(("dot", color, selected, size, margin, p.name), w, w, shapes)


def _radio_image(p: theme.Palette, checked: bool, hover: bool, disabled: bool, card_bg: str):
    s = px(20)
    k = s / 20.0
    gap = px(10)
    if checked:
        fill = p.ctrl if disabled else (p.accent_hover if hover else p.accent)
        # środek w kolorze tekstu na akcencie – jak w Windows 11
        shapes = [(fill, _circle(10 * k, 10 * k, 9 * k)),
                  (p.muted if disabled else p.accent_fg, _circle(10 * k, 10 * k, 4.6 * k))]
    else:
        border = p.border if disabled else p.check_border
        inner = p.ctrl_hover if (hover and not disabled) else card_bg
        shapes = [(border, _circle(10 * k, 10 * k, 9 * k)), (inner, _circle(10 * k, 10 * k, 8 * k))]
    return render(("radio", checked, hover, disabled, card_bg, p.name), s + gap, s, shapes)


class _Toggle(tk.Label):
    kind = "check"

    def __init__(self, parent, pal: theme.Palette, text: str, bg: Optional[str] = None):
        self.pal, self.card_bg = pal, bg or pal.card
        self._state, self._hover = "normal", False
        super().__init__(parent, text=text, background=self.card_bg, foreground=pal.fg, font=theme.F["base"],
                         compound="left", anchor="w", padx=0, pady=px(1), cursor="hand2", takefocus=1,
                         highlightthickness=2, highlightbackground=self.card_bg, highlightcolor=pal.fg)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<Button-1>", lambda e: (self.winfo_toplevel().focus_set(), self._click()))
        self.bind("<space>", lambda e: self._click())
        # ramka fokusu klawiatury (Tab): kolor obramowania zmieniany jawnie, bez zależności od fokusu okna systemu
        self.bind("<FocusIn>", lambda e: tk.Label.configure(self, highlightbackground=self.pal.fg))
        self.bind("<FocusOut>", lambda e: tk.Label.configure(self, highlightbackground=self.card_bg))

    def _image(self, checked: bool):
        fn = _check_image if self.kind == "check" else _radio_image
        return fn(self.pal, checked, self._hover, self._state == "disabled", self.card_bg)

    def _set_hover(self, v: bool) -> None:
        self._hover = v
        self._refresh()

    def _checked(self) -> bool:  # nadpisywane
        return False

    def _click(self) -> None:
        if self._state != "disabled":
            self._toggle()

    def _toggle(self) -> None:
        pass

    def _refresh(self) -> None:
        disabled = self._state == "disabled"
        super().configure(image=self._image(self._checked()), foreground=self.pal.muted if disabled else self.pal.fg,
                          cursor="arrow" if disabled else "hand2")

    def configure(self, cnf=None, **kw):  # type: ignore[override]
        if cnf:
            kw.update(cnf)
        if "state" in kw:
            self._state = "disabled" if kw.pop("state") == "disabled" else "normal"
            self._refresh()
        if "style" in kw:
            kw.pop("style")
        if kw:
            super().configure(**kw)

    config = configure


class FCheck(_Toggle):
    kind = "check"

    def __init__(self, parent, pal, text: str, variable: tk.BooleanVar, bg: Optional[str] = None):
        super().__init__(parent, pal, text, bg)
        self.variable = variable
        self._trace = variable.trace_add("write", lambda *a: self._safe_refresh())
        self.bind("<Destroy>", lambda e: self._cleanup(e))
        self._refresh()

    def _cleanup(self, e) -> None:
        if e.widget is self:
            try:
                self.variable.trace_remove("write", self._trace)
            except (tk.TclError, ValueError):
                pass

    def _safe_refresh(self) -> None:
        try:
            self._refresh()
        except tk.TclError:
            pass

    def _checked(self) -> bool:
        return bool(self.variable.get())

    def _toggle(self) -> None:
        self.variable.set(not self.variable.get())


class FRadio(_Toggle):
    kind = "radio"

    def __init__(self, parent, pal, text: str, variable: tk.StringVar, value: str, bg: Optional[str] = None):
        super().__init__(parent, pal, text, bg)
        self.variable, self.value = variable, value
        self._trace = variable.trace_add("write", lambda *a: self._safe_refresh())
        self.bind("<Destroy>", lambda e: self._cleanup(e))
        self._refresh()

    def _cleanup(self, e) -> None:
        if e.widget is self:
            try:
                self.variable.trace_remove("write", self._trace)
            except (tk.TclError, ValueError):
                pass

    def _safe_refresh(self) -> None:
        try:
            self._refresh()
        except tk.TclError:
            pass

    def _checked(self) -> bool:
        return self.variable.get() == self.value

    def _toggle(self) -> None:
        self.variable.set(self.value)


# ----------------------------------------------------------------------
# lista wyboru (select) z rozwijanym oknem jak w Windows 11
# ----------------------------------------------------------------------
def app_is_active(widget: tk.Misc) -> bool:
    """Czy okno aktywne w systemie należy do tej aplikacji (Windows: GetForegroundWindow; inaczej fokus Tk)."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            import os

            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                return False
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            return pid.value == os.getpid()
        except Exception:  # noqa: BLE001
            pass
    return widget.focus_displayof() is not None


class _Flyout(tk.Toplevel):
    KEY = "#010203"  # kolor przezroczysty (Windows)

    def __init__(self, owner: "FSelect"):
        super().__init__(owner)
        self.owner, p = owner, owner.pal
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        # Tło okna w kolorze obramowania. Zaokrąglenie narożników realizuje system (patrz _round_corners);
        # kolor przezroczysty (-transparentcolor) zostawiał czarne narożniki w jasnym motywie.
        outer_bg = p.flyout_border
        self.configure(background=outer_bg)
        self.item_h, self.margin = px(38), px(6)
        n = len(owner.values)
        longest = max((theme.F['base'].measure(v) for v in owner.values), default=0)
        self.dots = list(getattr(owner, "dot_colors", None) or [])  # kolor kropki przed nazwą (None = brak)
        longest += px(22) if self.dots else 0
        self.type_ids = list(getattr(owner, "type_ids", None) or [])  # ikony typów przed nazwami
        longest += px(32) if self.type_ids else 0
        self.trash: dict = dict(getattr(owner, "trash", None) or {})  # indeks pozycji -> funkcja usuwająca
        self.edit: dict = dict(getattr(owner, "edit", None) or {})  # indeks pozycji -> funkcja edytująca (ołówek)
        # długie listy są przewijane (kółko myszy): widać co najwyżej 12 pozycji i mieszczących się na ekranie
        self.rows = max(1, min(n, 12, (owner.winfo_screenheight() - px(200)) // self.item_h))
        self.scrolling = n > self.rows
        self.top = max(0, min(owner.index - self.rows // 2, n - self.rows)) if self.scrolling else 0
        self.sb = px(12) if self.scrolling else 0  # miejsce na pasek przewijania
        self.w = max(owner.winfo_width(), px(160), longest + px(52) + (px(34) if self.trash else 0) + (px(34) if self.edit else 0) + self.sb)
        self.h = self.rows * self.item_h + 2 * self.margin + px(2)
        self.canvas = tk.Canvas(self, width=self.w, height=self.h, background=outer_bg, highlightthickness=0, borderwidth=0)
        self.canvas.pack()
        self.hover = owner.index if getattr(owner, "_reopen_focus", False) else -1  # z klawiatury: od bieżącej pozycji
        self._draw()
        self.canvas.bind("<Motion>", self._motion)
        self.canvas.bind("<Leave>", lambda e: (self._tip_hide(), setattr(self, "_icon", None), self._set_hover(-1)))
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<MouseWheel>", lambda e: self._wheel(-1 if e.delta > 0 else 1))
        self.canvas.bind("<Button-4>", lambda e: self._wheel(-1))
        self.canvas.bind("<Button-5>", lambda e: self._wheel(1))
        self.bind("<Escape>", lambda e: self.close())
        # obsługa klawiatury: strzałki, Home/End, PgUp/PgDn, Enter i Spacja wybierają pozycję
        for seq, step in (("<Up>", -1), ("<Down>", 1), ("<Prior>", -self.rows), ("<Next>", self.rows)):
            self.bind(seq, lambda e, d=step: self._key_move(d))
        self.bind("<Home>", lambda e: self._key_move(-10 ** 6))
        self.bind("<End>", lambda e: self._key_move(10 ** 6))
        for seq in ("<Return>", "<KP_Enter>", "<space>"):
            self.bind(seq, lambda e: self._key_choose())
        self._closed = False
        self._binds: list = []
        # Okno bez ramki nie dostaje wiarygodnego <FocusOut>, więc zamykamy je jawnie:
        # kliknięcie poza listą, przesunięcie/zmiana rozmiaru/minimalizacja okna aplikacji
        # oraz utrata fokusu przez całą aplikację (przełączenie do innego programu).
        top = owner.winfo_toplevel()
        for seq, handler in (("<Button-1>", self._on_outside_click), ("<Configure>", self._on_top_change),
                             ("<Unmap>", self._on_top_change)):
            self._binds.append((top, seq, top.bind(seq, handler, add="+")))
        x = owner.winfo_rootx()
        y = owner.winfo_rooty() + owner.winfo_height() + px(2)
        if y + self.h > owner.winfo_screenheight() - px(40):
            y = owner.winfo_rooty() - self.h - px(2)
        self.geometry(f"{self.w}x{self.h}+{x}+{y}")
        self.deiconify()
        self.lift()
        self.focus_force()
        self._round_corners()
        self.after(300, self._watch_focus)

    def _round_corners(self) -> None:
        """Windows 11: natywne, wygładzone zaokrąglenie okna; starsze systemy: obcięcie regionem okna."""
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes

            self.update_idletasks()
            user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
            hwnd = user32.GetParent(self.winfo_id()) or self.winfo_id()
            pref = ctypes.c_int(2)  # DWMWCP_ROUND
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), 4) == 0:
                return
            region = gdi32.CreateRoundRectRgn(0, 0, self.w + 1, self.h + 1, 2 * px(8), 2 * px(8))
            user32.SetWindowRgn(hwnd, region, True)
        except Exception:  # noqa: BLE001
            pass

    def _on_outside_click(self, e) -> None:
        if self._closed:
            return
        try:
            inside = str(e.widget).startswith(str(self))
        except tk.TclError:
            inside = False
        if not inside:
            self.close()

    def _on_top_change(self, e) -> None:
        try:
            if e.widget is self.owner.winfo_toplevel():
                self.close()
        except tk.TclError:
            self.close()

    def _watch_focus(self) -> None:
        """Gdy użytkownik przeszedł do innej aplikacji – zamknij listę."""
        if self._closed:
            return
        try:
            if not app_is_active(self):
                self.close()
                return
            self.after(150, self._watch_focus)
        except tk.TclError:
            self.close()

    def _draw(self) -> None:
        p, c = self.owner.pal, self.canvas
        c.delete("all")
        draw_round(c, 0, 0, self.w, self.h, px(8), p.flyout, p.flyout_border, tag="bg")
        right = self.w - self.margin - self.sb  # prawa krawędź pozycji
        for i in range(self.top, self.top + self.rows):
            text = self.owner.values[i]
            y0 = self.margin + px(1) + (i - self.top) * self.item_h
            selected = i == self.owner.index
            if selected or i == self.hover:
                fill = p.nav_sel if selected else p.nav_hover
                draw_round(c, self.margin, y0, right, y0 + self.item_h - px(2), px(4), fill, tag="row")
            if selected:
                draw_round(c, self.margin, y0 + px(9), self.margin + px(3), y0 + self.item_h - px(11), px(2), p.accent, tag="bar")
            strong = i in getattr(self.owner, "emphasis", ())
            if strong and i > self.top:
                c.create_line(self.margin + px(8), y0 - px(1), right - px(8), y0 - px(1),
                              fill=p.flyout_border)
            tx = self.margin + px(14)
            if i < len(self.dots) and self.dots[i]:
                c.create_image(tx, y0 + (self.item_h - px(2)) // 2, anchor="w",
                               image=color_dot_image(p, self.dots[i], False, px(10), 0))
            if self.dots:
                tx += px(22)
            if i < len(self.type_ids) and self.type_ids[i] is not None:
                from . import typeicons

                c.create_image(tx, y0 + (self.item_h - px(2)) // 2, anchor="w",
                               image=typeicons.type_dot_image(TYPE_ICON_BG, px(24), self.type_ids[i]))
            if self.type_ids:
                tx += px(32)
            c.create_text(tx, y0 + (self.item_h - px(2)) // 2, text=text, anchor="w",
                          fill=p.accent if strong else p.fg, font=theme.F["bold" if strong else "base"])
            for name, x0 in self._slots(i).items():
                hot = i == self.hover and self._icon == name
                if hot:
                    draw_round(c, x0, y0 + px(3), x0 + px(31), y0 + self.item_h - px(5), px(4), p.nav_sel, tag="icon")
                glyph = self._GLYPHS[name][0 if theme.ICON_FAMILY else 1]
                c.create_text(x0 + px(15), y0 + (self.item_h - px(2)) // 2, text=glyph, anchor="center",
                              fill=p.accent if hot else p.muted,
                              font=theme.F["icon"] if theme.ICON_FAMILY else theme.F["base"])
        if self.scrolling:  # pasek przewijania
            n, track = len(self.owner.values), self.rows * self.item_h
            thumb = max(px(28), int(track * self.rows / n))
            y = self.margin + px(1) + int((track - thumb) * self.top / (n - self.rows))
            draw_round(c, self.w - self.margin - px(6), y + px(2), self.w - self.margin - px(3), y + thumb - px(2),
                       px(2), p.muted, tag="sbar")

    def _index_at(self, y: int) -> int:
        pos = (y - self.margin - px(1)) // self.item_h
        return int(self.top + pos) if 0 <= pos < self.rows else -1

    def _key_move(self, delta: int) -> None:
        n = len(self.owner.values)
        if n == 0:
            return
        cur = self.hover if self.hover >= 0 else (self.owner.index if delta > 0 else n)
        if self.hover < 0 and 0 <= self.owner.index < n and abs(delta) == 1:
            cur = self.owner.index - delta  # pierwszy klawisz ustawia podświetlenie na bieżącej pozycji
        new = max(0, min(n - 1, cur + delta))
        if new < self.top:
            self.top = new
        elif new >= self.top + self.rows:
            self.top = new - self.rows + 1
        self._icon = None
        self.hover = new
        self._draw()

    def _key_choose(self) -> None:
        i = self.hover
        if 0 <= i < len(self.owner.values):
            self.close()
            self.owner.select(i, notify=True)

    def _wheel(self, direction: int) -> None:
        if not self.scrolling:
            return
        top = max(0, min(self.top + direction, len(self.owner.values) - self.rows))
        if top != self.top:
            self.top = top
            self.hover = -2
            self._draw()

    _icon = None  # ikona pod kursorem: "trash", "edit" albo None
    _GLYPHS = {"trash": ("\ue74d", "\u2715"), "edit": ("\ue70f", "\u270e")}

    def _slots(self, i: int) -> dict:
        """Położenia ikon przy pozycji i (od prawej: kosz, potem ołówek; bez kosza ołówek jest skrajny)."""
        x = self.w - self.margin - self.sb - px(34)
        slots = {}
        if i in self.trash:
            slots["trash"] = x
            x -= px(34)
        if i in self.edit:
            slots["edit"] = x
        return slots

    def _icon_at(self, i: int, x: int):
        for name, x0 in self._slots(i).items():
            if x0 <= x < x0 + px(34):
                return name
        return None

    _tip_win = None
    _tip_job = None

    def _tip_hide(self) -> None:
        if self._tip_job is not None:
            try:
                self.after_cancel(self._tip_job)
            except tk.TclError:
                pass
            self._tip_job = None
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except tk.TclError:
                pass
            self._tip_win = None

    def _tip_show(self, x: int, y: int, text: str) -> None:
        self._tip_job = None
        if self._closed or self._tip_win is not None:
            return
        p = self.owner.pal
        win = tk.Toplevel(self)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        tk.Label(win, text=text, background=p.flyout, foreground=p.fg, font=theme.F["small"], borderwidth=1,
                 relief="solid", padx=px(8), pady=px(4)).pack()
        win.geometry(f"+{x}+{y}")
        self._tip_win = win

    def _motion(self, e) -> None:
        i = self._index_at(e.y)
        icon = self._icon_at(i, e.x)
        if icon != self._icon:
            self._icon = icon
            self.hover = -2  # wymusza przerysowanie
            self._tip_hide()
            text = getattr(self.owner, "trash_tip" if icon == "trash" else "edit_tip", "") if icon else ""
            if icon and text:
                self._tip_job = self.after(450, lambda: self._tip_show(e.x_root + px(12), e.y_root + px(20), text))
        self._set_hover(i)

    def _set_hover(self, i: int) -> None:
        if i != self.hover:
            self.hover = i
            self._draw()

    def _click(self, e) -> None:
        i = self._index_at(e.y)
        if i < 0:
            return
        icon = self._icon_at(i, e.x)
        if icon:
            action = (self.trash if icon == "trash" else self.edit)[i]
            self.close()
            self.owner.after(10, lambda: action(i))
            return
        self.close()
        self.owner.select(i, notify=True)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._tip_hide()
        self.owner._flyout = None
        for widget, seq, funcid in self._binds:
            try:
                widget.unbind(seq, funcid)
            except tk.TclError:
                pass
        if getattr(self.owner, "_reopen_focus", False):
            try:
                self.owner.focus_set()
            except tk.TclError:
                pass
            self.owner._reopen_focus = False
        hook = getattr(self.owner, "on_close", None)
        if hook:  # z opóźnieniem, aby najpierw obsłużyć ewentualny wybór pozycji
            try:
                self.owner.after(60, hook)
            except tk.TclError:
                pass
        try:
            self.destroy()
        except tk.TclError:
            pass


class FSelect(tk.Canvas):
    def __init__(self, parent, pal: theme.Palette, values: Sequence[str], index: int = 0,
                 on_change: Optional[Callable[[int], None]] = None, bg: Optional[str] = None, width: int = 240):
        super().__init__(parent, width=px(width), height=px(34), background=bg or pal.card,
                         highlightthickness=0, borderwidth=0, cursor="hand2")
        self.pal, self.values, self.index, self.on_change = pal, list(values), index, on_change
        self._hover, self._state, self._flyout = False, "normal", None
        self.on_close: Optional[Callable[[], None]] = None
        self.emphasis: tuple = ()  # indeksy pozycji wyróżnionych na liście
        self.trash: dict = {}  # indeks pozycji -> funkcja usuwająca (ikona kosza na liście)
        self.trash_tip = ""  # podpowiedź przy ikonie kosza
        self.dot_colors: list = []  # kolory kropek przed pozycjami (kolekcje); None = bez kropki
        self.type_ids: list = []  # identyfikatory typów punktów: ikona typu przed pozycją (None = bez ikony)
        self.edit: dict = {}  # indeks pozycji -> funkcja edytująca (ikona ołówka na liście)
        self.edit_tip = ""
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<Button-1>", lambda e: self.open())
        self.bind("<Configure>", lambda e: self._paint())
        attach_focus(self, self._paint, lambda: self.open(by_key=True))
        self.bind("<Down>", lambda e: self.open(by_key=True))

    def _set_hover(self, v: bool) -> None:
        self._hover = v
        self._paint()

    def _paint(self) -> None:
        p = self.pal
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4:
            w, h = int(self.cget("width")), int(self.cget("height"))
        disabled = self._state == "disabled"
        fill = p.bg if disabled else (p.ctrl_hover if self._hover else p.ctrl)
        draw_round(self, 0, 0, w, h, px(4), fill, p.ctrl_border)
        text = self.values[self.index] if 0 <= self.index < len(self.values) else ""
        fg = p.muted if disabled else p.fg
        tx = px(12)
        dot = self.dot_colors[self.index] if 0 <= self.index < len(self.dot_colors) else None
        if dot:
            self.create_image(tx, h // 2, anchor="w", image=color_dot_image(p, dot, False, px(10), 0))
            tx += px(20)
        tid = self.type_ids[self.index] if 0 <= self.index < len(self.type_ids) else None
        if tid is not None:
            from . import typeicons  # import leniwy: typeicons korzysta z tego modułu

            self.create_image(tx, h // 2, anchor="w", image=typeicons.type_dot_image(TYPE_ICON_BG, px(22), tid))
            tx += px(30)
        self.create_text(tx, h // 2, text=text, anchor="w", fill=fg, font=theme.F["base"], width=w - px(46) - (tx - px(12)))
        draw_chevron(self, w - px(18), h // 2, False, fg)
        draw_focus_ring(self, w, h, px(4), p.fg)

    def open(self, by_key: bool = False) -> None:
        if self._state == "disabled" or not self.values:
            return
        if self._flyout is not None:
            self._flyout.close()
            return
        self._reopen_focus = by_key  # otwarte z klawiatury: po zamknięciu listy fokus wraca do pola
        self._flyout = _Flyout(self)

    def select(self, i: int, notify: bool = False) -> None:
        changed = i != self.index
        self.index = i
        self._paint()
        if notify and changed and self.on_change:
            self.on_change(i)

    def current(self, i: Optional[int] = None) -> int:
        if i is not None:
            self.select(i)
        return self.index

    def set_values(self, values: Sequence[str], index: int = 0) -> None:
        self.values = list(values)
        self.index = index
        self._paint()

    def configure(self, cnf=None, **kw):  # type: ignore[override]
        if cnf:
            kw.update(cnf)
        if "state" in kw:
            self._state = "disabled" if kw.pop("state") == "disabled" else "normal"
            self._paint()
        if kw:
            super().configure(**kw)

    config = configure


# ----------------------------------------------------------------------
# pole tekstowe
# ----------------------------------------------------------------------
_FALLBACK_LABELS = {"ctx_cut": "Cut", "ctx_copy": "Copy", "ctx_paste": "Paste", "ctx_select_all": "Select all"}
translate: Callable[[str], str] = lambda key: _FALLBACK_LABELS.get(key, key)  # podmieniane przez aplikację (język)
_text_menu: dict = {"anchor": None}


def _close_text_menu() -> bool:
    a, _text_menu["anchor"] = _text_menu["anchor"], None
    if a is None:
        return False
    was_open = False
    try:
        fly = getattr(a, "_flyout", None)
        if fly is not None:
            fly.close()
            was_open = True
        a.destroy()
    except tk.TclError:
        pass
    return was_open


def attach_text_menu(widget: tk.Misc, pal: theme.Palette) -> None:
    """Menu prawego przycisku pola tekstowego (tk.Entry lub tk.Text): Wytnij, Kopiuj, Wklej, Zaznacz wszystko.
    Pokazuje tylko pozycje, które mają sens: bez zaznaczenia nie ma Wytnij/Kopiuj, w polu tylko do odczytu nie ma
    Wytnij/Wklej."""
    is_text = isinstance(widget, tk.Text)
    widget._menu_active = False
    widget.configure(exportselection=False)  # zaznaczenie zostaje po przejęciu fokusu przez menu
    overlay: list = [None]
    if is_text:
        try:  # zaznaczenie widoczne także bez fokusu (gdy otwarte jest menu)
            widget.configure(inactiveselectbackground=widget.cget("selectbackground"))
        except tk.TclError:
            pass

    def drop_overlay() -> None:
        if overlay[0] is not None:
            try:
                overlay[0].destroy()
            except tk.TclError:
                pass
            overlay[0] = None

    def show_overlay(rng) -> None:
        """tk.Entry bez fokusu nie rysuje zaznaczenia – na czas menu pokazuje je nakładka z zaznaczonym tekstem."""
        drop_overlay()
        if rng is None or is_text:
            return
        try:
            first, last = rng
            font = tkfont.Font(root=widget, font=widget.cget("font"))
            text = widget.get()
            scroll = widget.xview()[0] * font.measure(text)
            x0 = int(font.measure(text[:first]) - scroll) + 1  # 1 px: wewnętrzny margines pola
            wd = font.measure(text[first:last])
            vis0, vis1 = max(x0, 0), min(x0 + wd, widget.winfo_width())
            if vis1 <= vis0:
                return
            lh = font.metrics("linespace")
            lab = tk.Label(widget, text=text[first:last], font=font, borderwidth=0, padx=0, pady=0,
                           background=widget.cget("selectbackground"), foreground=widget.cget("selectforeground"))
            lab.place(x=x0, y=max((widget.winfo_height() - lh) // 2, 0), height=lh, width=wd)
            overlay[0] = lab
        except (tk.TclError, IndexError, TypeError):
            pass

    def has_selection() -> bool:
        try:
            return bool(widget.tag_ranges("sel")) if is_text else bool(widget.selection_present())
        except tk.TclError:
            return False

    def select_all() -> None:
        if is_text:
            widget.tag_add("sel", "1.0", "end-1c")
        else:
            widget.select_range(0, "end")
            widget.icursor("end")

    def open_menu_at(e) -> None:
        editable = str(widget.cget("state")) == "normal"
        sel = has_selection()
        sel_range = None
        if sel and not is_text:
            sel_range = (widget.index("sel.first"), widget.index("sel.last"))

        def restore() -> None:
            """Po zamknięciu menu pole znów ma fokus i zaznaczenie sprzed kliknięcia."""
            widget._menu_active = False
            drop_overlay()
            if not widget.winfo_exists():
                return
            widget.focus_set()
            if sel_range is not None:
                widget.select_range(*sel_range)

        def act(fn: Callable[[], None]) -> Callable[[], None]:
            def run() -> None:
                if not widget.winfo_exists():
                    return
                restore()
                fn()
            return run

        def paste() -> None:
            if sel_range is not None:
                widget.icursor(sel_range[0])  # wklejenie zastępuje zaznaczenie w jego miejscu
            widget.event_generate("<<Paste>>")

        items = []
        if editable and sel:
            items.append((translate("ctx_cut"), act(lambda: widget.event_generate("<<Cut>>"))))
        if sel:
            items.append((translate("ctx_copy"), act(lambda: widget.event_generate("<<Copy>>"))))
        if editable:
            items.append((translate("ctx_paste"), act(paste)))
        items.append((translate("ctx_select_all"), act(select_all)))
        top = widget.winfo_toplevel()
        was_open = _close_text_menu()
        widget._menu_active = True  # pole nie może uznać utraty fokusu za koniec edycji

        def show() -> None:
            if not widget.winfo_exists():
                return
            anchor = tk.Frame(top, width=1, height=1, background=pal.bg)
            _text_menu["anchor"] = anchor
            anchor.pal = pal  # open_menu traktuje kotwicę jak listę wyboru
            anchor.place(x=e.x_root - top.winfo_rootx(), y=e.y_root - top.winfo_rooty())
            top.update_idletasks()
            open_menu(anchor, [label for label, _ in items], lambda i: widget.after(20, items[i][1]))
            show_overlay(sel_range)

            def closed() -> None:
                anchor.destroy()
                widget.after(150, lambda: restore() if widget.winfo_exists() and widget._menu_active else None)
            anchor.on_close = closed

        widget.focus_set()
        if was_open:  # zamknięcie poprzedniego menu wywołuje zdarzenia, które zamknęłyby też nowe
            widget.after(120, show)
        else:
            show()

    widget.bind("<Button-3>", open_menu_at, add="+")


def attach_clear_button(entry: tk.Entry, pal: theme.Palette) -> None:
    """Przycisk × wewnątrz zwykłego tk.Entry (np. edytora komórki): widoczny, gdy pole nie jest puste."""
    var = tk.StringVar(master=entry, value=entry.get())
    entry.configure(textvariable=var)
    icons = bool(theme.ICON_FAMILY)
    btn = tk.Label(entry, text="\ue711" if icons else "×", font=theme.F["icon"] if icons else theme.F["base"],
                   background=entry.cget("background"), foreground=pal.muted, cursor="hand2", borderwidth=0, padx=px(4))
    btn.bind("<Enter>", lambda e: btn.configure(foreground=pal.fg))
    btn.bind("<Leave>", lambda e: btn.configure(foreground=pal.muted))
    btn.bind("<Button-1>", lambda e: (var.set(""), entry.focus_set()))

    def sync(*_a) -> None:
        try:
            if var.get():
                btn.place(relx=1.0, x=-px(2), rely=0.5, anchor="e")
            else:
                btn.place_forget()
        except tk.TclError:
            pass

    var.trace_add("write", sync)
    sync()


class FEntry(tk.Canvas):
    def __init__(self, parent, pal: theme.Palette, textvariable: Optional[tk.StringVar] = None,
                 width: int = 260, bg: Optional[str] = None, show: str = "", clearable: bool = True):
        super().__init__(parent, width=px(width), height=px(36), background=bg or pal.card,
                         highlightthickness=0, borderwidth=0)
        self.pal, self._focus = pal, False
        self._shape = RoundRect(self, px(4), pal.input_fill, pal.ctrl_border)
        # linia akcentu przy fokusie – stały element, tylko pokazywany/ukrywany i przesuwany
        self._focus_line = self.create_line(0, 0, 0, 0, fill=pal.accent, width=px(2), state="hidden", tags="bg")
        self.entry = tk.Entry(self, textvariable=textvariable, relief="flat", borderwidth=0, highlightthickness=0,
                              background=pal.input_fill, foreground=pal.fg, insertbackground=pal.fg,
                              selectbackground=pal.accent, selectforeground=pal.accent_fg, font=theme.F["base"], show=show)
        self._win = self.create_window(px(10), px(18), anchor="w", window=self.entry)
        self._width = 0
        attach_text_menu(self.entry, pal)
        # przycisk × czyszczący pole (jak w wyszukiwarce); nie w polach haseł i w bardzo wąskich
        self._var = textvariable if textvariable is not None else tk.StringVar()
        self.entry.configure(textvariable=self._var)
        self._clear = clearable and not show and width >= 120
        self._xhover, self._xbg = False, None
        icons = bool(theme.ICON_FAMILY)
        self._x = self.create_text(0, px(18), text="\ue711" if icons else "×", fill=pal.muted,
                                   font=theme.F["icon"] if icons else theme.F["base"], state="hidden")
        if self._clear:
            self._var.trace_add("write", lambda *a: self._sync())
            self.bind("<Motion>", self._x_motion, add="+")
            self.bind("<Leave>", lambda e: self._x_set(False), add="+")
            self._sync()
        self.entry.bind("<FocusIn>", lambda e: self._set_focus(True))
        self.entry.bind("<FocusOut>", lambda e: self._set_focus(False))
        self.bind("<Configure>", self._on_configure)
        self.bind("<Button-1>", self._click)

    def _set_focus(self, v: bool) -> None:
        self._focus = v
        self.itemconfigure(self._focus_line, state="normal" if v else "hidden")

    def _on_configure(self, e) -> None:
        if e.width != self._width:
            self._width = e.width
            self.itemconfigure(self._win, width=max(e.width - px(20) - (px(24) if self._clear else 0), 10))
        self._shape.resize(e.width, e.height)
        self.coords(self._focus_line, px(3), e.height - 1, e.width - px(3), e.height - 1)
        self.coords(self._x, e.width - px(20), e.height // 2)
        self.tag_raise(self._x)

    def _sync(self) -> None:
        try:
            self.itemconfigure(self._x, state="normal" if self._var.get() else "hidden")
        except tk.TclError:
            pass

    def _over_x(self, e) -> bool:
        return self._clear and bool(self._var.get()) and e.x >= self.winfo_width() - px(38)

    def _x_motion(self, e) -> None:
        self._x_set(self._over_x(e))

    def _x_set(self, on: bool) -> None:
        """Wyróżnienie przycisku × po najechaniu: zaokrąglone tło i kursor „rączka”."""
        try:
            if self._xbg is not None:
                self.delete(self._xbg)
                self._xbg = None
            if on and self._var.get():
                w, h, s = self.winfo_width(), self.winfo_height(), px(26)
                x0, y0 = w - px(20) - s // 2, h // 2 - s // 2
                draw_round(self, x0, y0, x0 + s, y0 + s, px(4), self.pal.nav_sel, tag="xbg")
                self._xbg = "xbg"
                self.tag_lower("xbg", self._x)
                self.itemconfigure(self._x, fill=self.pal.fg)
            else:
                self.itemconfigure(self._x, fill=self.pal.muted)
            self.configure(cursor="hand2" if on else "")
        except tk.TclError:
            pass

    def _click(self, e) -> None:
        if self._over_x(e):
            self._var.set("")
            self._x_set(False)
        self.entry.focus_set()

    def focus_set(self) -> None:  # type: ignore[override]
        self.entry.focus_set()

    def set_enabled(self, enabled: bool) -> None:
        """Wyłączone pole jest wyszarzone i nie przyjmuje wpisywania."""
        p = self.pal
        self.entry.configure(state="normal" if enabled else "disabled", disabledforeground=p.muted,
                             disabledbackground=p.input_fill)
        self.configure(cursor="" if enabled else "arrow")


class FSearch(FEntry):
    """Pole wyszukiwania jak w Windows 11: lupa po lewej, przycisk czyszczenia (×) wewnątrz pola po prawej."""

    def __init__(self, parent, pal: theme.Palette, textvariable: tk.StringVar, width: int = 280,
                 bg: Optional[str] = None, placeholder: str = ""):
        self._hint = None
        super().__init__(parent, pal, textvariable, width=width, bg=bg)
        if placeholder:
            # podpowiedź w pustym polu: etykieta nad polem tekstowym (okna osadzone zasłaniają zwykłe elementy płótna)
            label = tk.Label(self, text=placeholder, background=pal.input_fill, foreground=pal.muted,
                             font=theme.F["base"], anchor="w", cursor="xterm")
            label.bind("<Button-1>", lambda e: self.entry.focus_set())
            # podpowiedź leży nad polem – prawy przycisk też ma otwierać menu (Wklej w pustym polu)
            label.bind("<Button-3>", lambda e: self.entry.event_generate("<Button-3>", rootx=e.x_root, rooty=e.y_root))
            self._hint = self.create_window(px(36) + 2, px(18), anchor="w", window=label,
                                            state="hidden" if textvariable.get() else "normal")
        icons = bool(theme.ICON_FAMILY)
        font = theme.F["icon"] if icons else theme.F["base"]
        self._lupe = self.create_text(px(18), px(18), text="" if icons else "⌕", fill=pal.muted, font=font)
        self.coords(self._win, px(36), px(18))

    def _sync(self) -> None:
        try:
            super()._sync()
            if self._hint is not None:
                self.itemconfigure(self._hint, state="hidden" if self._var.get() else "normal")
        except tk.TclError:
            pass

    def _on_configure(self, e) -> None:
        if e.width != self._width:
            self._width = e.width
            self.itemconfigure(self._win, width=max(e.width - px(36) - px(40), 10))
        self._shape.resize(e.width, e.height)
        self.coords(self._focus_line, px(3), e.height - 1, e.width - px(3), e.height - 1)
        self.coords(self._x, e.width - px(20), e.height // 2)
        self.coords(self._lupe, px(18), e.height // 2)
        if self._hint is not None:
            self.coords(self._hint, px(36) + 2, e.height // 2)
            self.itemconfigure(self._hint, width=max(e.width - px(36) - px(40), 10))
        for item in (self._lupe, self._x):
            self.tag_raise(item)


class FScrollbar(tk.Canvas):
    """Cienki suwak jak w ustawieniach Windows 11: w spoczynku wąska linia, po najechaniu myszą pogrubia się.

    Ma ten sam interfejs co ttk.Scrollbar (``set(lo, hi)`` i wywołanie ``command``), więc zastępuje go wszędzie."""

    def __init__(self, parent, pal: theme.Palette, orient: str = "vertical", command: Optional[Callable] = None,
                 bg: Optional[str] = None):
        self.vertical = orient == "vertical"
        thick = px(14)
        super().__init__(parent, background=bg or pal.bg, highlightthickness=0, borderwidth=0,
                         width=thick if self.vertical else 1, height=1 if self.vertical else thick)
        self.pal, self.command = pal, command
        self.lo, self.hi = 0.0, 1.0
        self._hover = self._drag = False
        self._grab = 0.0
        self.bind("<Configure>", lambda e: self._paint())
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._release)

    def set(self, lo, hi) -> None:
        self.lo, self.hi = float(lo), float(hi)
        self._paint()

    def get(self) -> tuple[float, float]:
        return self.lo, self.hi

    def _set_hover(self, v: bool) -> None:
        self._hover = v
        self._paint()

    def _length(self) -> int:
        return max(self.winfo_height() if self.vertical else self.winfo_width(), 1)

    def _thumb(self) -> tuple[int, int]:
        n = self._length()
        size = max(int(n * (self.hi - self.lo)), px(28))
        size = min(size, n)
        start = int((n - size) * (self.lo / max(1.0 - (self.hi - self.lo), 1e-9))) if self.hi - self.lo < 1 else 0
        return start, start + size

    def _paint(self) -> None:
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 4 or self.hi - self.lo >= 1.0:
            return
        p = self.pal
        a, b = self._thumb()
        wide = self._hover or self._drag
        t = px(7) if wide else px(4)
        color = p.muted if wide else p.check_border
        if self.vertical:
            x0 = (w - t) // 2
            self.create_line(w // 2, 0, w // 2, h, fill=p.border, tags="track")  # delikatny tor: widać, że jest co przewijać
            draw_round(self, x0, a, x0 + t, b, t // 2, color, tag="thumb")
        else:
            y0 = (h - t) // 2
            self.create_line(0, h // 2, w, h // 2, fill=p.border, tags="track")
            draw_round(self, a, y0, b, y0 + t, t // 2, color, tag="thumb")

    def _pos(self, e) -> int:
        return e.y if self.vertical else e.x

    def _press(self, e) -> None:
        a, b = self._thumb()
        pos = self._pos(e)
        if a <= pos <= b:
            self._drag, self._grab = True, pos - a
            self._paint()
        elif self.command:  # kliknięcie w tor: przewiń o stronę
            self.command("scroll", -1 if pos < a else 1, "pages")

    def _motion(self, e) -> None:
        if not self._drag or not self.command:
            return
        a, b = self._thumb()
        free = max(self._length() - (b - a), 1)
        frac = (self._pos(e) - self._grab) / free
        frac = min(max(frac, 0.0), 1.0)
        self.command("moveto", frac * (1.0 - (self.hi - self.lo)))

    def _release(self, _e) -> None:
        self._drag = False
        self._paint()


# ----------------------------------------------------------------------
# pasek postępu
# ----------------------------------------------------------------------
class FProgress(tk.Canvas):
    def __init__(self, parent, pal: theme.Palette, bg: Optional[str] = None):
        super().__init__(parent, height=px(8), background=bg or pal.card, highlightthickness=0, borderwidth=0)
        self.pal, self._value, self._indeterminate, self._pos, self._job = pal, 0.0, False, 0.0, None
        self.bind("<Configure>", lambda e: self._paint())
        self.bind("<Destroy>", lambda e: self.stop() if e.widget is self else None)

    def set(self, frac: float) -> None:
        self.stop()
        self._value = max(0.0, min(frac, 1.0))
        self._paint()

    def start(self) -> None:
        if self._job is None:
            self._indeterminate = True
            self._tick()

    def stop(self) -> None:
        self._indeterminate = False
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def is_indeterminate(self) -> bool:
        return self._indeterminate

    def _tick(self) -> None:
        self._pos = (self._pos + 0.018) % 1.4
        self._paint()
        self._job = self.after(25, self._tick)

    def _paint(self) -> None:
        p = self.pal
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4:
            return
        y, t = h // 2, max(px(4), 2)
        self.create_line(t // 2, y, w - t // 2, y, fill=p.track, width=t, capstyle="round")
        if self._indeterminate:
            seg = w * 0.3
            x0 = max((self._pos - 0.3) * w, 0)
            x1 = min(self._pos * w, w)
            if x1 - x0 > t:
                self.create_line(x0 + t // 2, y, x1 - t // 2, y, fill=p.accent, width=t, capstyle="round")
        elif self._value > 0:
            x1 = max(self._value * w, t)
            self.create_line(t // 2, y, x1 - t // 2, y, fill=p.accent, width=t, capstyle="round")


# ----------------------------------------------------------------------
# odnośnik (bez podkreślenia, z zaokrąglonym tłem po najechaniu)
# ----------------------------------------------------------------------
class FLink(tk.Canvas):
    def __init__(self, parent, pal: theme.Palette, text: str, url: Optional[str] = None,
                 command: Optional[Callable] = None, bg: Optional[str] = None):
        self.pal, self.text, self.url, self.command, self._hover = pal, text, url, command, False
        font = theme.F["base"]
        super().__init__(parent, width=font.measure(text) + px(20), height=px(32), background=bg or pal.card,
                         highlightthickness=0, borderwidth=0, cursor="hand2")
        self._font = font
        self.bind("<Enter>", lambda e: self._set(True))
        self.bind("<Leave>", lambda e: self._set(False))
        self.bind("<Button-1>", lambda e: self._open())
        self.bind("<Configure>", lambda e: self._paint())
        attach_focus(self, self._paint, self._open)

    def _set(self, v: bool) -> None:
        self._hover = v
        self._paint()

    def set_text(self, text: str) -> None:
        self.text = text
        super().configure(width=self._font.measure(text) + px(20))
        self._paint()

    def _open(self) -> None:
        if self.command:
            self.command()
        elif self.url:
            webbrowser.open(self.url)

    def _paint(self) -> None:
        p = self.pal
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4:
            w, h = int(self.cget("width")), int(self.cget("height"))
        if self._hover:
            draw_round(self, 0, 0, w, h, px(4), p.ctrl_hover if p.name == "dark" else p.nav_hover)
        self.create_text(w // 2, h // 2, text=self.text, fill=p.accent, font=self._font)
        draw_focus_ring(self, w, h, px(4), p.fg)


class FImageLink(tk.Canvas):
    """Klikalny obrazek (np. logo) z zaokrąglonym tłem po najechaniu."""

    def __init__(self, parent, pal: theme.Palette, image: tk.PhotoImage, url: str, bg: Optional[str] = None):
        pad = px(10)
        super().__init__(parent, width=image.width() + 2 * pad, height=image.height() + 2 * pad,
                         background=bg or pal.card, highlightthickness=0, borderwidth=0, cursor="hand2")
        self.pal, self.image, self.url, self.pad, self._hover = pal, image, url, pad, False
        self.bind("<Enter>", lambda e: self._set(True))
        self.bind("<Leave>", lambda e: self._set(False))
        self.bind("<Button-1>", lambda e: webbrowser.open(self.url))
        self.bind("<Configure>", lambda e: self._paint())
        attach_focus(self, self._paint, lambda: webbrowser.open(self.url))

    def _set(self, v: bool) -> None:
        self._hover = v
        self._paint()

    def _paint(self) -> None:
        p = self.pal
        self.delete("all")
        w, h = int(self.cget("width")), int(self.cget("height"))
        if self._hover:
            draw_round(self, 0, 0, w, h, px(6), p.ctrl_hover if p.name == "dark" else p.nav_hover)
        self.create_image(w // 2, h // 2, image=self.image)
        draw_focus_ring(self, w, h, px(6), p.fg)


# ----------------------------------------------------------------------
# pozycja paska bocznego
# ----------------------------------------------------------------------
class NavItem(tk.Canvas):
    def __init__(self, parent, pal: theme.Palette, key: str, text: str, command: Callable,
                 icon: str = "", indent: int = 0, chevron: str = ""):
        super().__init__(parent, height=px(40), background=pal.bg, highlightthickness=0, borderwidth=0, cursor="hand2")
        self.pal, self.key, self.text, self.icon = pal, key, text, icon
        self.indent, self.chevron, self.selected, self._hover = indent, chevron, False, False
        self.bind("<Button-1>", lambda e: command())
        self.bind("<Enter>", lambda e: self._set(True))
        self.bind("<Leave>", lambda e: self._set(False))
        self.bind("<Configure>", lambda e: self._paint())
        attach_focus(self, self._paint, command)

    def _set(self, v: bool) -> None:
        self._hover = v
        self._paint()

    def set_selected(self, v: bool) -> None:
        self.selected = v
        self._paint()

    def set_chevron(self, text: str) -> None:
        self.chevron = text
        self._paint()

    def _paint(self) -> None:
        p = self.pal
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4:
            return
        if self.selected or self._hover:
            draw_round(self, 0, 0, w, h, px(5), p.nav_sel if self.selected else p.nav_hover)
        if self.selected:
            draw_round(self, 0, h // 2 - px(8), px(3), h // 2 + px(8), px(2), p.accent, tag="bar")
        x = px(16) + px(self.indent)
        if theme.ICON_FAMILY:
            self.create_text(x + px(10), h // 2, text=self.icon, fill=p.fg, font=theme.F["icon"])
        x += px(34)
        self.create_text(x, h // 2, text=self.text, fill=p.fg, font=theme.F["base"], anchor="w")
        if self.chevron:
            draw_chevron(self, w - px(20), h // 2, self.chevron == "up", p.muted)
        draw_focus_ring(self, w, h, px(5), p.fg)


# ----------------------------------------------------------------------
# przycisk z ikoną i menu podręczne
# ----------------------------------------------------------------------
class FIconButton(FButton):
    """Mały przycisk z ikoną (glif Segoe Fluent Icons; bez czcionki ikon – tekst zastępczy) i podpowiedzią."""

    def __init__(self, parent, pal: theme.Palette, glyph: str, fallback: str, command: Optional[Callable] = None,
                 bg: Optional[str] = None, tip: str = ""):
        super().__init__(parent, pal, glyph if theme.ICON_FAMILY else fallback, command, bg=bg, subtle=True)
        if theme.ICON_FAMILY:
            self._font = theme.F["icon"]
        self.configure(width=px(46))
        self._tip, self._tip_win, self._tip_job = tip, None, None
        self.bind("<Enter>", self._tip_schedule, add="+")
        self.bind("<Leave>", self._tip_hide, add="+")
        self.bind("<ButtonPress-1>", self._tip_hide, add="+")
        self._paint()

    def _tip_schedule(self, _e=None) -> None:
        if self._tip and self._tip_job is None:
            self._tip_job = self.after(500, self._tip_show)

    def _tip_show(self) -> None:
        self._tip_job = None
        if self._tip_win is not None or not self._tip:
            return
        win = tk.Toplevel(self)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        p = self.pal
        tk.Label(win, text=self._tip, background=p.flyout, foreground=p.fg, font=theme.F["small"],
                 borderwidth=1, relief="solid", padx=px(8), pady=px(4)).pack()
        win.geometry(f"+{self.winfo_rootx()}+{self.winfo_rooty() + self.winfo_height() + px(4)}")
        self._tip_win = win

    def _tip_hide(self, _e=None) -> None:
        if self._tip_job is not None:
            try:
                self.after_cancel(self._tip_job)
            except tk.TclError:
                pass
            self._tip_job = None
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except tk.TclError:
                pass
            self._tip_win = None


def open_menu(anchor: tk.Widget, values: Sequence[str], on_pick: Callable[[int], None],
              emphasis: tuple = (), trash: Optional[dict] = None, trash_tip: str = "",
              edit: Optional[dict] = None, edit_tip: str = "", dot_colors: Optional[list] = None) -> None:
    """Otwiera listę rozwijaną (jak w Ustawieniach) pod dowolnym widżetem; ``on_pick`` dostaje indeks pozycji."""
    if getattr(anchor, "_flyout", None) is not None:
        return
    anchor.values = list(values)
    anchor.index = -1
    anchor.emphasis = emphasis
    anchor.trash = trash or {}
    anchor.trash_tip = trash_tip
    anchor.edit = edit or {}
    anchor.dot_colors = dot_colors or []
    anchor.edit_tip = edit_tip
    anchor._flyout = None
    anchor.on_close = None
    anchor.select = lambda i, notify=False: on_pick(i)
    anchor._flyout = _Flyout(anchor)
