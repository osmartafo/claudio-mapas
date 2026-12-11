"""Nombre y lema del canal en un solo lugar. Se pueden cambiar con STORY_MARCA y STORY_LEMA."""
import os

_viejos = {"", "EL PORQUÉ", "EL PORQUE", "FRONTERAS"}  # nombres viejos que se cambian por STORY
NOMBRE = os.environ.get("STORY_MARCA", "STORY")
NOMBRE = "STORY" if NOMBRE.strip().upper() in _viejos else NOMBRE
LEMA = os.environ.get("STORY_LEMA", "Detrás de todo hay una historia")
LEMA = "Detrás de todo hay una historia" if LEMA.strip() in ("", "Todo tiene una razón") else LEMA
