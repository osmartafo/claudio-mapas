"""Publicar el video como Reel en Facebook e Instagram, con una sola app de Meta.

Variables
  FACEBOOK_PAGE_ID     número de la página de Facebook
  FACEBOOK_PAGE_TOKEN  token de página (pages_manage_posts, pages_read_engagement,
                       instagram_basic, instagram_content_publish)
  INSTAGRAM_ID         opcional; si falta se busca el Instagram ligado a la página
"""
import json, os, time
import requests

V = "v21.0"
GRAPH = f"https://graph.facebook.com/{V}"


_cache = {}
VIGENCIA_TOKEN = 3600  # segundos que se reusa el token de página ya canjeado


class ErrorMeta(RuntimeError):
    """Rechazo de Meta con su código, para saber si vale la pena repetir."""

    def __init__(self, texto, codigo=None, http=None):
        super().__init__(texto)
        self.codigo, self.http = codigo, http

    @property
    def definitivo(self):
        """Token vencido o sin permisos: repetir no lo arregla."""
        return self.codigo in (10, 102, 190) or (isinstance(self.codigo, int) and 200 <= self.codigo <= 299)


def _h(token):
    """El token va en el encabezado: en la URL aparecería en los errores de red (y de ahí en los registros y en Telegram)."""
    return {"Authorization": f"Bearer {token}"}


def _aviso(*partes):
    from .monitor import limpiar
    print(limpiar(" ".join(str(x) for x in partes)))


def _token():
    """Token de página. Si en Railway pegaron un token de usuario, aquí se cambia solo por el de la página."""
    tok, vence = _cache.get("pagina", ("", 0))
    if tok and time.time() < vence:
        return tok
    tok = _token_crudo()
    try:
        r = requests.get(f"{GRAPH}/{os.environ['FACEBOOK_PAGE_ID']}", params={"fields": "access_token"}, headers=_h(tok), timeout=30)
        if r.ok and r.json().get("access_token"):
            tok = r.json()["access_token"]
            _cache["pagina"] = (tok, time.time() + VIGENCIA_TOKEN)  # solo se guarda el canje bueno
    except Exception as err:
        _aviso("No pude canjear el token de Meta, uso el original esta vez:", err)
    return tok


def _token_crudo():
    """El token de Meta, aunque se haya guardado en Railway con otro nombre (todos empiezan con EAA)."""
    if os.environ.get("FACEBOOK_PAGE_TOKEN"):
        return os.environ["FACEBOOK_PAGE_TOKEN"].strip()
    for k, v in os.environ.items():
        if v.strip().startswith("EAA") and len(v.strip()) > 80:
            return v.strip()
    return ""


def configurado():
    return bool(os.environ.get("FACEBOOK_PAGE_ID") and _token_crudo())


def _revisa(r):
    if not r.ok:
        codigo = None
        try:
            err = r.json().get("error", {})
            msg = err.get("error_user_msg") or err.get("message") or r.text
            codigo = err.get("code")
        except Exception:
            msg = r.text
        if codigo in (102, 190):
            _cache.pop("pagina", None)  # ese token ya no sirve: el siguiente intento canjea uno nuevo
        raise ErrorMeta(f"Meta dijo {r.status_code}: {str(msg)[:300]}", codigo, r.status_code)
    return r.json()


# ---------------- Facebook ----------------
def _reel_ya_salio(video_id, token):
    """¿Facebook ya publicó (o está publicando) este reel?"""
    try:
        r = requests.get(f"{GRAPH}/{video_id}", params={"fields": "status"}, headers=_h(token), timeout=30)
        fase = ((r.json().get("status") or {}).get("publishing_phase") or {}) if r.ok else {}
        return fase.get("status") in ("complete", "in_progress") or fase.get("publish_status") == "published"
    except Exception:
        return False


def _cerrar_reel(pagina, token, video_id, descripcion):
    """Paso final. Si se corta la red o Meta falla (5xx), el reel pudo salir de todos modos: primero se pregunta, y si no
    salió se repite este paso con el mismo video, que no crea un segundo reel."""
    for n in range(3):
        try:
            return _revisa(requests.post(f"{GRAPH}/{pagina}/video_reels", data={
                "upload_phase": "finish", "video_id": video_id, "video_state": "PUBLISHED",
                "description": descripcion[:2000], "access_token": token}, timeout=120))
        except (requests.RequestException, ErrorMeta) as err:
            if isinstance(err, ErrorMeta) and (err.http or 0) < 500:
                raise
            _aviso("Facebook no confirmó el reel, reviso si salió:", err)
            time.sleep(15 * (n + 1))
            if _reel_ya_salio(video_id, token):
                return None
            if n == 2:
                raise


def publicar_reel(ruta_video, descripcion):
    pagina, token = os.environ["FACEBOOK_PAGE_ID"], _token()
    d = _revisa(requests.post(f"{GRAPH}/{pagina}/video_reels", data={"upload_phase": "start", "access_token": token}, timeout=60))
    video_id = d["video_id"]
    tam = os.path.getsize(ruta_video)
    with open(ruta_video, "rb") as f:
        _revisa(requests.post(f"https://rupload.facebook.com/video-upload/{V}/{video_id}",
                              headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(tam)},
                              data=f, timeout=600))
    _cerrar_reel(pagina, token, video_id, descripcion)
    _subidos[os.path.abspath(ruta_video)] = video_id
    return f"https://www.facebook.com/reel/{video_id}"


_subidos = {}  # video local -> id del video ya subido a Facebook, para que Instagram lo tome de ahí


def _url_en_facebook(ruta_video):
    """Una dirección pública del video alojado en Facebook. Si aún no se subió, se sube oculto (sin publicar)."""
    token, pagina = _token(), os.environ["FACEBOOK_PAGE_ID"]
    vid = _subidos.get(os.path.abspath(ruta_video))
    if not vid:
        with open(ruta_video, "rb") as f:
            d = _revisa(requests.post(f"https://graph-video.facebook.com/{V}/{pagina}/videos",
                                      data={"published": "false", "no_story": "true", "access_token": token},
                                      files={"source": ("video.mp4", f, "video/mp4")}, timeout=900))
        vid = _subidos[os.path.abspath(ruta_video)] = d["id"]  # si Instagram pide otro intento, no se sube de nuevo
    for _ in range(60):
        r = requests.get(f"{GRAPH}/{vid}", params={"fields": "source"}, headers=_h(token), timeout=30)
        if r.ok and r.json().get("source"):
            return r.json()["source"]
        time.sleep(5)
    raise RuntimeError("Facebook no entregó la dirección del video para Instagram")


# ---------------- Instagram ----------------
def instagram_id():
    if os.environ.get("INSTAGRAM_ID"):
        return os.environ["INSTAGRAM_ID"]
    d = _revisa(requests.get(f"{GRAPH}/{os.environ['FACEBOOK_PAGE_ID']}",
                             params={"fields": "instagram_business_account"}, headers=_h(_token()), timeout=30))
    ig = (d.get("instagram_business_account") or {}).get("id")
    if not ig:
        raise RuntimeError("La página de Facebook no tiene un Instagram profesional ligado")
    return ig


def instagram_configurado():
    if not configurado():
        return False
    try:
        instagram_id()
        return True
    except Exception:
        return False


def _diagnostico_instagram(ig, contenedor, token):
    """Deja en el registro de errores todo lo que Meta dice del rechazo, para encontrar la causa de raíz."""
    import logging
    datos = {}
    for nombre, url, campos in [
        ("contenedor", f"{GRAPH}/{contenedor}", "status_code,status,id"),
        ("cuenta", f"{GRAPH}/{ig}", "username,followers_count,media_count"),
        ("cupo", f"{GRAPH}/{ig}/content_publishing_limit", "quota_usage,config"),
    ]:
        try:
            datos[nombre] = requests.get(url, params={"fields": campos}, headers=_h(token), timeout=30).json()
        except Exception as err:
            datos[nombre] = str(err)
    try:
        datos["permisos"] = requests.get(f"{GRAPH}/me/permissions", headers=_h(_token_crudo()), timeout=30).json()
    except Exception as err:
        datos["permisos"] = str(err)
    logging.error(f"Diagnóstico de Instagram: {json.dumps(datos, ensure_ascii=False)[:2500]}")


def ya_publicado(ig, token, descripcion, desde):
    """Liga del reel si ya aparece en la cuenta con este texto desde la hora indicada. Sirve para no publicar dos veces
    cuando media_publish truena por red o tiempo después de haber publicado."""
    try:
        r = requests.get(f"{GRAPH}/{ig}/media", params={"fields": "id,caption,timestamp,permalink", "limit": 10},
                                         headers=_h(token), timeout=30).json()
    except Exception:
        return None
    inicio = (descripcion or "")[:80].strip()
    for m in r.get("data") or []:
        try:
            import calendar
            hora = calendar.timegm(time.strptime(m.get("timestamp", "")[:19], "%Y-%m-%dT%H:%M:%S"))  # Meta da la hora en UTC
        except Exception:
            hora = desde
        if inicio and (m.get("caption") or "").strip().startswith(inicio) and hora >= desde - 120:
            return m.get("permalink") or "https://www.instagram.com/"
    return None


def _esperar_y_publicar(ig, contenedor, token, descripcion=""):
    for _ in range(90):
        st = _revisa(requests.get(f"{GRAPH}/{contenedor}", params={"fields": "status_code,status"}, headers=_h(token), timeout=30))
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            _diagnostico_instagram(ig, contenedor, token)
            raise RuntimeError(f"Instagram no pudo procesar el video: {st.get('status')}")
        time.sleep(5)
    else:
        raise RuntimeError("Instagram tardó demasiado en procesar el video")
    antes = time.time()
    try:
        p = _revisa(requests.post(f"{GRAPH}/{ig}/media_publish", data={"creation_id": contenedor, "access_token": token}, timeout=60))
    except Exception:
        time.sleep(15)  # pudo publicarse aunque la respuesta no llegó: se revisa antes de dejar que se reintente
        liga = ya_publicado(ig, token, descripcion, antes)
        if liga:
            return liga
        raise
    # desde aquí el reel YA está publicado: nada de lo que siga puede provocar otro intento
    try:
        link = _revisa(requests.get(f"{GRAPH}/{p['id']}", params={"fields": "permalink"}, headers=_h(token), timeout=30))
        return link.get("permalink") or "https://www.instagram.com/"
    except Exception:
        print("Instagram publicó pero no dio la liga; se usa la liga general")
        return "https://www.instagram.com/"


RECETAS_IG = [
    # 1080x1920 H.264 main, 30 fps, GOP cerrado, sin B frames, AAC 48 kHz
    ["-vf", "scale=1080:1920,setsar=1", "-c:v", "libx264", "-profile:v", "main", "-level:v", "4.1", "-pix_fmt", "yuv420p",
     "-r", "30", "-vsync", "cfr", "-g", "60", "-keyint_min", "60", "-sc_threshold", "0", "-bf", "0",
     "-preset", "veryfast", "-crf", "21", "-maxrate", "8M", "-bufsize", "16M",
     "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2"],
    # más ligera: 720x1280, perfil high 4.0, bitrate fijo bajo, audio 44.1 kHz
    ["-vf", "scale=720:1280,setsar=1", "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.0", "-pix_fmt", "yuv420p",
     "-r", "30", "-vsync", "cfr", "-g", "30", "-preset", "medium", "-b:v", "3500k", "-maxrate", "4M", "-bufsize", "8M",
     "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2"],
]


def _duracion(ruta):
    import subprocess
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", ruta],
                                    capture_output=True, text=True).stdout.strip())
    except Exception:
        return 0.0


def _copia_para_instagram(ruta_video, receta=0, acelerar=1.0):
    """Instagram es muy exigente con el formato. Cada receta es una copia distinta que cumple sus especificaciones;
    si Instagram rechaza una, se intenta la siguiente. acelerar > 1 acorta el video para que quepa en 90 s."""
    import subprocess
    salida = os.path.splitext(ruta_video)[0] + f"_ig{receta}{'r' if acelerar > 1 else ''}.mp4"
    if os.path.exists(salida) and os.path.getmtime(salida) >= os.path.getmtime(ruta_video):
        return salida
    args = list(RECETAS_IG[receta])
    if acelerar > 1:
        vf = args.index("-vf") + 1
        args[vf] = f"setpts=PTS/{acelerar:.4f}," + args[vf]
        args = args + ["-af", f"atempo={acelerar:.4f}"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", ruta_video, "-map_metadata", "-1"] + args +
                   ["-movflags", "+faststart", salida], check=True)
    return salida


def publicar_instagram(ruta_video, descripcion):
    """Prueba varias copias del video, porque Instagram a veces rechaza una sin decir por qué (error 2207076)."""
    ig, token = instagram_id(), _token()
    dur = _duracion(ruta_video)
    intentos = [(0, 1.0), (1, 1.0)]
    if dur > 89.5:  # algunas cuentas solo aceptan Reels de hasta 90 s por la API
        intentos.append((1, dur / 89.0))
    ultimo = None
    for n, (receta, acel) in enumerate(intentos):
        try:
            copia = _copia_para_instagram(ruta_video, receta, acel)
        except Exception as err:
            _aviso("No pude preparar la copia para Instagram:", err)
            copia = ruta_video
        for intento in range(2):
            try:
                return _publicar_instagram(ig, token, copia, descripcion, usar_facebook=(n == len(intentos) - 1))
            except Exception as err:
                if getattr(err, "definitivo", False):
                    raise
                ultimo = err
                _aviso(f"Instagram receta {receta} intento {intento + 1} falló:", err)
                if "procesar" not in str(err):  # error de red o de Meta, vale la pena repetir igual
                    time.sleep(20 * (intento + 1))
                    continue
                break  # Instagram no aceptó esta copia, se pasa a la siguiente receta
    raise ultimo


def _publicar_instagram(ig, token, ruta_video, descripcion, usar_facebook=True):
    base = {"media_type": "REELS", "caption": descripcion[:2200], "share_to_feed": "true", "access_token": token}
    # camino 0 (el recomendado por Meta): Instagram descarga el video desde una dirección pública del propio bot
    try:
        from . import monitor
        url_propia = monitor.compartir_video(ruta_video)
    except Exception:
        url_propia = None
    if url_propia:
        try:
            d = _revisa(requests.post(f"{GRAPH}/{ig}/media", data=dict(base, video_url=url_propia), timeout=60))
            return _esperar_y_publicar(ig, d["id"], token, descripcion)
        except Exception as err:
            if getattr(err, "definitivo", False):
                raise
            _aviso("Instagram desde la dirección del bot falló:", err)
    # camino 1: subida directa del archivo
    try:
        d = _revisa(requests.post(f"{GRAPH}/{ig}/media", data=dict(base, upload_type="resumable"), timeout=60))
        contenedor = d["id"]
        destino = d.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{V}/{contenedor}"
        datos = open(ruta_video, "rb").read()
        _revisa(requests.post(destino, headers={"Authorization": f"OAuth {token}", "offset": "0",
                                                "file_size": str(len(datos))}, data=datos, timeout=600))
        return _esperar_y_publicar(ig, contenedor, token, descripcion)
    except Exception as err:
        _aviso("Instagram directo falló:", err)
        if not usar_facebook or getattr(err, "definitivo", False):
            raise
    # camino 2: Instagram toma el video desde la copia alojada en Facebook
    url = _url_en_facebook(ruta_video)
    print("Instagram toma el video desde Facebook")
    d = _revisa(requests.post(f"{GRAPH}/{ig}/media", data=dict(base, video_url=url), timeout=60))
    return _esperar_y_publicar(ig, d["id"], token, descripcion)


