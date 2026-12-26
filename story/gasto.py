"""Cuánto se va gastando: dólares de Claude (calculados con los precios publicados) y letras de voz de ElevenLabs.

Se guarda por mes en gasto.json, junto a los ajustes. Es una cuenta aproximada para el dueño: la oficial es la de cada
proveedor. Si algo falla al anotar, se ignora: nunca detiene un video.
"""
import json
import os
import threading
import time

# dólares por millón de tokens: entrada, salida (platform.claude.com/docs/en/about-claude/pricing, dic 2026).
# Guardar en caché cuesta 1.25 veces la entrada y leer de caché 0.1 o menos.
PRECIOS = {"claude-haiku-5-5": (0.10, 0.50), "claude-haiku-4-5": (1.0, 5.0), "claude-sonnet-5": (2.0, 10.0), "claude-sonnet-4": (3.0, 15.0),
           "claude-opus-5-5": (4.0, 20.0), "claude-opus-5-6": (4.0, 20.0), "claude-opus": (5.0, 25.0)}
LARGO_HAIKU = (100_000, (0.50, 2.50))  # Haiku 5.5 cobra más cuando el pedido pasa de 100 mil tokens
BUSQUEDA = 0.01
_candado = threading.Lock()


def _ruta():
    from . import ajustes
    return os.path.join(ajustes.CARPETA, "gasto.json")


def _leer():
    try:
        with open(_ruta(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _sumar(**cuanto):
    from .datos import guardar_json
    try:
        with _candado:
            d = _leer()
            m = d.setdefault(time.strftime("%Y-%m"), {})
            for k, v in cuanto.items():
                m[k] = round(m.get(k, 0) + v, 6)
            guardar_json(_ruta(), dict(sorted(d.items())[-24:]))
    except Exception as err:
        print("gasto:", err)


def costo(modelo, uso):
    """Dólares de una llamada a Claude, o None si no conozco el precio de ese modelo."""
    n = lambda k: getattr(uso, k, None) or 0
    precio = next((p for k, p in sorted(PRECIOS.items(), key=lambda x: -len(x[0])) if str(modelo).startswith(k)), None)
    if precio is None:
        return None
    entrada, guarda, lee = n("input_tokens"), n("cache_creation_input_tokens"), n("cache_read_input_tokens")
    if str(modelo).startswith("claude-haiku-5-5") and entrada + guarda + lee > LARGO_HAIKU[0]:
        precio = LARGO_HAIKU[1]
    busquedas = getattr(getattr(uso, "server_tool_use", None), "web_search_requests", None) or 0
    return ((entrada + 1.25 * guarda + 0.1 * lee) * precio[0] + n("output_tokens") * precio[1]) / 1e6 + busquedas * BUSQUEDA


def claude(modelo, respuesta):
    """Anota una respuesta de Claude y la regresa tal cual."""
    uso = getattr(respuesta, "usage", None)
    if uso is not None:
        c = costo(modelo, uso)
        _sumar(llamadas=1, usd=c or 0, sin_precio=0 if c is not None else 1,
               busquedas=getattr(getattr(uso, "server_tool_use", None), "web_search_requests", None) or 0)
    return respuesta


def voz(texto):
    _sumar(letras=len(texto))


def video():
    _sumar(videos=1)


def mes():
    return dict({"usd": 0, "llamadas": 0, "busquedas": 0, "letras": 0, "videos": 0}, **_leer().get(time.strftime("%Y-%m"), {}))
