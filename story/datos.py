"""Dónde guarda STORY lo que tiene que sobrevivir a una actualización, y limpieza del disco.

En Railway eso solo pasa si hay un volumen montado en /data. Sin volumen, cada actualización borra temas hechos,
estado del piloto y tokens de YouTube y TikTok, así que el bot lo avisa en vez de seguir como si nada.
"""
import glob, json, os, shutil, tempfile, time


def guardar_json(ruta, datos, indent=None):
    """Escribe el JSON completo en un archivo aparte y lo cambia de un golpe: un corte a la mitad nunca deja el archivo roto."""
    carpeta = os.path.dirname(os.path.abspath(ruta))
    os.makedirs(carpeta, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(ruta) + ".", suffix=".tmp", dir=carpeta)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=indent)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, ruta)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def persistente():
    return os.path.isdir("/data") or bool(os.environ.get("STORY_DATOS"))


def en_produccion():
    return any(os.environ.get(k) for k in ("RAILWAY_ENVIRONMENT", "RAILWAY_ENVIRONMENT_NAME", "RAILWAY_PROJECT_ID"))


def falta_volumen():
    """True cuando corre en Railway sin disco permanente."""
    return en_produccion() and not persistente()


def limpiar_videos(carpeta, dias=None):
    """Borra los archivos pesados (mp4, wav, mp3, cuadros) de los videos de hace más de STORY_DIAS_VIDEOS días (14 por
    omisión). Deja spec.json, palabras.json y descripcion.txt, que sirven al filtro anticopia y para no repetir temas.
    Las carpetas de cuadros 3D (escena3d_*) de esos videos se borran completas, y las copias para Instagram y Telegram
    (_ig*.mp4, _tg.mp4) se borran al día siguiente: se vuelven a sacar del original si hacen falta."""
    dias = float(dias if dias is not None else os.environ.get("STORY_DIAS_VIDEOS", "14"))
    ahora = time.time()
    limite, borrados = ahora - dias * 86400, 0
    for ruta in glob.glob(os.path.join(carpeta, "*", "*")):
        try:
            viejo = os.path.getmtime(ruta) < limite
            if os.path.isdir(ruta):
                if viejo and os.path.basename(ruta).startswith(("escena3d_", "dialogo")):
                    shutil.rmtree(ruta, ignore_errors=True)
                    borrados += 1
                continue
            nombre = os.path.basename(ruta)
            copia = nombre.endswith(".mp4") and ("_ig" in nombre or nombre.endswith("_tg.mp4"))
            if (viejo and nombre.endswith((".mp4", ".wav", ".mp3", ".png", ".jpg", ".npy"))) or \
                    (copia and os.path.getmtime(ruta) < ahora - 86400):
                os.remove(ruta)
                borrados += 1
        except OSError:
            pass
    return borrados


def libre_gb(carpeta):
    """Espacio libre del disco donde está la carpeta, en GB."""
    while carpeta and not os.path.exists(carpeta):
        carpeta = os.path.dirname(carpeta)
    return shutil.disk_usage(carpeta or "/").free / 1024 ** 3


def asegurar_espacio(carpeta, minimo_gb=None):
    """Antes de pagar un video: limpia lo viejo y, si aun así queda menos de STORY_MIN_GB libres (2 por omisión),
    limpia más fuerte (videos de más de 2 días). Si no alcanza, falla antes de gastar en guion y voz."""
    minimo = float(minimo_gb if minimo_gb is not None else os.environ.get("STORY_MIN_GB", "2"))
    limpiar_videos(carpeta)
    if libre_gb(carpeta) >= minimo:
        return
    limpiar_videos(carpeta, dias=2)
    libre = libre_gb(carpeta)
    if libre < minimo:
        raise RuntimeError(f"Queda poco disco ({libre:.1f} GB libres, se necesitan {minimo:g}). "
                           "Borra videos viejos o agranda el volumen de Railway.")
