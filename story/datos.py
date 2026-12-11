"""Dónde guarda STORY lo que tiene que sobrevivir a una actualización, y limpieza del disco.

En Railway eso solo pasa si hay un volumen montado en /data. Sin volumen, cada actualización borra temas hechos,
estado del piloto y tokens de YouTube y TikTok, así que el bot lo avisa en vez de seguir como si nada.
"""
import glob, os, time


def persistente():
    return os.path.isdir("/data") or bool(os.environ.get("STORY_DATOS"))


def en_produccion():
    return any(os.environ.get(k) for k in ("RAILWAY_ENVIRONMENT", "RAILWAY_ENVIRONMENT_NAME", "RAILWAY_PROJECT_ID"))


def falta_volumen():
    """True cuando corre en Railway sin disco permanente."""
    return en_produccion() and not persistente()


def limpiar_videos(carpeta, dias=None):
    """Borra los archivos pesados (mp4, wav, mp3, cuadros) de los videos de hace más de STORY_DIAS_VIDEOS días (14 por
    omisión). Deja spec.json, palabras.json y descripcion.txt, que sirven al filtro anticopia y para no repetir temas."""
    dias = float(dias if dias is not None else os.environ.get("STORY_DIAS_VIDEOS", "14"))
    limite, borrados = time.time() - dias * 86400, 0
    for ruta in glob.glob(os.path.join(carpeta, "*", "*")):
        if os.path.isfile(ruta) and ruta.endswith((".mp4", ".wav", ".mp3", ".png", ".jpg", ".npy")) \
                and os.path.getmtime(ruta) < limite:
            try:
                os.remove(ruta)
                borrados += 1
            except OSError:
                pass
    return borrados
