"""Wyszukiwanie adresów (Nominatim / OpenStreetMap) – bez dodatkowych zależności.

Zasady użycia Nominatim: identyfikujący User-Agent i najwyżej jedno zapytanie na sekundę, dlatego wyszukiwanie
uruchamia się dopiero po zatwierdzeniu (Enter / przycisk), a nie przy każdym znaku."""
from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request
from typing import Optional

from . import __version__

BASE = "https://nominatim.openstreetmap.org"
USER_AGENT = f"AutoMapaAndroidManager/{__version__} (desktop favorites editor)"
_lock = threading.Lock()
_next = [0.0]  # najwcześniejszy moment następnego zapytania (limit: jedno na sekundę)


def _get(path: str, params: dict, timeout: float):
    with _lock:  # rezerwacja terminu: równoległe zapytania ustawiają się w kolejce zamiast mijać w odliczaniu
        now = time.monotonic()
        start = max(now, _next[0])
        _next[0] = start + 1.0
    if start > now:
        time.sleep(start - now)
    url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "pl,en"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def search(query: str, limit: int = 8) -> list[dict]:
    """Zwraca listę ``{"name", "lat", "lon"}``; OSError / ValueError przy błędzie sieci lub odpowiedzi."""
    data = _get("search", {"q": query, "format": "jsonv2", "limit": limit, "addressdetails": 1}, 12)
    return [{"name": d.get("display_name", ""), "short": _short(d) or d.get("display_name", ""),
             "lat": float(d["lat"]), "lon": float(d["lon"])} for d in data]


def _short(d: dict) -> str:
    """Krótki adres „ulica numer, miejscowość” z odpowiedzi Nominatim (pusty, gdy brak szczegółów)."""
    a = d.get("address") or {}
    street = " ".join(x for x in (a.get("road") or a.get("pedestrian") or a.get("footway"),
                                  a.get("house_number")) if x)
    town = a.get("city") or a.get("town") or a.get("village") or a.get("municipality") or ""
    return ", ".join(x for x in (street, town) if x)


def reverse(lat: float, lon: float) -> Optional[str]:
    """Adres dla współrzędnych w postaci „ulica numer, miejscowość”; None, gdy się nie uda."""
    try:
        d = _get("reverse", {"lat": f"{lat:.6f}", "lon": f"{lon:.6f}", "format": "jsonv2", "zoom": 18,
                             "addressdetails": 1}, 6)
    except (OSError, ValueError):
        return None
    return _short(d) or d.get("display_name") or None
