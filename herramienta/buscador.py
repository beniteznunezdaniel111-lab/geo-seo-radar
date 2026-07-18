# -*- coding: utf-8 -*-
"""
buscador.py — Buscador de negocios de Ronda por gremio
------------------------------------------------------
Saca negocios reales de Ronda desde OpenStreetMap (Overpass API, GRATIS y sin
clave) con su nombre, telefono, web y direccion. Ideal para captacion: los que
NO tienen web son tus mejores leads para GEO/SEO.

USO
---
  py buscador.py --lista               # ver gremios disponibles
  py buscador.py restaurantes          # busca y crea leads-ronda.csv
  py buscador.py peluquerias --solo-sin-web

El CSV de salida (leads-ronda.csv) es compatible con auditor.py y con el panel:
  py auditor.py --csv leads-ronda.csv

Nota: OpenStreetMap no tiene TODOS los negocios (depende de lo que la comunidad
haya mapeado), pero lo que sale es real y utilizable. Combina con Google Maps.
"""

import sys
import csv
import json
import time
import argparse
import urllib.request
import urllib.error
import urllib.parse

# Ubicación por defecto: centro de Ronda (lat, lon) y radio en metros.
RONDA = (36.7429, -5.1668)
RADIO = 5000
NOMINATIM = "https://nominatim.openstreetmap.org/search"
# Varios servidores Overpass (gratuitos); si uno falla, se prueba el siguiente.
OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]


def geocodificar(lugar):
    """Convierte un nombre de lugar en coordenadas usando Nominatim (OSM, gratis).
    Devuelve dict {lat, lon, nombre_osm} o None si no se encuentra."""
    q = urllib.parse.urlencode({"q": lugar, "format": "json", "limit": 1})
    req = urllib.request.Request(
        NOMINATIM + "?" + q,
        headers={"User-Agent": "captacion-negocios-local/1.0 (uso personal)"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception:
        return None
    if not data:
        return None
    d = data[0]
    return {"lat": float(d["lat"]), "lon": float(d["lon"]),
            "nombre_osm": d.get("display_name", lugar)}

# Gremio -> lista de filtros Overpass (clave/valor). Cada filtro genera node+way.
GREMIOS = {
    "restaurantes":   [('amenity', 'restaurant')],
    "bares-cafeterias": [('amenity', 'bar'), ('amenity', 'pub'), ('amenity', 'cafe')],
    "hoteles":        [('tourism', 'hotel'), ('tourism', 'guest_house'),
                       ('tourism', 'hostel'), ('tourism', 'apartment')],
    "peluquerias":    [('shop', 'hairdresser'), ('shop', 'beauty')],
    "tiendas":        [('shop', 'clothes'), ('shop', 'shoes'), ('shop', 'gift'),
                       ('shop', 'jewelry'), ('shop', 'florist')],
    "panaderias":     [('shop', 'bakery'), ('shop', 'pastry')],
    "salud":          [('amenity', 'dentist'), ('amenity', 'doctors'),
                       ('amenity', 'clinic'), ('shop', 'optician')],
    "coches-talleres": [('shop', 'car_repair'), ('shop', 'car'), ('shop', 'tyres')],
    "inmobiliarias":  [('office', 'estate_agent')],
    "gimnasios":      [('leisure', 'fitness_centre'), ('leisure', 'sports_centre')],
    "abogados-gestorias": [('office', 'lawyer'), ('office', 'accountant'),
                           ('office', 'tax_advisor')],
}


def construir_query(filtros, lat, lon, radio):
    partes = []
    for k, v in filtros:
        for tipo in ("node", "way"):
            partes.append(f'{tipo}["{k}"="{v}"](around:{radio},{lat},{lon});')
    return f"[out:json][timeout:30];({''.join(partes)});out center tags;"


def overpass(query, timeout=25):
    """Prueba varios servidores Overpass (uno por uno). Devuelve el JSON.
    Timeout corto por servidor para no colgarse: si todos van lentos, falla
    en ~1-2 min con un error claro en vez de esperar indefinidamente."""
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    ultimo = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            req = urllib.request.Request(
                endpoint, data=data,
                headers={"User-Agent": "buscador-ronda-captacion"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            ultimo = e          # saturado o error: prueba el siguiente servidor
        except Exception as e:
            ultimo = e          # timeout/red: prueba el siguiente servidor
    raise ultimo or RuntimeError("Ningún servidor Overpass respondió a tiempo")


def limpiar(elem):
    t = elem.get("tags", {})
    nombre = t.get("name")
    if not nombre:
        return None
    web = t.get("website") or t.get("contact:website") or ""
    tel = t.get("phone") or t.get("contact:phone") or t.get("contact:mobile") or ""
    calle = t.get("addr:street", "")
    num = t.get("addr:housenumber", "")
    direccion = (calle + " " + num).strip()
    email = t.get("email") or t.get("contact:email") or ""
    return {
        "negocio": nombre,
        "web": web.strip(),
        "telefono": tel.strip(),
        "email": email.strip(),
        "direccion": direccion,
        "tiene_web": bool(web.strip()),
    }


def buscar(gremio, lat=RONDA[0], lon=RONDA[1], radio=RADIO):
    if gremio not in GREMIOS:
        raise ValueError(f"Gremio desconocido: {gremio}")
    data = overpass(construir_query(GREMIOS[gremio], lat, lon, radio))
    vistos, salida = set(), []
    for elem in data.get("elements", []):
        neg = limpiar(elem)
        if not neg:
            continue
        clave = neg["negocio"].lower().strip()
        if clave in vistos:
            continue
        vistos.add(clave)
        salida.append(neg)
    # sin web primero (mejores leads), luego alfabetico
    salida.sort(key=lambda x: (x["tiene_web"], x["negocio"].lower()))
    return salida


def guardar_csv(negocios, gremio, path="leads-ronda.csv", solo_sin_web=False):
    filas = [n for n in negocios if not (solo_sin_web and n["tiene_web"])]
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["negocio", "web", "telefono", "notas"])
        for n in filas:
            nota = gremio
            if n["direccion"]:
                nota += " · " + n["direccion"]
            if not n["tiene_web"]:
                nota += " · SIN WEB"
            w.writerow([n["negocio"], n["web"], n["telefono"], nota])
    return path, len(filas)


def main():
    ap = argparse.ArgumentParser(description="Buscador de negocios de Ronda por gremio (OpenStreetMap)")
    ap.add_argument("gremio", nargs="?", help="Gremio a buscar (ver --lista)")
    ap.add_argument("--lista", action="store_true", help="Muestra los gremios disponibles")
    ap.add_argument("--solo-sin-web", action="store_true", help="Guarda solo los que no tienen web")
    ap.add_argument("--salida", default="leads-ronda.csv", help="Archivo CSV de salida")
    ap.add_argument("--lugar", default="Ronda, Málaga", help="Ciudad/pueblo a buscar (por defecto Ronda)")
    ap.add_argument("--radio", type=int, default=RADIO, help="Radio en metros (por defecto 5000)")
    args = ap.parse_args()

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    if args.lista or not args.gremio:
        print("\nGremios disponibles:")
        for g in GREMIOS:
            print("  -", g)
        print("\nEjemplo:  py buscador.py restaurantes")
        print("          py buscador.py peluquerias --lugar \"Marbella\" --radio 8000\n")
        return

    lat, lon = RONDA
    print(f"\nLocalizando '{args.lugar}'...")
    geo = geocodificar(args.lugar)
    if geo:
        lat, lon = geo["lat"], geo["lon"]
    else:
        print(f"No pude localizar '{args.lugar}'. Uso Ronda por defecto.")

    print(f"Buscando '{args.gremio}' en {args.lugar} (radio {args.radio} m)...")
    try:
        negocios = buscar(args.gremio, lat, lon, args.radio)
    except ValueError as e:
        print(e); return
    except Exception as e:
        print(f"Error consultando OpenStreetMap: {e}\n(Reintenta en unos segundos, el servidor gratuito a veces va lento.)")
        return

    sin_web = sum(1 for n in negocios if not n["tiene_web"])
    print(f"Encontrados: {len(negocios)}  (sin web: {sin_web}  ← mejores leads)")
    path, guardados = guardar_csv(negocios, args.gremio, args.salida, args.solo_sin_web)
    print(f"Guardados {guardados} en {path}\n")
    for n in negocios[:15]:
        marca = "🔴 SIN WEB" if not n["tiene_web"] else "🟢 web"
        tel = n["telefono"] or "sin tel"
        print(f"  {marca:<12} {n['negocio'][:34]:<34} {tel}")
    if len(negocios) > 15:
        print(f"  ... y {len(negocios)-15} más en el CSV")
    print(f"\nSiguiente: py auditor.py --csv {args.salida}\n")


if __name__ == "__main__":
    main()
