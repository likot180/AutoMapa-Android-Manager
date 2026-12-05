"""Konwersja ulubionych AutoMapy: stary format ``*.fav`` (zwykle default.fav) -> ``*.fav.xml``.

Format .fav to plik tekstowy ``klucz=wartość`` (CRLF). Punkt o numerze N to zestaw kluczy::

    FLocN=<typ>;<id>;<szerokość>&<długość>      FNameN, FDescN, LocalityNameN,
                                                RawStreetNameN, StreetAddressN,
                                                StreetAddressSourceN

Teksty zapisano w „quoted-printable” z czterocyfrowym kodem znaku: ``=00F3`` = ``ó``
(a ``=003D`` = ``=``). Plik .fav.xml ma stały układ (UTF-8, LF, tabulatory); współrzędne są
zapisane jako „długość szerokość”, obcięte (nie zaokrąglone) do 9 miejsc po przecinku – stąd
wartości typu 19.482645999 dla 19.482646, tak jak w oryginalnym narzędziu.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_DOWN, Decimal
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape


class FavError(Exception):
    """Plik .fav jest uszkodzony albo ma nieoczekiwany format."""


@dataclass
class Favorite:
    type: int
    id: str
    name: str
    description: str
    lat: str
    lon: str
    locality: str = ""
    raw_street_name: str = ""
    street_address: str = ""
    street_address_source: str = ""
    star: str = "0"
    ts: str = ""  # time_stamp; pusty = czas konwersji
    analitys: str = "0"


CORE_TYPES = (1, 2, 3)  # Dom, Praca, Samochód
_ESC = re.compile(r"=([0-9A-Fa-f]{4})")
_FLOC = re.compile(r"^\s*(\d+)\s*;\s*(\d+)\s*;\s*(-?[\d.]+)\s*&\s*(-?[\d.]+)\s*(?:;.*)?$")  # dalsze pola po współrzędnych (np. ";0") ignorujemy


def decode_text(s: str) -> str:
    """=00F3 -> ó (cztery cyfry szesnastkowe to kod znaku Unicode)."""
    return _ESC.sub(lambda m: chr(int(m.group(1), 16)), s)


def format_coord(value: str) -> str:
    """Odtwarza arytmetykę oryginalnego narzędzia i obcina wynik do 9 miejsc po przecinku.

    Część ułamkowa jest sumowana cyfra po cyfrze (cyfra * 0.1**i) i dodawana do części całkowitej,
    a wynik obcinany (nie zaokrąglany): 19.482646 -> 19.482645999, ale 19.61294 -> 19.61294.
    Tak liczone wartości zgadzają się z oryginalnym default.fav.xml dla wszystkich 198 współrzędnych próbki."""
    text = value.strip()
    neg = text.startswith("-")
    ip, _, fp = text.lstrip("+-").partition(".")
    frac = 0.0
    for i, ch in enumerate(fp, 1):
        frac += int(ch) * (0.1 ** i)
    d = Decimal(int(ip or "0") + frac).quantize(Decimal("0.000000001"), rounding=ROUND_DOWN)
    out = format(d, "f")
    if "." in out:
        out = out.rstrip("0").rstrip(".")
    if out in ("", "0"):
        return "0"
    return "-" + out if neg else out


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1250"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def parse_fav(path: Path) -> list[Favorite]:
    kv: dict[str, str] = {}
    for line in _read_text(path).splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            kv[k.strip()] = v
    if not any(k.startswith("FLoc") for k in kv):
        raise FavError("not a .fav file")
    indices = sorted(int(m.group(1)) for k in kv if (m := re.fullmatch(r"FLoc(\d+)", k)))
    result: list[Favorite] = []
    for n in indices:
        m = _FLOC.match(kv[f"FLoc{n}"])
        if not m:
            raise FavError(f"FLoc{n}: {kv[f'FLoc{n}']}")
        typ, fid, lat, lon = m.groups()

        def g(key: str) -> str:
            return decode_text(kv.get(f"{key}{n}", ""))

        result.append(Favorite(
            int(typ), fid, g("FName"), g("FDesc"), format_coord(lat), format_coord(lon),
            g("LocalityName"), g("RawStreetName"), g("StreetAddress"), g("StreetAddressSource"),
        ))
    return result


def _attr(name: str, value: str, indent: str = "\t\t\t") -> str:
    quoted = escape(value, {'"': "&quot;", "\n": "&#10;", "\r": "&#13;", "\t": "&#9;"})
    return f'{indent}{name}="{quoted}"'


def build_xml(favs: list[Favorite], now: Optional[datetime] = None, timestamp: Optional[int] = None) -> str:
    now = now or datetime.now()
    ts = str(timestamp if timestamp is not None else int(time.time()))
    created = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 10000:02d}"
    out = [
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>',
        "<head",
        f'\txml_created_dt="{created}"',
        '\tformat_version="1.0" />',
        "<favorities>",
        "\t<favorities_items",
        '\t\tsort_order="0"',
        f'\t\tsize_hint="{len(favs)}">',
    ]
    for f in favs:
        attrs = [
            ("type", str(f.type)), ("id", f.id), ("is_with_star", f.star), ("name", f.name),
            ("description", f.description), ("point_geo", f"{f.lon} {f.lat}"),
            ("locality", f.locality), ("raw_street_name", f.raw_street_name),
            ("street_address", f.street_address), ("street_address_source", f.street_address_source),
            ("time_stamp", f.ts or ts), ("analitys_type", f.analitys),
        ]
        out.append("\t\t<favorite")
        lines = [_attr(k, v) for k, v in attrs]
        out.extend(lines[:-1])
        out.append(lines[-1] + " />")
    out += [
        "\t</favorities_items>",
        "\t<recent_favorities",
        '\t\tsize_hint="0" />',
        "</favorities>",
        "",
    ]
    return "\n".join(out)


def parse_xml(text: str):
    """Wczytuje plik .fav.xml (np. pobrany z urządzenia) do drzewa ElementTree.

    Plik ma kilka elementów głównych (<head/> i jedną lub więcej sekcji <favorities> – kolekcji), więc
    deklarację usuwamy, a całość owijamy w jeden korzeń <root>."""
    import xml.etree.ElementTree as ET

    try:
        body = re.sub(r"^\s*<\?xml[^>]*\?>", "", text.lstrip("﻿"))
        root = ET.fromstring(("<root>" + body + "</root>").encode("utf-8"))
    except ET.ParseError as e:
        raise FavError(str(e))
    if not root.findall("favorities"):
        raise FavError("no favorities section")
    return root


def _items(coll):
    return coll.find("favorities_items")


def _all_items(root):
    for coll in root.findall("favorities"):
        box = _items(coll)
        if box is not None:
            for el in box.findall("favorite"):
                yield box, el


def core_conflicts(root, new: list[Favorite]) -> list[int]:
    """Typy Dom/Praca/Samochód (1, 2, 3), które istnieją zarówno na urządzeniu (w dowolnej kolekcji),
    jak i w nowym pliku."""
    have = {int(el.get("type", "0")) for _, el in _all_items(root) if el.get("type", "").isdigit()}
    return sorted({f.type for f in new if f.type in CORE_TYPES and f.type in have})


def _favorite_element(f: Favorite, ts: str):
    import xml.etree.ElementTree as ET

    el = ET.Element("favorite")
    for k, v in (
        ("type", str(f.type)), ("id", f.id), ("is_with_star", f.star), ("name", f.name),
        ("description", f.description), ("point_geo", f"{f.lon} {f.lat}"), ("locality", f.locality),
        ("raw_street_name", f.raw_street_name), ("street_address", f.street_address),
        ("street_address_source", f.street_address_source), ("time_stamp", f.ts or ts),
        ("analitys_type", f.analitys),
    ):
        el.set(k, v)
    return el


def merge(root, new: list[Favorite], overwrite_core: bool, now: Optional[datetime] = None) -> int:
    """Scala nowe punkty z plikiem z urządzenia (drzewo ``root`` zmieniane w miejscu); zwraca liczbę punktów.

    Wszystko, czego nie dotyczy zmiana (kolekcje, kolory, listy ostatnich), zostaje bez zmian. Punkty tylko
    z urządzenia zostają; punkt o tym samym id jest podmieniany w miejscu; nowe trafiają do kolekcji
    głównej („Moje ulubione”, collection_id=0). Dom/Praca/Samochód są podmieniane tylko przy ``overwrite_core``."""
    now = now or datetime.now()
    ts = str(int(time.time()))
    colls = root.findall("favorities")
    main = next((c for c in colls if c.get("collection_id") == "0" and _items(c) is not None), None)
    if main is None:
        main = next((c for c in colls if _items(c) is not None), None)
    if main is None:
        raise FavError("no favorities_items")
    for n in new:
        el = _favorite_element(n, ts)
        core = n.type in CORE_TYPES
        found = None
        for box, old in _all_items(root):
            same = old.get("type") == str(n.type) if core else (
                old.get("id") == n.id and old.get("type", "") not in map(str, CORE_TYPES))
            if same:
                found = (box, old)
                break
        if found is None:
            _items(main).append(el)
        elif not core or overwrite_core:
            box, old = found
            box[list(box).index(old)] = el
            old_id = old.get("id", "")
            if old_id != n.id:  # listy „ostatnie” odwołują się do punktów przez id
                for rec in root.iter("recent_favorities"):
                    for ref in rec.findall("favorite"):
                        if ref.get("value") == old_id:
                            ref.set("value", n.id)
    total = 0
    for coll in colls:
        box = _items(coll)
        if box is not None:
            count = len(box.findall("favorite"))
            box.set("size_hint", str(count))
            total += count
    head = root.find("head")
    if head is not None:
        head.set("xml_created_dt", now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 10000:02d}")
    return total


def _write_element(el, depth: int, out: list[str]) -> None:
    indent = "\t" * depth
    out.append(f"{indent}<{el.tag}")
    for k, v in el.attrib.items():
        quoted = escape(v, {'"': "&quot;", "\n": "&#10;", "\r": "&#13;", "\t": "&#9;"})
        out.append(f'{indent}\t{k}="{quoted}"')
    children = list(el)
    if not children:
        out[-1] += " />"
        return
    out[-1] += ">"
    for child in children:
        _write_element(child, depth + 1, out)
    out.append(f"{indent}</{el.tag}>")


def serialize(root) -> str:
    """Zapisuje drzewo w układzie używanym przez AutoMapę (tabulatory, atrybut w osobnej linii, LF)."""
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="no"?>']
    for el in root:
        _write_element(el, 0, out)
    out.append("")
    return "\n".join(out)


def device_path() -> str:
    from .backup import REMOTE_DIR

    return f"{REMOTE_DIR}/Data/default.fav.xml"


def pull_from_device(adb, serial: str) -> Optional[str]:
    """Pobiera default.fav.xml z urządzenia. Zwraca tekst albo None, gdy pliku tam nie ma."""
    import tempfile

    from .adb import AdbError

    path = device_path()
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / "default.fav.xml"
        rc, out, err = adb.run(["pull", path, str(local)], serial, 60)
        text = (out + err).strip()
        if rc != 0 or not local.exists():
            if "does not exist" in text.lower() or "no such file" in text.lower():
                return None
            raise AdbError(text or "adb pull failed")
        return _read_text(local)


def backup_dir() -> Path:
    from .config import config_dir

    return config_dir() / "favorites-backups"


def backup_device_file(adb, serial: str, keep: int = 20) -> Optional[Path]:
    """Zapisuje bieżący plik z urządzenia (bajt w bajt) w katalogu kopii przed jego nadpisaniem.

    Zwraca ścieżkę kopii albo None, gdy na urządzeniu nie ma jeszcze pliku. Przechowywanych jest ``keep``
    najnowszych kopii."""
    from datetime import datetime

    from .adb import AdbError

    folder = backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"default.fav.xml.{datetime.now():%Y%m%d-%H%M%S}"
    rc, out, err = adb.run(["pull", device_path(), str(target)], serial, 60)
    if rc != 0 or not target.exists():
        text = (out + err).strip().lower()
        if "does not exist" in text or "no such file" in text:
            return None
        raise AdbError((out + err).strip() or "adb pull failed")
    old = sorted(folder.glob("default.fav.xml.*"))
    for stale in old[:-keep] if keep > 0 else old:
        try:
            stale.unlink()
        except OSError:
            pass
    return target


def push_to_device(adb, serial: str, xml_text: str) -> str:
    """Zapisuje plik na urządzeniu (zatrzymuje AutoMapę, żeby nie nadpisała pliku przy zamykaniu)."""
    import tempfile

    from .adb import AdbError, shq
    from .backup import PACKAGE

    path = device_path()
    adb.shell(serial, f"am force-stop {PACKAGE}", 30)
    rc, out = adb.shell(serial, f"mkdir -p {shq(path.rsplit('/', 1)[0])}", 30)
    if rc != 0:
        raise AdbError(out.strip() or "mkdir failed")
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / "default.fav.xml"
        with open(local, "w", encoding="utf-8", newline="") as f:
            f.write(xml_text)
        rc, out, err = adb.run(["push", str(local), path], serial, 120)
        if rc != 0:
            raise AdbError((out + err).strip() or "adb push failed")
    return path


def default_output(src: Path) -> Path:
    """default.fav -> default.fav.xml (obok pliku źródłowego)."""
    return src.with_name(src.name + ".xml")


def convert_file(src: Path, dest: Optional[Path] = None) -> tuple[Path, int]:
    """Konwertuje plik .fav na .fav.xml. Zwraca (ścieżka wyniku, liczba punktów)."""
    favs = parse_fav(src)
    dest = dest or default_output(src)
    # newline="" – bez zamiany \n na CRLF; oryginalne pliki .fav.xml mają LF
    with open(dest, "w", encoding="utf-8", newline="") as f:
        f.write(build_xml(favs))
    return dest, len(favs)
