"""El autodiagnóstico de STORY: revisa cada servicio y cada pieza del bot, repara solo lo que puede y, para lo que depende
del dueño (una llave vencida, saldo), dice qué hacer paso por paso.

  revisar()              todas las revisiones, en paralelo. completa=True también dibuja un cuadro 3D y prueba el relieve
  reparar(id)            una reparación que el dueño pide con un botón
  autorreparar()         lo que se arregla solo, sin preguntar, porque no borra nada que sirva ni gasta créditos
  listo_para_producir()  antes de pagar un guion: si no hay saldo o voz, se sabe aquí y no a la mitad
  receta(error)          de un texto de error a sus pasos

Cada revisión regresa {"id", "nombre", "estado", "detalle", "pasos", "reparar"}. Estados: ok, aviso (funciona, pero ojo),
mal (no funciona) y apagado (no está conectado y no hace falta). Ninguna revisión publica nada; la de Claude pide una sola
palabra y cuesta menos de una milésima de centavo.
"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait

import requests

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICONO = {"ok": "✅", "aviso": "🟡", "mal": "🔴", "apagado": "⚪"}
LETRAS_VIDEO = 1100  # letras que se graban en un video típico
_RAILWAY = "Entra a railway.com, abre el proyecto y el servicio claudio-mapas, y ve a la pestaña Variables"

# ---------------------------------------------------------------- pasos para lo que depende del dueño
PASOS = {
    "claude_saldo": ("Claude se quedó sin saldo", [
        "Entra a platform.claude.com con tu cuenta", "Abre Billing y agrega saldo (con 5 dólares alcanza para muchos videos)",
        "No hay que tocar nada en Railway. Regresa aquí y toca Revisar otra vez"]),
    "claude_llave": ("La llave de Claude no sirve", [
        "Entra a platform.claude.com y abre API Keys", "Crea una llave nueva y cópiala", _RAILWAY,
        "Cambia el valor de ANTHROPIC_API_KEY por la llave nueva y guarda", "El bot se reinicia solo en un par de minutos"]),
    "claude_modelo": ("El modelo de Claude configurado ya no existe", [
        _RAILWAY, "Cambia STORY_MODELO a claude-haiku-5-5, o quita esa variable para usar el de fábrica"]),
    "voz_creditos": ("ElevenLabs se quedó sin créditos", [
        "Entra a elevenlabs.io y abre Subscription", "Espera a que se renueven tus créditos en la fecha que marca, o sube de plan",
        "No hay que tocar nada en Railway"]),
    "voz_llave": ("La llave de ElevenLabs no sirve", [
        "Entra a elevenlabs.io, abre tu perfil y luego API Keys", "Crea una llave nueva con permiso de Text to Speech, Speech to Text y User (lectura)",
        _RAILWAY, "Cambia el valor de ELEVENLABS_API_KEY y guarda"]),
    "voz_escucha": ("Tu llave de ElevenLabs puede hablar, pero no puede escuchar", [
        "Entra a elevenlabs.io y abre API Keys", "Edita la llave de STORY y activa el permiso Speech to Text (también User, en lectura)",
        "Guarda y mándame otra vez la nota de voz: no hay que tocar nada en Railway", "Mientras tanto escríbeme, eso sí funciona"]),
    "voz_permiso": ("La llave de ElevenLabs no me deja ver tus créditos", [
        "Entra a elevenlabs.io y abre API Keys", "Edita la llave de STORY y activa User (lectura) y Speech to Text, que es lo que me deja oír tus notas de voz",
        "No es urgente: las voces pueden seguir funcionando. Solo así puedo avisarte antes de que se acaben"]),
    "meta_token": ("El permiso de Facebook e Instagram ya no sirve", [
        "Entra a business.facebook.com, abre Configuración y luego Usuarios del sistema", "Elige tu usuario del sistema y toca Generar token",
        "Elige la app del canal y, en vencimiento, Nunca",
        "Marca estos permisos: pages_show_list, pages_read_engagement, pages_manage_posts, instagram_basic, instagram_content_publish",
        "Copia el token (empieza con EAA)", _RAILWAY, "Cambia el valor de la variable {variable} por el token nuevo y guarda"]),
    "meta_permisos": ("Al permiso de Meta le faltan autorizaciones", [
        "Entra a business.facebook.com, abre Configuración y luego Usuarios del sistema", "Genera un token nuevo marcando también: {faltan}",
        _RAILWAY, "Cambia el valor de la variable {variable} por el token nuevo y guarda"]),
    "meta_pagina": ("No puedo abrir la página de Facebook", [
        "Revisa que FACEBOOK_PAGE_ID en Railway sea el número de tu página", "En business.facebook.com, confirma que el usuario del sistema tenga esa página asignada con control total"]),
    "instagram": ("No puedo abrir la cuenta de Instagram", [
        "Revisa que tu Instagram sea cuenta profesional (Creador o Empresa)", "En la configuración de tu página de Facebook, abre Cuentas vinculadas y conecta ese Instagram",
        "Si cambiaste de cuenta, borra el valor viejo de INSTAGRAM_ID en Railway y pon el nuevo"]),
    "youtube": ("YouTube perdió el permiso", [
        "Toca /youtube aquí en el chat", "Abre el enlace y entra con la cuenta del canal", "Copia la dirección de la página final que no carga y pégamela aquí",
        "Si esto se repite cada semana: en console.cloud.google.com abre Pantalla de consentimiento y toca Publicar la app; en modo de prueba Google vence el permiso a los 7 días"]),
    "youtube_cliente": ("Google rechazó los datos de la app de YouTube", [
        "Entra a console.cloud.google.com, abre Credenciales y luego tu cliente de tipo Escritorio", _RAILWAY,
        "Compara YOUTUBE_CLIENT_ID y el secreto (empieza con GOCSPX) y corrige el que no coincida"]),
    "tiktok": ("TikTok perdió el permiso", ["Toca /tiktok aquí en el chat", "Abre el enlace, entra con la cuenta del canal y pégame lo que te dé la página"]),
    "volumen": ("Falta el disco permanente", [
        "En Railway abre el servicio claudio-mapas", "Agrega un Volume y móntalo en /data", "Sin eso, cada actualización borra temas, piloto y permisos"]),
    "disco": ("Queda poco espacio", ["Toca Liberar espacio aquí abajo", "Si se llena seguido, en Railway abre el volumen y agrándalo"]),
    "conflicto": ("Hay dos copias del bot prendidas con el mismo token", [
        "En Railway revisa que solo un servicio use este bot", "Si lo tienes abierto en una computadora, ciérralo"]),
    "memoria": ("El servidor se quedó sin memoria", ["En Railway abre Settings del servicio y sube la memoria a 4 GB o más", "Mientras tanto, pide un video a la vez"]),
    "servicio": ("El servicio está fallando del otro lado", ["No es tu culpa ni la del bot", "Espera unos minutos y toca Revisar otra vez"]),
}
_ERRORES = (  # texto del error -> pasos. El orden importa: gana el primero
    (r"credit balance is too low", "claude_saldo"),
    (r"invalid x-api-key|authentication_error", "claude_llave"),
    (r"not_found_error.*model|model:.*not found", "claude_modelo"),
    (r"elevenlabs.*(?:quota|credits)|quota_exceeded", "voz_creditos"),
    (r"notas de voz.*dijo 40[13]", "voz_escucha"),
    (r"elevenlabs dijo 401|elevenlabs.*invalid.api.key", "voz_llave"),
    (r"meta dijo.*(?:session has expired|access token|validating)|error validating access token", "meta_token"),
    (r"invalid_grant|token has been expired or revoked|google dijo.*expired", "youtube"),
    (r"google dijo.*(?:invalid_client|client was not found)", "youtube_cliente"),
    (r"tiktok.*(?:invalid_grant|refresh_token|access_token_invalid|no está conectado)", "tiktok"),
    (r"terminated by other getupdates|conflict:", "conflicto"),
    (r"queda poco disco|no space left", "disco"),
    (r"memoryerror|cannot allocate memory|out of memory", "memoria"),
    (r"overloaded|internal server error|bad gateway|service unavailable|gateway time-?out", "servicio"),
)


def receta(error):
    """(título, pasos) para un error conocido, o None."""
    t = str(error).lower()
    for patron, clave in _ERRORES:
        if re.search(patron, t, re.S):
            return PASOS[clave]
    return None


def _r(ident, nombre, estado, detalle, pasos=None, reparar=None, **datos):
    titulo, lista = PASOS[pasos] if pasos else (None, [])
    if datos:
        lista = [re.sub(r"\{(\w+)\}", lambda m: str(datos.get(m.group(1), m.group(0))), p) for p in lista]
    return {"id": ident, "nombre": nombre, "estado": estado, "detalle": detalle, "titulo": titulo, "pasos": list(lista), "reparar": reparar}


def _variable_de(valor, si_no):
    """El nombre de la variable de Railway donde está guardada esa llave (a veces no es el nombre esperado)."""
    return next((k for k, v in os.environ.items() if valor and v.strip() == valor), si_no)


def _json(r):
    try:
        d = r.json()
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


# ---------------------------------------------------------------- servicios
def claude():
    from . import guionista
    n = "Claude (guiones)"
    llave = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not llave:
        return _r("claude", n, "mal", "falta la llave", "claude_llave")
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=30, headers={"x-api-key": llave, "anthropic-version": "2023-06-01"},
                      json={"model": guionista.MODELO, "max_tokens": 1, "messages": [{"role": "user", "content": "ok"}]})
    if r.ok:
        return _r("claude", n, "ok", f"contesta bien ({guionista.MODELO.replace('claude-', '')})")
    msg = str((_json(r).get("error") or {}).get("message") or r.text)
    if "credit balance" in msg.lower():
        return _r("claude", n, "mal", "sin saldo", "claude_saldo")
    if r.status_code in (401, 403):
        return _r("claude", n, "mal", "rechazó la llave", "claude_llave")
    if r.status_code == 404:
        return _r("claude", n, "mal", f"no existe el modelo {guionista.MODELO}", "claude_modelo")
    if r.status_code == 429 or r.status_code >= 500:
        return _r("claude", n, "aviso", "está saturado en este momento", "servicio")
    return _r("claude", n, "mal", f"contestó {r.status_code}: {msg[:120]}")


def elevenlabs():
    n = "ElevenLabs (voces)"
    llave = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not llave:
        return _r("voz", n, "mal", "falta la llave", "voz_llave")
    r = requests.get("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": llave}, timeout=30)
    d = _json(r)
    if not r.ok:
        det = d.get("detail") if isinstance(d.get("detail"), dict) else {}
        if "missing_permissions" in str(det.get("status") or det.get("code") or "") or "permission" in str(det.get("message") or "").lower():
            return _r("voz", n, "aviso", "la llave existe, pero no me deja ver tus créditos", "voz_permiso")
        if r.status_code in (401, 403):
            return _r("voz", n, "mal", "rechazó la llave", "voz_llave")
        return _r("voz", n, "aviso", f"no contesta bien ({r.status_code})", "servicio")
    usados, total = int(d.get("character_count") or 0), int(d.get("character_limit") or 0)
    quedan = max(0, total - usados)
    cuando = d.get("next_character_count_reset_unix")
    renueva = f", se renuevan el {time.strftime('%d/%m', time.gmtime(cuando))}" if cuando else ""
    texto = f"quedan {quedan:,} créditos, unos {quedan // LETRAS_VIDEO} videos{renueva}"
    if quedan < LETRAS_VIDEO:
        return dict(_r("voz", n, "mal", texto, "voz_creditos"), quedan=quedan)
    return dict(_r("voz", n, "aviso" if quedan < LETRAS_VIDEO * 5 else "ok", texto, "voz_creditos" if quedan < LETRAS_VIDEO * 5 else None), quedan=quedan)


def telegram():
    n = "Telegram"
    r = requests.get(f"https://api.telegram.org/bot{os.environ.get('TELEGRAM_TOKEN', '')}/getMe", timeout=20)
    d = _json(r)
    if not d.get("ok"):
        return _r("telegram", n, "aviso", f"contestó {r.status_code}", "servicio")
    if not os.environ.get("TELEGRAM_USUARIOS", "").strip():
        return _r("telegram", n, "mal", "nadie está autorizado: falta tu número en TELEGRAM_USUARIOS")
    return _r("telegram", n, "ok", f"conectado como @{(d.get('result') or {}).get('username', '')}")


PERMISOS_META = ("pages_read_engagement", "pages_manage_posts", "instagram_basic", "instagram_content_publish")


def meta():
    from . import facebook
    n = "Facebook e Instagram"
    if not facebook.configurado():
        return _r("meta", n, "apagado", "sin conectar")
    tok = facebook._token_crudo()
    var = _variable_de(tok, "FACEBOOK_PAGE_TOKEN")
    r = requests.get(f"{facebook.GRAPH}/debug_token", params={"input_token": tok}, headers=facebook._h(tok), timeout=30)
    if r.status_code >= 500:
        return _r("meta", n, "aviso", "Meta está fallando en este momento", "servicio")
    d = _json(r).get("data") or {}
    if (_json(r).get("error") or {}).get("code") in (102, 190) or d.get("is_valid") is False:
        return _r("meta", n, "mal", "el permiso venció o fue retirado", "meta_token", variable=var)
    if d.get("scopes"):
        faltan = [p for p in PERMISOS_META if p not in d["scopes"]]
        if faltan:
            return _r("meta", n, "mal", "faltan autorizaciones", "meta_permisos", variable=var, faltan=", ".join(faltan))
    r = requests.get(f"{facebook.GRAPH}/{os.environ['FACEBOOK_PAGE_ID']}", params={"fields": "name"}, headers=facebook._h(tok), timeout=30)
    pagina = _json(r)
    if not r.ok:
        venc = (pagina.get("error") or {}).get("code") in (102, 190)
        return _r("meta", n, "mal", "el permiso venció" if venc else "no abre la página", "meta_token" if venc else "meta_pagina", variable=var)
    try:
        ig = facebook.instagram_id()
        r = requests.get(f"{facebook.GRAPH}/{ig}", params={"fields": "username"}, headers=facebook._h(facebook._token()), timeout=30)
        insta = _json(r).get("username") if r.ok else None
    except Exception:
        insta = None
    if not insta:
        return _r("meta", n, "mal", f"Facebook bien ({pagina.get('name')}), Instagram no abre", "instagram")
    vence = int(d.get("expires_at") or 0)
    dias = (vence - time.time()) / 86400 if vence else None
    texto = f"{pagina.get('name')} y @{insta}"
    if dias is not None and dias < 14:
        return _r("meta", n, "aviso", f"{texto}; el permiso vence en {max(0, int(dias))} días", "meta_token", variable=var)
    return _r("meta", n, "ok", texto + (f"; el permiso vence en {int(dias)} días" if dias is not None else ""))


def youtube():
    from . import ajustes, youtube as yt
    n = "YouTube"
    if not yt.tiene_cliente():
        return _r("youtube", n, "apagado", "sin conectar (faltan los datos de la app de Google)")
    if not yt._refresh():
        return _r("youtube", n, "aviso", "la app está lista, falta conectar el canal", "youtube")
    try:
        canal = yt.canal(yt._acceso())
    except requests.RequestException:
        raise
    except Exception as err:
        cliente = re.search(r"invalid_client|client was not found|unauthorized", str(err), re.I)
        return _r("youtube", n, "mal", "Google rechazó la app" if cliente else "perdió el permiso", "youtube_cliente" if cliente else "youtube")
    return _r("youtube", n, "ok", f"{canal}; hoy {ajustes.visto_hoy('yt', yt.dia_cuota())} de {yt.MAX_DIA} subidas")


def tiktok():
    from . import tiktok as tt
    n = "TikTok"
    if not tt.tiene_cliente():
        return _r("tiktok", n, "apagado", "sin conectar (faltan las claves de la app)")
    if not tt.configurado():
        return _r("tiktok", n, "aviso", "la app está lista, falta conectar la cuenta", "tiktok")
    try:
        return _r("tiktok", n, "ok", tt.cuenta())
    except requests.RequestException:
        raise
    except Exception:
        return _r("tiktok", n, "mal", "perdió el permiso", "tiktok")


# ---------------------------------------------------------------- piezas del bot
def disco():
    from . import datos, fabrica
    n = "Disco"
    if datos.falta_volumen():
        return _r("disco", n, "mal", "no hay disco permanente", "volumen")
    libre = datos.libre_gb(fabrica.SALIDA)
    minimo = float(os.environ.get("STORY_MIN_GB", "2"))
    if libre < minimo:
        return _r("disco", n, "mal", f"quedan {libre:.1f} GB y se necesitan {minimo:g}", "disco", "disco")
    if libre < minimo * 1.3:
        return _r("disco", n, "aviso", f"quedan {libre:.1f} GB", "disco", "disco")
    return _r("disco", n, "ok", f"{libre:.1f} GB libres")


def catalogo():
    from . import catalogo as cat
    n = "Modelos 3D"
    total = len(cat.indice() or {})
    if total:
        return _r("catalogo", n, "ok", f"{total:,} categorías listas")
    if cat.estado.get("error"):
        return _r("catalogo", n, "mal", "no se pudo armar el catálogo", reparar="catalogo")
    return _r("catalogo", n, "aviso", f"se está preparando ({round(100 * cat.estado.get('avance', 0))}%)", reparar="catalogo")


def ffmpeg():
    r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=30)
    bien = r.returncode == 0 and "libx264" in r.stdout
    return _r("ffmpeg", "Armado de video", "ok" if bien else "mal", "ffmpeg listo" if bien else "ffmpeg no trae lo necesario")


def navegador():
    """Dibuja un cuadro de verdad en un proceso aparte: es lo único que prueba que Chromium y el 3D sirven."""
    n = "Animación 3D"
    codigo = ("import sys,time,tempfile,os\nfrom story import tres\nd=tempfile.mkdtemp()\nt=time.time()\n"
              "m={'objetos':[{'id':'a','forma':'caja','tam':[1,1,1],'color':'#C08040'}],'camara':[{'t':0,'pos':[2,2,3],'mira':[0,0,0]},{'t':1,'pos':[2,2,3],'mira':[0,0,0]}],'_reexpuesta':True}\n"
              "f=tres.render_escenas([(m,0.2,os.path.join(d,'a'))],304,540,10)\nimport shutil;shutil.rmtree(d,True)\n"
              "print('LISTO' if not f else 'FALLO', round(time.time()-t,1))")
    try:
        r = subprocess.run([sys.executable, "-c", codigo], cwd=RAIZ, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return _r("navegador", n, "mal", "se quedó trabada al dibujar", reparar="navegador")
    m = re.search(r"LISTO ([\d.]+)", r.stdout)
    if m:
        return _r("navegador", n, "ok", f"dibujó una prueba en {m.group(1)} s")
    falta = "Executable doesn't exist" in r.stdout + r.stderr
    return _r("navegador", n, "mal", "falta el navegador que dibuja" if falta else "no pudo dibujar la prueba", reparar="navegador")


def relieve():
    from . import diorama
    n = "Mapas en relieve"
    if diorama.motor_elegido() == "clasico":
        return _r("relieve", n, "apagado", "se usa el mapa clásico")
    from .diorama import render
    try:
        env = render.entorno_gl()
        codigo = ("import moderngl\ntry:\n c=moderngl.create_standalone_context(backend='egl')\nexcept Exception:\n c=moderngl.create_standalone_context()\n"
                  "print('LISTO', c.version_code)")
        r = subprocess.run([sys.executable, "-c", codigo], cwd=RAIZ, env=env, capture_output=True, text=True, timeout=60)
    except Exception as err:
        r = subprocess.CompletedProcess([], 1, "", str(err))
    if "LISTO" in r.stdout:
        return _r("relieve", n, "ok", "motor listo")
    return _r("relieve", n, "aviso", "no arranca; los mapas salen con el motor clásico")


def vida():
    """La capa que hace actuar a los objetos. Sin ella las escenas salen, pero quietas."""
    falta = [f for f in ("vida.js", "escena.html", "mundo.html", "mundo/lugares.js", "mundo/gente.js", "three.module.min.js") if not os.path.exists(os.path.join(RAIZ, "assets", "tres", f))]
    return _r("vida", "Animación de objetos", "mal" if falta else "ok", "faltan " + ", ".join(falta) if falta else "lista")


def taller():
    from . import taller as t
    n = "Taller en tu Mac"
    if not t.clave():
        return _r("taller", n, "apagado", "sin conectar; todo se dibuja en Railway")
    if t.conectada():
        return _r("taller", n, "ok", "tu Mac está conectada: escribe con tu Claude y dibuja objetos en Blender")
    return _r("taller", n, "apagado", "tu Mac no está conectada; se dibuja en Railway mientras tanto")


def piloto():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from . import ajustes, facebook, tiktok as tt, youtube as yt
    n = "Piloto automático"
    p = ajustes.piloto()
    if not p["activo"]:
        return _r("piloto", n, "apagado", "está apagado", reparar="piloto")
    ahora = datetime.now(ZoneInfo("America/Mexico_City"))
    minuto = ahora.hour * 60 + ahora.minute
    horas = ajustes.horario(p["por_dia"])
    sig = next((m for m in horas if m > minuto), horas[0])
    texto = f"{p['por_dia']} al día, el siguiente a las {sig // 60}:{sig % 60:02d}"
    if not p["visto_bueno"] and not any(
            si and {"fb": facebook, "ig": facebook, "yt": yt, "tt": tt}[d].configurado() for d, si in p["destinos"].items()):
        return _r("piloto", n, "mal", "está prendido, pero no hay ninguna red conectada donde publicar")
    if p.get("espera"):
        return _r("piloto", n, "mal", "está esperando a que se arregle lo de arriba; en cuanto quede, sigue solo")
    ultimos = list(p["ultimo"].values())[-3:]
    if len(ultimos) == 3 and all(x == "falló" for x in ultimos):
        return _r("piloto", n, "mal", "los últimos tres intentos fallaron. " + texto)
    if ultimos and ultimos[-1] == "falló":
        return _r("piloto", n, "aviso", "el último intento falló. " + texto)
    return _r("piloto", n, "ok", texto)


def errores():
    from . import monitor
    n = "Errores recientes"
    visto = _guardado().get("errores_vistos", "")
    corte = max(visto, time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() - 86400)))
    nuevos = [x for x in monitor._leer() if isinstance(x, dict) and str(x.get("cuando", ""))[:19] > corte and not monitor.es_ruido(x.get("mensaje", ""))]
    if not nuevos:
        return _r("errores", n, "ok", "ninguno en las últimas 24 horas")
    cuenta = {}
    for x in nuevos:
        t = receta(x.get("mensaje", ""))
        clave = t[0] if t else re.sub(r"\s+", " ", str(x.get("mensaje", "")))[:90]
        cuenta[clave] = cuenta.get(clave, 0) + 1
    orden = sorted(cuenta.items(), key=lambda x: -x[1])
    res = _r("errores", n, "aviso", f"{len(nuevos)} en 24 horas", reparar="errores")
    res["titulo"], res["pasos"] = "Lo que ha fallado", [f"{t} ({c} {'vez' if c == 1 else 'veces'})" for t, c in orden[:5]]
    return res


RAPIDAS = (claude, elevenlabs, telegram, meta, youtube, tiktok, disco, catalogo, ffmpeg, vida, taller, piloto, errores)
PESADAS = (navegador, relieve)


def _segura(f):
    from . import monitor
    try:
        return f()
    except requests.RequestException:
        return _r(f.__name__, f.__name__.capitalize(), "aviso", "no pude conectarme para revisarlo", "servicio")
    except Exception as err:
        return _r(f.__name__, f.__name__.capitalize(), "aviso", f"no se pudo revisar: {monitor.limpiar(err)[:120]}")


def revisar(completa=False, limite=150):
    """Todas las revisiones a la vez. Una que se cuelga no detiene a las demás: se reporta como trabada."""
    funciones = RAPIDAS + (PESADAS if completa else ())
    ex = ThreadPoolExecutor(8)
    futuros = [ex.submit(_segura, f) for f in funciones]
    wait(futuros, timeout=limite)
    ex.shutdown(wait=False, cancel_futures=True)
    return [t.result() if t.done() else _r(f.__name__, f.__name__.capitalize(), "aviso", "tardó demasiado en contestar") for f, t in zip(funciones, futuros)]


# ---------------------------------------------------------------- reparar
def autorreparar(produciendo=False):
    """Arregla sin preguntar. Regresa la lista de lo que arregló, en palabras del dueño."""
    from . import ajustes, catalogo as cat, datos, fabrica
    hecho = []

    def intenta(f):
        try:
            t = f()
            if t:
                hecho.append(t)
        except Exception as err:
            print("autorreparar:", err)

    def espacio():
        minimo = float(os.environ.get("STORY_MIN_GB", "2"))
        if produciendo or not os.path.isdir(fabrica.SALIDA) or datos.libre_gb(fabrica.SALIDA) >= minimo:
            return None
        n = datos.limpiar_videos(fabrica.SALIDA)  # solo lo que ya pasó su fecha (14 días): lo mismo que hace antes de cada video
        return f"Liberé espacio borrando {n} archivos viejos" if n else None

    def temporales():
        viejos = [t for c in {ajustes.CARPETA, cat.CARPETA, cat.MODELOS} for t in glob.glob(os.path.join(c, "*.tmp"))
                  if os.path.getmtime(t) < time.time() - 86400]
        for t in viejos:
            os.remove(t)
        return f"Quité {len(viejos)} archivos a medias" if viejos else None

    def nota_vieja():
        nota = ajustes.piloto().get("en_curso")
        # con margen de horas: publicar en Instagram puede tardar y ahí el piloto sigue trabajando
        if nota and not produciendo and time.time() - (nota.get("desde") or 0 if isinstance(nota, dict) else 0) > 6 * 3600:
            ajustes.fijar_piloto(en_curso=None)
            return "El piloto se había quedado creyendo que hacía un video; ya quedó libre"

    def modelos_rotos():
        rotos = []
        for ruta in glob.glob(os.path.join(cat.MODELOS, "*.glb")):
            with open(ruta, "rb") as f:
                cab = f.read(12)
            if cab[:4] != b"glTF" or int.from_bytes(cab[8:12], "little") > os.path.getsize(ruta):
                rotos.append(ruta)
        for ruta in rotos:
            os.remove(ruta)  # se vuelve a bajar solo cuando haga falta
        return f"Quité {len(rotos)} modelos 3D dañados" if rotos else None

    def indice():
        if cat.estado.get("error") and not cat.indice():
            cat.estado["error"] = None
            cat.preparar_en_segundo_plano()
            return "Volví a preparar el catálogo de modelos 3D"
    for f in (espacio, temporales, nota_vieja, modelos_rotos, indice):
        intenta(f)
    return hecho


BOTON = {"disco": "🧹 Liberar espacio", "catalogo": "📦 Rehacer catálogo 3D", "navegador": "🧩 Reinstalar el dibujo 3D", "piloto": "🤖 Encender el piloto",
         "errores": "👍 Ya vi los errores"}


def reparar(ident):
    """Una reparación pedida con un botón. Regresa qué pasó, en una frase."""
    from . import ajustes, catalogo as cat, datos, fabrica
    if ident == "disco":
        antes = datos.libre_gb(fabrica.SALIDA)
        n = datos.limpiar_videos(fabrica.SALIDA, dias=2)
        return f"Borré {n} archivos de videos de más de 2 días. Ahora hay {datos.libre_gb(fabrica.SALIDA):.1f} GB libres (había {antes:.1f})."
    if ident == "catalogo":
        if cat.indice():
            return "El catálogo ya está listo, no hizo falta."
        cat.estado["error"] = None
        cat.preparar_en_segundo_plano()
        return "Empecé a rehacer el catálogo. Tarda unos minutos; mientras, puedes pedir videos de mapas."
    if ident == "navegador":
        r = subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], capture_output=True, text=True, timeout=600)
        return "Reinstalé el navegador que dibuja en 3D. Toca Revisión completa para confirmarlo." if r.returncode == 0 else \
            "No pude reinstalarlo. En Railway abre el servicio y toca Redeploy: eso lo instala desde cero."
    if ident == "piloto":
        dueno = [int(x) for x in os.environ.get("TELEGRAM_USUARIOS", "").replace(" ", "").split(",") if x.isdigit()]
        ajustes.fijar_piloto(activo=True, chat=ajustes.piloto()["chat"] or (dueno or [None])[0])
        return "Piloto encendido."
    if ident == "errores":
        _guardar(errores_vistos=time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()))
        return "Listo, solo te aviso de lo que falle a partir de ahora. El historial se conserva."
    return "No conozco esa reparación."


def listo_para_producir():
    """Lo que impediría terminar un video, revisado antes de pagar el guion. None si todo está bien o si no se pudo saber."""
    for r in (_segura(claude), _segura(elevenlabs), _segura(disco)):
        if r["estado"] == "mal":
            return r
    return None


# ---------------------------------------------------------------- memoria entre revisiones
_candado = threading.Lock()


def _ruta():
    from . import ajustes
    return os.path.join(ajustes.CARPETA, "salud.json")


def _guardado():
    try:
        with open(_ruta(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar(**cambios):
    from .datos import guardar_json
    with _candado:
        guardar_json(_ruta(), dict(_guardado(), **cambios))


def cambios(resultados):
    """(nuevos problemas, ya resueltos) contra la revisión anterior. Así solo se avisa cuando algo cambia."""
    # un aviso de "no pude conectarme" no cuenta como arreglado ni como descompuesto
    antes = _guardado().get("problemas") or {}
    avisa = lambda r: r["estado"] == "mal" or r["estado"] == "aviso" and r["id"] in ("voz", "meta") and r["titulo"] != PASOS["servicio"][0]
    ahora = {r["id"]: r["detalle"] for r in resultados if avisa(r)}
    dudosos = {r["id"] for r in resultados if r["estado"] == "aviso" and r["id"] not in ahora}
    nuevos = [r for r in resultados if r["id"] in ahora and r["id"] not in antes]
    resueltos = [r for r in resultados if r["id"] in antes and r["id"] not in ahora and r["id"] not in dudosos]
    _guardar(problemas=dict({k: v for k, v in antes.items() if k in dudosos}, **ahora), cuando=int(time.time()))
    return nuevos, resueltos
