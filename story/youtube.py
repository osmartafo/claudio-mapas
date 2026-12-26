"""Subir el video a YouTube con la YouTube Data API v3.

Variables
  YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET   del cliente OAuth "App de escritorio" del proyecto naked publicador
  YOUTUBE_REFRESH_TOKEN                      opcional; lo que se conecta con /youtube siempre gana sobre esta variable
  YOUTUBE_PRIVACIDAD                         private (por defecto), unlisted o public

Conexión (una sola vez): el bot manda un enlace, el dueño entra con la cuenta del canal,
el navegador termina en una página de localhost que no carga, y esa dirección completa se le pega al bot.
Mientras Google no audite la app, YouTube deja los videos subidos por API en privado.
"""
import json, os, re, time, urllib.parse
import requests

from .datos import guardar_json

REDIRECCION = "http://localhost:8765"
ALCANCE = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
CARPETA = os.environ.get("STORY_DATOS") or ("/data" if os.path.isdir("/data") else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ARCHIVO = os.path.join(CARPETA, "youtube.json")


def _cliente():
    secreto = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
    if not secreto:  # por si se guardó en Railway con otro nombre (los secretos de Google empiezan con GOCSPX)
        secreto = next((v.strip() for v in os.environ.values() if v.strip().startswith("GOCSPX-")), "")
    return os.environ.get("YOUTUBE_CLIENT_ID", "").strip(), secreto


def tiene_cliente():
    i, s = _cliente()
    return bool(i and s)


def _permisos():
    """Permisos guardados, del más nuevo al más viejo: primero el de /youtube y luego el de la variable."""
    try:
        with open(ARCHIVO) as f:
            guardado = json.load(f).get("refresh_token")
    except Exception:
        guardado = None
    return list(dict.fromkeys(x for x in (guardado, os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()) if x))


def _refresh():
    return next(iter(_permisos()), None)


def configurado():
    return tiene_cliente() and bool(_refresh())


def enlace_conexion():
    i, _ = _cliente()
    q = {"client_id": i, "redirect_uri": REDIRECCION, "response_type": "code", "scope": ALCANCE,
         "access_type": "offline", "prompt": "consent", "include_granted_scopes": "true"}
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(q)


def parece_respuesta(texto):
    return "localhost:8765" in texto and "code=" in texto


def conectar(texto):
    """Recibe la dirección de localhost que pegó el dueño y guarda el permiso permanente."""
    m = re.search(r"[?&]code=([^&\s]+)", texto)
    if not m:
        raise RuntimeError("No encontré el código en esa dirección")
    i, s = _cliente()
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "code": urllib.parse.unquote(m.group(1)), "client_id": i, "client_secret": s,
        "redirect_uri": REDIRECCION, "grant_type": "authorization_code"}, timeout=30)
    d = r.json()
    if not r.ok or not d.get("refresh_token"):
        raise RuntimeError(f"Google dijo {d.get('error_description') or d.get('error') or r.text[:200]}")
    guardar_json(ARCHIVO, {"refresh_token": d["refresh_token"]})
    return canal(_acceso())


def _acceso():
    i, s = _cliente()
    d = {}
    for permiso in _permisos() or [None]:
        r = requests.post("https://oauth2.googleapis.com/token", data={
            "client_id": i, "client_secret": s, "refresh_token": permiso, "grant_type": "refresh_token"}, timeout=30)
        try:
            d = r.json()
        except ValueError:
            d = {"error": f"error {r.status_code}"}
        if r.ok and d.get("access_token"):
            return d["access_token"]
    raise RuntimeError(f"Google dijo {d.get('error_description') or d.get('error')}. Vuelve a conectar con /youtube")


MAX_DIA = int(os.environ.get("YOUTUBE_MAX_DIA", "6"))  # la cuota gratis de la API alcanza para unas 6 subidas al día


def dia_cuota():
    """El día de la cuota de YouTube: Google la reinicia a medianoche en California, no en México ni en UTC."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")


def canal(token=None):
    token = token or _acceso()
    r = requests.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet", "mine": "true"},
                     headers={"Authorization": f"Bearer {token}"}, timeout=30)
    items = r.json().get("items") or []
    return items[0]["snippet"]["title"] if items else "tu canal"


def _enviar(destino, ruta_video, tam, intentos=5):
    """Sube el archivo. Si se corta o YouTube falla (5xx), pregunta cuánto recibió y sigue desde ahí, sin empezar otra
    subida (cada una gasta 1600 unidades de la cuota diaria y podría dejar el video dos veces)."""
    desde, ultimo = 0, "sin respuesta"
    for n in range(intentos):
        try:
            if n:
                time.sleep(min(60, 5 * 2 ** (n - 1)))
                q = requests.put(destino, headers={"Content-Length": "0", "Content-Range": f"bytes */{tam}"}, timeout=60)
                if q.status_code in (200, 201):
                    return q.json()
                if q.status_code == 308:
                    m = re.search(r"-(\d+)$", q.headers.get("Range", ""))
                    desde = int(m.group(1)) + 1 if m else 0
                elif q.status_code < 500:
                    raise RuntimeError(f"YouTube dijo {q.status_code}: {q.text[:300]}")
                else:
                    ultimo = f"{q.status_code}: {q.text[:200]}"
                    continue
            cab = {"Content-Type": "video/mp4", "Content-Length": str(tam - desde)}
            if desde:
                cab["Content-Range"] = f"bytes {desde}-{tam - 1}/{tam}"
            with open(ruta_video, "rb") as f:
                f.seek(desde)
                s = requests.put(destino, data=f, headers=cab, timeout=900)
            if s.status_code in (200, 201):
                return s.json()
            if s.status_code != 308 and s.status_code < 500:
                raise RuntimeError(f"YouTube dijo {s.status_code}: {s.text[:300]}")
            ultimo = f"{s.status_code}: {s.text[:200]}"
        except (requests.ConnectionError, requests.Timeout) as err:
            ultimo = type(err).__name__
    raise RuntimeError(f"YouTube no terminó de recibir el video tras {intentos} intentos ({ultimo})")


def subir(ruta_video, texto, privacidad=None, horizontal=False):
    texto = texto.replace("<", "").replace(">", "")  # YouTube rechaza el video completo si trae estos signos
    titulo, _, resto = texto.partition("\n")
    titulo = titulo.strip()[:90].strip() or "STORY"
    if not horizontal and "#shorts" not in titulo.lower():
        titulo = (titulo + " #Shorts")[:100]
    cuerpo = {
        "snippet": {"title": titulo, "description": resto.strip()[:4900], "categoryId": "27",
                    "defaultLanguage": "es", "defaultAudioLanguage": "es"},
        "status": {"privacyStatus": privacidad or os.environ.get("YOUTUBE_PRIVACIDAD", "private"), "selfDeclaredMadeForKids": False},
    }
    token = _acceso()
    tam = os.path.getsize(ruta_video)
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/videos",
                      params={"uploadType": "resumable", "part": "snippet,status"},
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                               "X-Upload-Content-Length": str(tam), "X-Upload-Content-Type": "video/mp4"},
                      data=json.dumps(cuerpo), timeout=60)
    if not r.ok:
        raise RuntimeError(f"YouTube dijo {r.status_code}: {r.text[:300]}")
    vid = _enviar(r.headers["Location"], ruta_video, tam)["id"]
    return f"https://www.youtube.com/watch?v={vid}" if horizontal else f"https://youtube.com/shorts/{vid}"
