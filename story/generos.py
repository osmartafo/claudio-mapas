"""Tipos de video apagados. Un tipo apagado no sale en los menús, ni en las ideas, ni en el piloto, y no se produce aunque lo pidan.
Hoy todos están prendidos. Para apagar uno pon su nombre en la variable STORY_APAGADOS de Railway (por ejemplo "amor")."""
import os

APAGADOS = {g.strip() for g in os.environ.get("STORY_APAGADOS", "").split(",") if g.strip()}
AVISO = {"amor": "💘 Los cortos de amor están apagados por ahora. Pídeme otro tipo de video."}


def apagado(modo):
    return modo in APAGADOS


def aviso(modo):
    return AVISO.get(modo, "Ese tipo de video está apagado por ahora.")
