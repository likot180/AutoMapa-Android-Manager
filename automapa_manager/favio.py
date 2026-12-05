"""Eksport (GPX, KML) i import (CSV, GPX, KML) punktów ulubionych."""
from __future__ import annotations

import csv
import html
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from . import favedit

GPX_NS = "http://www.topografix.com/GPX/1/1"
KML_NS = "http://www.opengis.net/kml/2.2"

# nazwy typów w obu językach interfejsu – do rozpoznawania typu w importowanych plikach
TYPE_NAMES = {1: ("Dom", "Home"), 2: ("Praca", "Work"), 3: ("Samochód", "Car"), 4: ("Szkoła", "School"),
              5: ("Trening", "Training"), 6: ("Zajęcia", "Classes"), 7: ("Przedszkole", "Kindergarten"),
              8: ("Działka", "Plot"), 63: ("Inne", "Other")}


def norm(text: str) -> str:
    """Tekst do porównań: bez wielkości liter, znaków diakrytycznych i interpunkcji."""
    s = unicodedata.normalize("NFKD", text or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).replace("ł", "l").replace("Ł", "L")
    return re.sub(r"[^a-z0-9]+", " ", s.casefold()).strip()


# ----------------------------------------------------------------------
# eksport
# ----------------------------------------------------------------------
def _indent(root: ET.Element) -> None:
    ET.indent(root, space="  ")


def _write(root: ET.Element, path: Path) -> None:
    _indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def export_gpx(path: Path, points: list[dict], title: str) -> int:
    """points: name, desc, lat, lon (teksty), type_name, coll. Typ AutoMapy trafia do ``sym``, kolekcja do ``type``."""
    ET.register_namespace("", GPX_NS)
    q = lambda tag: f"{{{GPX_NS}}}{tag}"  # noqa: E731
    root = ET.Element(q("gpx"), {"version": "1.1", "creator": "AutoMapa Android Manager"})
    meta = ET.SubElement(root, q("metadata"))
    ET.SubElement(meta, q("name")).text = title
    for p in points:
        w = ET.SubElement(root, q("wpt"), {"lat": p["lat"], "lon": p["lon"]})
        ET.SubElement(w, q("name")).text = p["name"]
        if p["desc"]:
            ET.SubElement(w, q("desc")).text = p["desc"]
        ET.SubElement(w, q("sym")).text = p["type_name"]
        ET.SubElement(w, q("type")).text = p["coll"]
    _write(root, path)
    return len(points)


def _kml_color(hex_color: str) -> str:
    r, g, b = hex_color[1:3], hex_color[3:5], hex_color[5:7]
    return f"ff{b}{g}{r}"  # KML: aabbggrr


def export_kml(path: Path, points: list[dict], title: str) -> int:
    """points: jak w GPX + color (#rrggbb). Każda kolekcja to osobny folder z własnym stylem (kolor)."""
    ET.register_namespace("", KML_NS)
    q = lambda tag: f"{{{KML_NS}}}{tag}"  # noqa: E731
    root = ET.Element(q("kml"))
    doc = ET.SubElement(root, q("Document"))
    ET.SubElement(doc, q("name")).text = title
    colls: dict[str, str] = {}
    for p in points:
        colls.setdefault(p["coll"], p["color"])
    ids = {name: f"c{i}" for i, name in enumerate(colls)}
    for name, color in colls.items():
        st = ET.SubElement(doc, q("Style"), {"id": ids[name]})
        icon = ET.SubElement(st, q("IconStyle"))
        ET.SubElement(icon, q("color")).text = _kml_color(color)
        ET.SubElement(icon, q("scale")).text = "1.1"
        ET.SubElement(ET.SubElement(icon, q("Icon")), q("href")).text = \
            "http://maps.google.com/mapfiles/kml/paddle/wht-blank.png"
    for name in colls:
        folder = ET.SubElement(doc, q("Folder"))
        ET.SubElement(folder, q("name")).text = name
        for p in points:
            if p["coll"] != name:
                continue
            pm = ET.SubElement(folder, q("Placemark"))
            ET.SubElement(pm, q("name")).text = p["name"]
            if p["desc"]:
                ET.SubElement(pm, q("description")).text = p["desc"]
            ET.SubElement(pm, q("styleUrl")).text = "#" + ids[name]
            ext = ET.SubElement(pm, q("ExtendedData"))
            data = ET.SubElement(ext, q("Data"), {"name": "type"})
            ET.SubElement(data, q("value")).text = p["type_name"]
            ET.SubElement(ET.SubElement(pm, q("Point")), q("coordinates")).text = f"{p['lon']},{p['lat']},0"
    _write(root, path)
    return len(points)


# ----------------------------------------------------------------------
# wczytywanie do tabeli
# ----------------------------------------------------------------------
@dataclass
class Table:
    kind: str  # csv | gpx | kml
    headers: list[str]
    rows: list[list[str]]
    note: str = ""  # np. liczba pominiętych elementów
    raw: list[list[str]] = field(default_factory=list)  # CSV: wszystkie wiersze (do przełączania nagłówka)

    def cell(self, row: int, col: int) -> str:
        if col < 0 or col >= len(self.rows[row]):
            return ""
        return self.rows[row][col].strip()


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1250"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def csv_table(raw: list[list[str]], header: bool, fallback: Callable[[int], str]) -> Table:
    width = max((len(r) for r in raw), default=0)
    if header and raw:
        heads = [h.strip() or fallback(i + 1) for i, h in enumerate(raw[0])]
        heads += [fallback(i + 1) for i in range(len(heads), width)]
        body = raw[1:]
    else:
        heads = [fallback(i + 1) for i in range(width)]
        body = raw
    return Table("csv", heads, [r + [""] * (width - len(r)) for r in body], raw=raw)


def read_csv(path: Path, header: bool = True, fallback: Callable[[int], str] = lambda i: f"#{i}") -> Table:
    text = _decode(Path(path).read_bytes())
    sample = "\n".join(text.splitlines()[:5])
    delim = max(";,\t|", key=lambda d: sample.count(d))
    raw = [row for row in csv.reader(text.splitlines(), delimiter=delim) if any(c.strip() for c in row)]
    return csv_table(raw, header, fallback)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(el: ET.Element, name: str) -> str:
    for c in el:
        if _local(c.tag) == name:
            return (c.text or "").strip()
    return ""


def read_gpx(path: Path) -> Table:
    root = ET.parse(path).getroot()
    heads = ["name", "desc", "cmt", "type", "sym", "lat", "lon"]
    rows, other = [], 0
    for el in root.iter():
        n = _local(el.tag)
        if n == "wpt":
            rows.append([_child_text(el, "name"), _child_text(el, "desc"), _child_text(el, "cmt"),
                         _child_text(el, "type"), _child_text(el, "sym"), el.get("lat", ""), el.get("lon", "")])
        elif n in ("trkpt", "rtept"):
            other += 1
    return Table("gpx", heads, rows, note=str(other) if other else "")


def _strip_html(text: str) -> str:
    if "<" in text:
        text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"[ \t]+", " ", text).strip()


def read_kml(path: Path) -> Table:
    root = ET.parse(path).getroot()
    extra: list[str] = []
    items: list[dict] = []
    skipped = 0

    def walk(el: ET.Element, folder: str) -> None:
        nonlocal skipped
        for c in el:
            n = _local(c.tag)
            if n in ("Folder", "Document"):
                name = _child_text(c, "name") or folder
                walk(c, name if n == "Folder" else folder)
            elif n == "Placemark":
                point = next((x for x in c.iter() if _local(x.tag) == "Point"), None)
                coords = _child_text(point, "coordinates") if point is not None else ""
                parts = coords.replace(" ", "").split(",")
                if len(parts) < 2:
                    skipped += 1
                    continue
                item = {"name": _child_text(c, "name"), "description": _strip_html(_child_text(c, "description")),
                        "folder": folder, "lat": parts[1], "lon": parts[0]}
                for d in c.iter():
                    if _local(d.tag) in ("Data", "SimpleData") and d.get("name"):
                        key = d.get("name")
                        val = _child_text(d, "value") if _local(d.tag) == "Data" else (d.text or "")
                        item[key] = val.strip()
                        if key not in extra and key not in ("name", "description", "folder", "lat", "lon"):
                            extra.append(key)
                items.append(item)

    walk(root, "")
    heads = ["name", "description", "folder", "lat", "lon"] + extra
    return Table("kml", heads, [[it.get(h, "") for h in heads] for it in items], note=str(skipped) if skipped else "")


# ----------------------------------------------------------------------
# dopasowanie pól
# ----------------------------------------------------------------------
FIELDS = ("name", "desc", "coords", "lat", "lon", "type", "coll")

_ALIASES = {
    "name": ["nazwa", "name", "title", "label", "nazwa punktu", "tytul"],
    "desc": ["opis", "description", "desc", "cmt", "comment", "notes", "uwagi", "adres", "address"],
    "coords": ["wspolrzedne", "wspolrzedne geograficzne", "coordinates", "coords", "location", "polozenie"],
    "lat": ["lat", "latitude", "szerokosc", "szerokosc geograficzna", "y"],
    "lon": ["lon", "lng", "long", "longitude", "dlugosc", "dlugosc geograficzna", "x"],
    "type": ["typ id", "type id", "typ", "type", "typ nazwa", "type name", "nazwa typu", "sym"],
    "coll": ["kolekcja", "collection", "folder", "group", "grupa", "category", "kategoria"],
}


def auto_map(table: Table) -> dict[str, int]:
    """Proponowane dopasowanie pól AutoMapy do kolumn pliku (-1 = brak)."""
    heads = [norm(h) for h in table.headers]
    result = {f: -1 for f in FIELDS}
    for f, names in _ALIASES.items():
        for alias in names:  # kolejność aliasów = priorytet
            if alias in heads and heads.index(alias) not in result.values():
                result[f] = heads.index(alias)
                break
    if table.kind == "gpx":  # GPX: <type> to kategoria (kolekcja), <sym> – typ punktu
        result["coll"] = heads.index("type") if "type" in heads else -1
        result["type"] = heads.index("sym") if "sym" in heads else -1
        if "desc" in heads:
            result["desc"] = heads.index("desc")
    if result["coords"] >= 0 and result["lat"] >= 0 and result["lon"] >= 0:
        result["coords"] = -1
    return result


# ----------------------------------------------------------------------
# budowanie punktów i import
# ----------------------------------------------------------------------
@dataclass
class ImportItem:
    name: str
    desc: str
    coords: str  # „szerokość, długość”
    type_id: int
    coll: str  # nazwa kolekcji; puste = kolekcja docelowa


@dataclass
class ImportPlan:
    items: list[ImportItem] = field(default_factory=list)
    bad: int = 0  # wiersze bez poprawnych współrzędnych
    duplicates: int = 0
    demoted: int = 0  # typ zmieniony na „Inne” (powtórzony typ inny niż 63)


def resolve_type(value: str, extra_names: Optional[dict[str, int]] = None) -> int:
    v = norm(value)
    if not v:
        return favedit.TYPE_OTHER
    if v.isdigit() and int(v) in TYPE_NAMES:
        return int(v)
    for tid, names in TYPE_NAMES.items():
        if v in (norm(n) for n in names):
            return tid
    if extra_names and v in extra_names:
        return extra_names[v]
    return favedit.TYPE_OTHER


def _key(name: str, lat: str, lon: str) -> tuple:
    return (norm(name), round(float(lat), 6), round(float(lon), 6))


def build_plan(doc: favedit.FavDoc, table: Table, mapping: dict[str, int], skip_duplicates: bool = True,
               extra_type_names: Optional[dict[str, int]] = None) -> ImportPlan:
    """Przelicza wiersze pliku na punkty do dodania (bez zmieniania ``doc``)."""
    plan = ImportPlan()
    seen = set()
    for el in doc.rows:
        try:
            lat, lon = favedit.FavDoc.parse_coords(doc.coords_of(el))
            seen.add(_key(doc.name_of(el), lat, lon))
        except ValueError:
            pass
    used_types = {doc.type_of(el) for el in doc.rows} - {favedit.TYPE_OTHER}
    for r in range(len(table.rows)):
        g = lambda f: table.cell(r, mapping.get(f, -1))  # noqa: E731
        try:
            if mapping.get("coords", -1) >= 0:
                lat, lon = favedit.FavDoc.parse_coords(g("coords"))
            else:
                lat, lon = favedit.FavDoc.parse_coords(f"{g('lat')}; {g('lon')}")
        except ValueError:
            plan.bad += 1
            continue
        desc = g("desc")
        name = g("name") or desc or f"{lat}, {lon}"
        key = _key(name, lat, lon)
        if skip_duplicates and key in seen:
            plan.duplicates += 1
            continue
        seen.add(key)
        type_id = resolve_type(g("type"), extra_type_names)
        if type_id != favedit.TYPE_OTHER:
            if type_id in used_types:
                type_id = favedit.TYPE_OTHER
                plan.demoted += 1
            else:
                used_types.add(type_id)
        plan.items.append(ImportItem(name, desc, f"{lat}, {lon}", type_id, g("coll")))
    return plan


def apply_plan(doc: favedit.FavDoc, plan: ImportPlan, default_coll: int) -> int:
    """Dodaje punkty do dokumentu; brakujące kolekcje są tworzone. Zwraca liczbę dodanych punktów."""
    labels = [x.casefold() for x in doc.collection_labels()]
    for it in plan.items:
        idx = default_coll
        if it.coll.strip():
            low = it.coll.strip().casefold()
            if low in labels:
                idx = labels.index(low)
            else:
                idx = doc.add_collection(it.coll.strip())
                labels.append(low)
        doc.add_point(it.name, it.coords, it.desc, it.type_id, idx)
    return len(plan.items)
