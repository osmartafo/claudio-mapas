"""Geometrías de las zonas del spec: pais:ISO (Natural Earth 50m), estado:ISO:nombre (Natural Earth, ya resumido en
geo.json.gz) y territorio:nombre (polígonos que escribe el guionista en "territorios")."""
import gzip
import json
import os

from .tiempos import _n

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATOS = os.path.join(os.environ.get("REPO", RAIZ), "assets", "datos")

_paises = None
_estados = None


def _cargar_paises():
    global _paises
    if _paises is None:
        g = {}
        for f in json.load(open(os.path.join(DATOS, "ne_50m_admin_0_countries.geojson")))["features"]:
            pr, geom = f["properties"], f["geometry"]
            if not geom:
                continue
            for k in (pr.get("ADM0_A3"), pr.get("ISO_A3"), pr.get("SOV_A3")):
                if k and k != "-99":
                    g.setdefault(k.upper(), geom)
            for k in (pr.get("NAME"), pr.get("NAME_ES"), pr.get("NAME_LONG"), pr.get("ADMIN")):
                if k:
                    g.setdefault(_n(k), geom)
        _paises = g
    return _paises


def _cargar_estados():
    global _estados
    if _estados is None:
        ruta = os.path.join(DATOS, "geo.json.gz")
        g = json.load(gzip.open(ruta, "rt", encoding="utf-8")) if os.path.exists(ruta) else {}
        _estados = {k: v for k, v in g.items() if k.startswith("estado:")}
    return _estados


def poligonos(geom):
    """Lista de polígonos; cada polígono es una lista de anillos [(lon, lat), ...], el primero es el borde."""
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    raise ValueError(f"geometría {geom['type']} no soportada")


def zona(clave, territorios=None):
    """Polígonos de una zona del spec, o ValueError si no existe."""
    tipo, _, nombre = str(clave).partition(":")
    if tipo == "territorio":
        pts = (territorios or {}).get(nombre)
        if pts is None:
            pts = {_n(k): v for k, v in (territorios or {}).items()}.get(_n(nombre))
        if pts is None:
            raise ValueError(f"No encuentro el territorio «{nombre}»")
        if isinstance(pts, dict):
            return poligonos(pts)
        if len(pts) < 3:
            raise ValueError(f"El territorio «{nombre}» tiene menos de 3 puntos")
        return [[[tuple(p[:2]) for p in pts]]]
    if tipo == "pais":
        g = _cargar_paises()
        geom = g.get(nombre.upper()) if len(nombre) == 3 else None
        geom = geom or g.get(_n(nombre))
        if geom is None:
            raise ValueError(f"No encuentro el país «{nombre}»")
        return poligonos(geom)
    if tipo == "estado":
        g = _cargar_estados()
        iso, _, resto = nombre.partition(":")
        if resto:
            geom = g.get(f"estado:{iso.upper()}:{_n(resto)}") or g.get(f"estado:{_n(resto)}")
        else:
            geom = g.get(f"estado:{_n(nombre)}")
        if geom is None:
            raise ValueError(f"No encuentro el estado «{nombre}»")
        return poligonos(geom)
    raise ValueError(f"Zona «{clave}» sin tipo conocido (pais:, estado:, territorio:)")


def caja_de(polys):
    xs = [p[0] for poly in polys for ring in poly[:1] for p in ring]
    ys = [p[1] for poly in polys for ring in poly[:1] for p in ring]
    return min(xs), max(xs), min(ys), max(ys)
