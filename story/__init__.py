"""STORY, fábrica de videos de naked · agencia creativa (antes FRONTERAS).

Las variables de Railway con el nombre viejo (FRONTERAS_algo) siguen sirviendo. Al cargar el paquete se copian a
STORY_algo cuando la nueva no existe, así que el cambio de nombre no obliga a tocar Railway.
"""
import os as _os

for _k, _v in list(_os.environ.items()):
    if _k.startswith("FRONTERAS_"):
        _os.environ.setdefault("STORY_" + _k[len("FRONTERAS_"):], _v)
