"""Model edycji pliku ulubionych default.fav.xml (kolekcje, punkty, typy) i eksport do CSV.

Edytujemy bezpośrednio drzewo XML (``favorites.parse_xml``), więc wszystko, czego użytkownik nie zmienia
(kolory kolekcji, listy „ostatnie”, nieznane atrybuty), zapisuje się bez zmian.
"""
from __future__ import annotations

import copy
import csv
import random
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from . import favorites

TYPE_OTHER = 63
KNOWN_TYPES = [1, 2, 3, 4, 5, 6, 7, 8, TYPE_OTHER]
DEFAULT_COLLECTION = "Moje ulubione"
# Kolory kolekcji: atrybut color_set to indeks z predefiniowanej palety AutoMapy (kolejność jak w oknie wyboru).
COLLECTION_COLORS = ["#79ab25", "#3994ff", "#b44aed", "#ff39a4", "#ff3939",
                     "#4d6aa2", "#418071", "#806041", "#5bdfe5", "#ff851b"]
DEFAULT_COLOR_SET = 9  # domyślny kolor (kolekcja „Moje ulubione”)
FAV_NAME = "default.fav.xml"


def find_member(names) -> Optional[str]:
    """Wskazuje wpis default.fav.xml w archiwum: pełna kopia (AutoMapa/Data/...) albo częściowa (Data/...)."""
    norm = {n: re.sub(r"^(\./)+", "", n.replace("\\", "/")) for n in names}
    low = {n: v.lower() for n, v in norm.items()}
    for wanted in ("automapa/data/" + FAV_NAME, "data/" + FAV_NAME, FAV_NAME):
        for n, v in low.items():
            if v == wanted:
                return n
    for n, v in low.items():
        if v.endswith("/data/" + FAV_NAME):
            return n
    return None


class FavDoc:
    def __init__(self, root: ET.Element, source: str = ""):
        self.root = root
        self.source = source
        self.dirty = False
        # kolejność wierszy w tabeli jest stała od wczytania (zmiana kolekcji nie przestawia wierszy)
        self.rows: list[ET.Element] = [el for _, el in favorites._all_items(root)]

    @classmethod
    def from_text(cls, text: str, source: str = "") -> "FavDoc":
        return cls(favorites.parse_xml(text), source)

    # ---- kolekcje ---------------------------------------------------------
    def _collections(self) -> list[ET.Element]:
        return [c for c in self.root.findall("favorities") if favorites._items(c) is not None]

    def collection_labels(self) -> list[str]:
        """Nazwy kolekcji do list wyboru (powtórzone nazwy dostają numer, by dało się je rozróżnić)."""
        labels: list[str] = []
        for c in self._collections():
            name = c.get("collection_name") or DEFAULT_COLLECTION
            base, n = name, 2
            while name in labels:
                name = f"{base} ({n})"
                n += 1
            labels.append(name)
        return labels

    def collection_index(self, el: ET.Element) -> int:
        for i, c in enumerate(self._collections()):
            if any(x is el for x in favorites._items(c)):
                return i
        return 0

    @staticmethod
    def color_set_of(coll: ET.Element) -> int:
        v = coll.get("color_set", "")
        return int(v) if v.isdigit() and int(v) < len(COLLECTION_COLORS) else DEFAULT_COLOR_SET

    def collection_color_set(self, coll_index: int) -> int:
        return self.color_set_of(self._collections()[coll_index])

    def collection_color(self, coll_index: int) -> str:
        """Kolor kolekcji (#rrggbb) wg palety AutoMapy."""
        return COLLECTION_COLORS[self.collection_color_set(coll_index)]

    def suggest_color_set(self) -> int:
        """Pierwszy kolor palety nieużyty jeszcze przez żadną kolekcję (gdy wszystkie użyte – domyślny)."""
        used = {self.color_set_of(c) for c in self._collections()}
        return next((i for i in range(len(COLLECTION_COLORS)) if i not in used), DEFAULT_COLOR_SET)

    def update_collection(self, coll_index: int, name: Optional[str] = None,
                          color_set: Optional[int] = None) -> None:
        """Zmienia nazwę i/lub kolor kolekcji (nazwa kolekcji głównej pozostaje bez zmian)."""
        coll = self._collections()[coll_index]
        if name and not self.is_protected(coll_index) and coll.get("collection_name") != name:
            coll.set("collection_name", name)
            self.dirty = True
        if color_set is not None and coll.get("color_set") != str(color_set):
            coll.set("color_set", str(color_set))
            self.dirty = True

    def add_collection(self, name: str, color_set: Optional[int] = None) -> int:
        if color_set is None:
            color_set = self.suggest_color_set()
        used = {c.get("collection_id") for c in self.root.findall("favorities")}
        while True:
            cid = str(random.randint(100_000_000, 2_000_000_000))
            if cid not in used:
                break
        coll = ET.Element("favorities")
        for k, v in (("collection_id", cid), ("collection_name", name), ("color_set", str(color_set)),
                     ("collection_visibility", "1")):
            coll.set(k, v)
        box = ET.SubElement(coll, "favorities_items")
        box.set("sort_order", "0")
        box.set("size_hint", "0")
        rec = ET.SubElement(coll, "recent_favorities")
        rec.set("size_hint", "0")
        children = list(self.root)
        last = max((i for i, c in enumerate(children) if c.tag == "favorities"), default=len(children) - 1)
        self.root.insert(last + 1, coll)
        self.dirty = True
        return len(self._collections()) - 1

    def is_protected(self, coll_index: int) -> bool:
        """Kolekcja główna „Moje ulubione” (collection_id=0) nie może być usunięta."""
        c = self._collections()[coll_index]
        return c.get("collection_id") == "0" or (
            c.get("collection_id") is None and (c.get("collection_name") or DEFAULT_COLLECTION) == DEFAULT_COLLECTION)

    def collection_points(self, coll_index: int) -> list[ET.Element]:
        return list(favorites._items(self._collections()[coll_index]))

    def delete_collection(self, coll_index: int, move_to: Optional[int] = None) -> int:
        """Usuwa kolekcję. Punkty są przenoszone do ``move_to`` albo – gdy None – usuwane razem z nią.
        Zwraca liczbę przeniesionych/usuniętych punktów."""
        if self.is_protected(coll_index):
            raise ValueError("protected")
        colls = self._collections()
        coll = colls[coll_index]
        points = list(favorites._items(coll))
        target = colls[move_to] if move_to is not None else None
        if target is not None:
            if target is coll:
                raise ValueError("same")
            for el in points:
                favorites._items(coll).remove(el)
                favorites._items(target).append(el)
                self._touch(el)
            self.root.remove(coll)
        else:
            self.delete(points)
            self.root.remove(coll)
        self.dirty = True
        return len(points)

    @staticmethod
    def parse_coords(text: str) -> tuple[str, str]:
        """„szerokość, długość" -> (lat, lon) w formacie pliku; ValueError przy błędnych współrzędnych."""
        nums = re.findall(r"[-+]?\d+(?:[.,]\d+)?", text)
        if len(nums) != 2:
            raise ValueError("coords")
        lat, lon = (favorites.format_coord(n.replace(",", ".")) for n in nums)
        if not (-90 <= float(lat) <= 90 and -180 <= float(lon) <= 180):
            raise ValueError("coords")
        return lat, lon

    def add_point(self, name: str, coords: str, description: str = "", type_id: int = TYPE_OTHER,
                  coll_index: int = 0) -> ET.Element:
        """Dodaje nowy punkt. ``coords`` w formacie „szerokość, długość”; ValueError przy błędnych współrzędnych."""
        lat, lon = self.parse_coords(coords)
        used = {r.get("id") for r in self.rows}
        while True:
            pid = str(random.randint(100_000_000, 999_999_999))
            if pid not in used:
                break
        el = ET.Element("favorite")
        for k, v in (("type", str(type_id)), ("id", pid), ("is_with_star", "0"), ("name", name),
                     ("description", description), ("point_geo", f"{lon} {lat}"), ("locality", ""),
                     ("raw_street_name", ""), ("street_address", ""), ("street_address_source", ""),
                     ("time_stamp", str(int(time.time()))), ("analitys_type", "0")):
            el.set(k, v)
        colls = self._collections()
        favorites._items(colls[coll_index]).append(el)
        self.rows.append(el)
        if type_id != TYPE_OTHER:
            owner = self.type_owner(type_id, el)
            if owner is not None:
                self.set_type(owner, TYPE_OTHER)
        self.dirty = True
        return el

    def move_to(self, el: ET.Element, coll_index: int) -> None:
        colls = self._collections()
        if coll_index == self.collection_index(el):
            return
        for c in colls:
            box = favorites._items(c)
            if any(x is el for x in box):
                box.remove(el)
                break
        favorites._items(colls[coll_index]).append(el)
        self._touch(el)
        self.dirty = True

    @staticmethod
    def _touch(el: ET.Element) -> None:
        """Aktualizuje time_stamp zmienionego punktu. AutoMapa używa go przy synchronizacji (patrz Struktura.txt),
        więc punkt bez nowego znacznika czasu może zostać potraktowany jako niezmieniony."""
        el.set("time_stamp", str(int(time.time())))

    # ---- wartości pól -----------------------------------------------------
    @staticmethod
    def name_of(el: ET.Element) -> str:
        return el.get("name", "")

    @staticmethod
    def description_of(el: ET.Element) -> str:
        return el.get("description", "")

    @staticmethod
    def address_of(el: ET.Element) -> str:
        street = " ".join(x for x in (el.get("raw_street_name", ""), el.get("street_address", "")) if x)
        return ", ".join(x for x in (street, el.get("locality", "")) if x)

    @staticmethod
    def coords_of(el: ET.Element) -> str:
        geo = el.get("point_geo", "").split()
        return f"{geo[1]}, {geo[0]}" if len(geo) == 2 else ""

    @staticmethod
    def type_of(el: ET.Element) -> int:
        t = el.get("type", "")
        return int(t) if t.isdigit() else TYPE_OTHER

    def set_text(self, el: ET.Element, attr: str, value: str) -> None:
        if el.get(attr, "") != value:
            el.set(attr, value)
            self._touch(el)
            self.dirty = True

    def set_address(self, el: ET.Element, text: str) -> None:
        """Adres jest złożony z trzech pól pliku (ulica, numer, miejscowość); po edycji cały tekst trafia
        do ``street_address``, a pozostałe pola adresu są czyszczone."""
        if text == self.address_of(el):
            return
        el.set("street_address", text)
        for k in ("raw_street_name", "locality", "street_address_source"):
            el.set(k, "")
        self._touch(el)
        self.dirty = True

    def set_coords(self, el: ET.Element, text: str) -> None:
        nums = re.findall(r"[-+]?\d+(?:[.,]\d+)?", text)
        if len(nums) != 2:
            raise ValueError("coords")
        lat, lon = (favorites.format_coord(n.replace(",", ".")) for n in nums)
        if not (-90 <= float(lat) <= 90 and -180 <= float(lon) <= 180):
            raise ValueError("coords")
        value = f"{lon} {lat}"
        if el.get("point_geo", "") != value:
            el.set("point_geo", value)
            self._touch(el)
            self.dirty = True

    # ---- typy -------------------------------------------------------------
    def type_owner(self, type_id: int, exclude: ET.Element) -> Optional[ET.Element]:
        """Inny punkt o tym typie (typ 63 „Inne” może mieć wiele punktów)."""
        if type_id == TYPE_OTHER:
            return None
        return next((el for el in self.rows if el is not exclude and self.type_of(el) == type_id), None)

    def set_type(self, el: ET.Element, type_id: int) -> None:
        if self.type_of(el) != type_id:
            el.set("type", str(type_id))
            self._touch(el)
            self.dirty = True

    def known_types(self) -> list[int]:
        extra = sorted({self.type_of(el) for el in self.rows} - set(KNOWN_TYPES))
        return KNOWN_TYPES + extra

    # ---- usuwanie, podzbiór, scalanie -------------------------------------
    def delete(self, els: list[ET.Element]) -> None:
        gone = {id(e) for e in els}
        ids = {e.get("id") for e in els}
        for c in self._collections():
            box = favorites._items(c)
            for el in list(box):
                if id(el) in gone:
                    box.remove(el)
        self.rows = [r for r in self.rows if id(r) not in gone]
        alive = {r.get("id") for r in self.rows}
        for rec in self.root.iter("recent_favorities"):  # listy „ostatnie” odwołują się do punktów przez id
            for ref in list(rec):
                if ref.get("value") in ids and ref.get("value") not in alive:
                    rec.remove(ref)
            rec.set("size_hint", str(len(rec)))
        self.dirty = True

    def subset_xml(self, els: list[ET.Element]) -> str:
        """Plik XML zawierający tylko wskazane punkty (puste kolekcje są pomijane)."""
        keep = {id(e) for e in els}
        root = copy.deepcopy(self.root)
        orig = [el for _, el in favorites._all_items(self.root)]
        dup = [el for _, el in favorites._all_items(root)]
        drop = {id(c) for o, c in zip(orig, dup) if id(o) not in keep}
        for coll in root.findall("favorities"):
            box = favorites._items(coll)
            if box is None:
                continue
            for el in list(box):
                if id(el) in drop:
                    box.remove(el)
            if not box.findall("favorite"):
                root.remove(coll)
        alive = {el.get("id") for _, el in favorites._all_items(root)}
        for rec in root.iter("recent_favorities"):
            for ref in list(rec):
                if ref.get("value") not in alive:
                    rec.remove(ref)
            rec.set("size_hint", str(len(rec)))
        return FavDoc(root).serialize()

    @staticmethod
    def _ts(el: ET.Element) -> int:
        v = el.get("time_stamp", "")
        return int(v) if v.isdigit() else 0

    def merge_conflicts(self, other: "FavDoc") -> list[tuple[int, ET.Element, ET.Element]]:
        """Typy inne niż 63 występujące w obu plikach dla różnych punktów: (typ, punkt obecny, punkt dołączany)."""
        result: dict[int, tuple[int, ET.Element, ET.Element]] = {}
        for el in other.rows:
            t = self.type_of(el)
            if t == TYPE_OTHER or t in result:
                continue
            cur = self.type_owner(t, el)
            if cur is not None and cur.get("id") != el.get("id"):
                result[t] = (t, cur, el)
        return list(result.values())

    def merge_from(self, other: "FavDoc", choices: dict[int, str]) -> tuple[int, int]:
        """Dołącza punkty z ``other``. Punkt o tym samym id zastępuje obecny, jeśli ma nowszy time_stamp.
        Przy konflikcie typu ``choices[typ]`` = "cur" (zostaje obecny, dołączany dostaje typ „Inne”)
        albo "new" (używany jest dołączany, obecny dostaje typ „Inne”). Zwraca (dodane, zaktualizowane)."""
        by_id = {r.get("id"): r for r in self.rows}
        added = updated = 0
        for ocoll in other._collections():
            name = ocoll.get("collection_name") or DEFAULT_COLLECTION
            labels = [(c.get("collection_name") or DEFAULT_COLLECTION).lower() for c in self._collections()]
            if name.lower() in labels:
                idx = labels.index(name.lower())
            else:
                idx = self.add_collection(name)
                new_coll = self._collections()[idx]
                if ocoll.get("color_set"):
                    new_coll.set("color_set", ocoll.get("color_set"))
            for el in list(favorites._items(ocoll)):
                cur = by_id.get(el.get("id"))
                if cur is not None:
                    if self._ts(el) > self._ts(cur):
                        cur.attrib.clear()
                        cur.attrib.update(el.attrib)
                        updated += 1
                    continue
                new = copy.deepcopy(el)
                t = self.type_of(new)
                owner = self.type_owner(t, new)
                if owner is not None:
                    if choices.get(t) == "cur":
                        new.set("type", str(TYPE_OTHER))
                    else:
                        owner.set("type", str(TYPE_OTHER))
                        self._touch(owner)
                favorites._items(self._collections()[idx]).append(new)
                self.rows.append(new)
                by_id[new.get("id")] = new
                added += 1
        self.dirty = True
        return added, updated

    # ---- zapis ------------------------------------------------------------
    def serialize(self) -> str:
        total = 0
        for c in self._collections():
            box = favorites._items(c)
            n = len(box.findall("favorite"))
            box.set("size_hint", str(n))
            total += n
        head = self.root.find("head")
        if head is not None:
            now = datetime.now()
            head.set("xml_created_dt", now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 10000:02d}")
        return favorites.serialize(self.root)

    def save(self, path: Path) -> None:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(self.serialize())
        self.dirty = False

    def export_csv(self, path: Path, headers: list[str], type_name: Callable[[int], str],
                   els: Optional[list[ET.Element]] = None) -> int:
        """CSV (UTF-8 z BOM, separator „;” – tak otwiera się poprawnie w polskim Excelu)."""
        labels = self.collection_labels()
        els = self.rows if els is None else els
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(headers)
            for el in els:
                t = self.type_of(el)
                w.writerow([t, type_name(t), self.name_of(el), self.description_of(el), self.address_of(el),
                            self.coords_of(el), labels[self.collection_index(el)] if labels else ""])
        return len(els)
