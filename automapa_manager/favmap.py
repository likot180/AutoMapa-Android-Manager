"""Podgląd punktów ulubionych na mapie: lokalny plik HTML z Leaflet i kafelkami OpenStreetMap."""
from __future__ import annotations

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LEAFLET = "1.9.4"
COLORS = ["#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4", "#008080", "#9a6324", "#f032e6", "#808000",
          "#000075", "#469990", "#800000"]

_PAGE = """<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@__V__/dist/leaflet.css">
<style>
html,body,#map{height:100%;margin:0}
.legend{background:#fff;padding:8px 10px;border-radius:6px;box-shadow:0 1px 5px rgba(0,0,0,.4);
 font:13px/1.5 Segoe UI,Arial,sans-serif;color:#222}
.legend i{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:7px;border:1px solid #fff;
 box-shadow:0 0 0 1px rgba(0,0,0,.35)}
.legend b{display:block;margin-bottom:3px}
</style></head><body><div id="map"></div>
<script src="https://unpkg.com/leaflet@__V__/dist/leaflet.js"></script>
<script>
var DATA = __DATA__;
var map = L.map('map');
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
}).addTo(map);
function line(parent, label, text) {
  if (!text) return;
  var d = document.createElement('div');
  var b = document.createElement('b'); b.textContent = label + ': ';
  d.appendChild(b); d.appendChild(document.createTextNode(text)); parent.appendChild(d);
}
var bounds = [];
DATA.points.forEach(function (p) {
  var m = L.circleMarker([p.lat, p.lon], {radius: 9, color: '#ffffff', weight: 2, fillColor: p.color,
                                         fillOpacity: 0.95}).addTo(map);
  m.bindTooltip(p.name || p.type);
  var box = document.createElement('div');
  var h = document.createElement('strong'); h.textContent = p.name || p.type; box.appendChild(h);
  line(box, DATA.labels.type, p.type); line(box, DATA.labels.desc, p.desc);
  line(box, DATA.labels.coll, p.coll); line(box, DATA.labels.coords, p.lat + ', ' + p.lon);
  m.bindPopup(box);
  bounds.push([p.lat, p.lon]);
});
if (bounds.length === 1) map.setView(bounds[0], 15); else map.fitBounds(bounds, {padding: [40, 40]});
var legend = L.control({position: 'bottomright'});
legend.onAdd = function () {
  var div = L.DomUtil.create('div', 'legend');
  var t = document.createElement('b'); t.textContent = DATA.labels.coll; div.appendChild(t);
  DATA.collections.forEach(function (c) {
    var r = document.createElement('div'); var i = document.createElement('i'); i.style.background = c.color;
    r.appendChild(i); r.appendChild(document.createTextNode(c.name + ' (' + c.count + ')')); div.appendChild(r);
  });
  return div;
};
legend.addTo(map);
</script></body></html>
"""


def build_html(points: list[dict], title: str, labels: dict[str, str]) -> str:
    """``points``: słowniki lat, lon, name, desc, type, coll (nazwa), coll_index. Kolor zależy od kolekcji."""
    colls: dict[int, dict] = {}
    for p in points:
        p.setdefault("color", COLORS[p["coll_index"] % len(COLORS)])
        c = colls.setdefault(p["coll_index"], {"name": p["coll"], "color": p["color"], "count": 0})
        c["count"] += 1
    data = {"points": points, "labels": labels,
            "collections": [colls[k] for k in sorted(colls)]}
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    safe_title = title.replace("&", "&amp;").replace("<", "&lt;")
    return _PAGE.replace("__V__", LEAFLET).replace("__TITLE__", safe_title).replace("__DATA__", blob)


_server: ThreadingHTTPServer | None = None


def open_map(points: list[dict], title: str, labels: dict[str, str]) -> str:
    """Udostępnia mapę pod adresem http://127.0.0.1:<port>/ i otwiera ją w domyślnej przeglądarce.

    Strona z pliku (file://) nie wysyła nagłówka Referer, a serwery kafelków OpenStreetMap blokują takie
    zapytania („Access blocked”) – dlatego mapa jest serwowana lokalnie, tylko na pętli zwrotnej."""
    global _server
    body = build_html(points, title, labels).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # cisza w konsoli
            pass

    if _server is not None:
        _server.shutdown()
        _server.server_close()
    _server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=_server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{_server.server_address[1]}/"
    webbrowser.open(url)
    return url
