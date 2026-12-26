"""Motor diorama de STORY: relieve real con luz de cine para los videos de modo "mapas".

STORY_MOTOR=diorama (por defecto) o clasico. Si el diorama falla al armarse o al dibujarse, el video se hace con
el motor clásico (motor.Short): nunca se queda sin video.
STORY_CALIDAD=rapida|normal|maxima elige el perfil de render (ver render.py).

Este paquete no importa skia ni el motor clásico: la fábrica le pasa una función que arma el Short clásico.
"""
import os
import traceback


def motor_elegido():
    m = (os.environ.get("STORY_MOTOR") or "diorama").strip().lower()
    return "clasico" if m in ("clasico", "clásico", "skia", "plano") else "diorama"


class ShortConRespaldo:
    """Envuelve al ShortDiorama: misma interfaz; si el render del diorama truena, dibuja con el motor clásico."""

    def __init__(self, diorama, clasico, aviso=None):
        self._d = diorama
        self._clasico = clasico
        self._aviso = aviso or (lambda *a: None)
        self.motor = "diorama"

    def __getattr__(self, nombre):
        return getattr(self._d, nombre)

    def render(self, salida, voz_mp3=None, musica_wav=None, progreso=None, sfx_wav=None):
        try:
            return self._d.render(salida, voz_mp3=voz_mp3, musica_wav=musica_wav, progreso=progreso, sfx_wav=sfx_wav)
        except Exception as err:
            print("Diorama falló al dibujar, uso el motor clásico:", err)
            traceback.print_exc()
            self._aviso("El diorama falló, armo el video con el mapa clásico")
            _registrar(err)
            short = self._clasico()
            self._d = short
            self.motor = "clasico"
            return short.render(salida, voz_mp3=voz_mp3, musica_wav=musica_wav, progreso=progreso, sfx_wav=sfx_wav)


def _registrar(err):
    try:
        from .. import monitor
        monitor.registrar("diorama", str(err)[:500], "")
    except Exception:
        pass


def sirve(spec):
    """El diorama solo dibuja mapas en vertical. Las curiosidades y toda escena 3D van al motor clásico: aquí saldrían
    como un mapa vacío, sin el objeto del que se habla."""
    return spec.get("formato") != "horizontal" and (spec.get("modo") or "mapas") == "mapas" and \
        not any(e.get("tipo") == "3d" for e in spec.get("escenas") or [] if isinstance(e, dict))


def crear_short(spec, voz, clasico, aviso=None):
    """Short para un video de mapas. `clasico` es una función sin argumentos que arma el motor.Short."""
    if motor_elegido() == "clasico" or not sirve(spec):
        return clasico()
    try:
        from .motor import ShortDiorama
        return ShortConRespaldo(ShortDiorama(spec, voz), clasico, aviso)
    except Exception as err:
        print("Diorama no disponible, uso el motor clásico:", err)
        traceback.print_exc()
        _registrar(err)
        return clasico()
