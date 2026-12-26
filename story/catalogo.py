"""Catálogo de modelos 3D reales para las escenas (Objaverse, de Allen AI, con licencias Creative Commons).

En lugar de armar un tiburón con cilindros, el guion pide {"catalogo": "shark"} y aquí se busca el mejor
modelo real de esa categoría: el de más "me gusta", con licencia que permite usarlo en un canal monetizado
(CC0, CC BY o CC BY-SA, nunca "no comercial") y de un tamaño razonable. Se descarga una vez y se guarda.

La primera vez que arranca el bot arma un índice (unos minutos, en segundo plano) con las 1,156 categorías
de objetos cotidianos de Objaverse-LVIS: animales, comida, herramientas, vehículos, muebles, instrumentos...
"""
import gzip, io, json, os, re, threading, time

import requests

HF = "https://huggingface.co/datasets/allenai/objaverse/resolve/main"
CARPETA = os.path.join("/data" if os.path.isdir("/data") else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "datos_locales"), "objaverse")
INDICE = os.path.join(CARPETA, "indice.json")
MODELOS = os.path.join(CARPETA, "modelos")
LICENCIAS_OK = {"cc0", "by", "by-sa"}
NOMBRE_LICENCIA = {"cc0": "CC0", "by": "CC BY 4.0", "by-sa": "CC BY-SA 4.0"}
POR_CATEGORIA = 10

_indice = None
_candado = threading.Lock()
estado = {"listo": False, "avance": 0.0, "error": None}


def _gz(url):
    r = requests.get(url, timeout=180)
    r.raise_for_status()
    return json.loads(gzip.decompress(r.content))


def _puntaje(m):
    return (m.get("likeCount") or 0) * 3 + (m.get("viewCount") or 0) / 200 + (300 if m.get("staffpickedAt") else 0)


def construir():
    """Descarga las anotaciones y la ficha de cada modelo, y se queda con los mejores por categoría."""
    os.makedirs(CARPETA, exist_ok=True)
    lvis = _gz(f"{HF}/lvis-annotations.json.gz")
    rutas = _gz(f"{HF}/object-paths.json.gz")
    categoria_de = {u: c for c, us in lvis.items() for u in us}
    trozos = sorted({rutas[u].split("/")[1] for u in categoria_de if u in rutas})
    mejores = {}
    for i, trozo in enumerate(trozos):
        estado["avance"] = i / len(trozos)
        for intento in range(3):
            try:
                meta = _gz(f"{HF}/metadata/{trozo}.json.gz")
                break
            except Exception:
                time.sleep(3 * (intento + 1))
        else:
            continue
        for uid, m in meta.items():
            c = categoria_de.get(uid)
            if not c or m.get("license") not in LICENCIAS_OK or m.get("isAgeRestricted"):
                continue
            tam = ((m.get("archives") or {}).get("glb") or {}).get("size") or 0
            caras = m.get("faceCount") or 0
            if not tam or tam > 30_000_000 or caras > 400_000:
                continue
            mejores.setdefault(c, []).append({
                "uid": uid, "ruta": rutas[uid], "nombre": m.get("name", "")[:80], "licencia": m["license"],
                "autor": ((m.get("user") or {}).get("username") or "")[:60], "url": m.get("viewerUrl", ""),
                "p": round(_puntaje(m), 1), "tam": tam})
        del meta
    for c in mejores:
        mejores[c] = sorted(mejores[c], key=lambda x: -x["p"])[:POR_CATEGORIA]
    tmp = INDICE + ".tmp"
    json.dump(mejores, open(tmp, "w"))
    os.replace(tmp, INDICE)
    return mejores


def indice():
    global _indice
    if _indice is None and os.path.exists(INDICE):
        _indice = json.load(open(INDICE))
        estado["listo"] = True
    return _indice


def preparar_en_segundo_plano():
    """Arma el índice si falta, sin detener al bot."""
    if indice():
        return

    def tarea():
        global _indice
        try:
            _indice = construir()
            estado["listo"] = True
        except Exception as err:
            estado["error"] = str(err)
            print("No pude armar el catálogo 3D:", err)
    threading.Thread(target=tarea, daemon=True).start()


# letreros, carteles y pantallas traen marcas y textos ajenos: nunca salen en los videos
_PROHIBIDAS = ("sign", "poster", "billboard", "banner", "logo", "label", "sticker", "signboard", "license_plate", "newspaper",
               "magazine", "book_cover", "pennant", "tag")


def _permitida(c):
    return not any(p in c for p in _PROHIBIDAS)


def categorias():
    return sorted(c for c in (indice() or {}) if _permitida(c))


def precargar(spec):
    """Baja los modelos que pide el guion mientras se graba la voz, para no esperar después."""
    objs = [o for e in spec.get("escenas", []) for o in ((e.get("modelo") or {}).get("objetos") or []) + (e.get("extra") or [])]
    objs += [o for s in (spec.get("sets") or {}).values() for o in (s.get("objetos") or [])]
    cats = {o.get("catalogo") for o in objs if isinstance(o, dict) and o.get("catalogo")}
    for c in cats:
        try:
            obtener(c)
        except Exception as err:
            print("precarga", c, err)
    fijos = sorted({o["fijo"] for o in objs if isinstance(o, dict) and o.get("fijo")})
    if fijos:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(4) as ex:
            list(ex.map(obtener_fijo, fijos))


# categorías que sirven para casi cualquier historia (escenario, utilería): siempre van en la lista
BASICAS = ("table", "chair", "book", "bottle", "cup", "bowl", "plate", "lamp", "box", "bucket", "clock", "globe", "pencil",
           "notebook", "ladder", "shelf", "bed", "sofa", "television_set", "computer_keyboard", "laptop_computer", "cellular_telephone",
           "car_(automobile)", "bicycle", "airplane", "boat", "train_(railroad_vehicle)", "house", "tree", "flower_arrangement",
           "dog", "cat", "bird", "fish", "apple", "banana", "bread", "coin", "money", "magnifying_glass", "microscope",
           "telescope", "guitar", "piano", "ball", "trophy_cup", "crown", "sword", "flag", "map", "key", "lock", "toolbox",
           "hammer", "screwdriver", "bathtub", "faucet", "towel", "sponge", "sink", "toothbrush", "soap", "mirror", "shoe", "hat")


def categorias_para(objetos, guion=""):
    """Solo las categorías que tienen que ver con la historia (más un set básico), en vez de las 1,156.
    Ahorra tokens en cada video y el director elige mejor."""
    todas = categorias()
    if not todas:
        return []
    import re
    palabras = {w for o in objetos for w in re.findall(r"[a-z]+", str(o).lower()) if len(w) > 2}
    palabras |= {w[:-1] for w in palabras if w.endswith("s")}
    elegidas = [c for c in todas if (c in BASICAS or palabras & set(re.findall(r"[a-z]+", c))) and _permitida(c)]
    return elegidas if len(elegidas) >= 25 else todas


MAX_BYTES_RAPIDO = int(os.environ.get("STORY_MODELO_MAX_MB", "15")) * 1_000_000


# personajes y marcas con dueño, y cosas que no van en el canal: el más popular de "guitar" era Stitch, y el de "blanket", un cadáver
_AJENOS = re.compile(
    r"\b(?:gen 11|chitty|fifth element|disney|pixar|marvel|dc comics|stitch|mickey|minnie|shrek|minion|mario|luigi|yoshi|bowser|zelda|kirby|sonic|tails|pokemon|pikachu|charizard|"
    r"eevee|naruto|goku|dragon ?ball|one piece|luffy|anime|fortnite|peely|roblox|minecraft|among us|fnaf|freddy|five nights|undertale|sans|cuphead|"
    r"spongebob|patrick star|simpsons?|homer|bart|family guy|rick and morty|futurama|south park|adventure time|gravity falls|scooby|garfield|snoopy|"
    r"tom and jerry|looney|bugs bunny|gromit|bitzer|shaun|paw patrol|peppa|bluey|star wars|jedi|sith|yoda|darth|mandalorian|grogu|r2 ?d2|stormtrooper|"
    r"batman|joker|superman|spider ?man|iron ?man|avengers|hulk|thanos|deadpool|harry potter|hogwarts|hobbit|lord of the rings|game of thrones|"
    r"transformers|ghibli|totoro|pochita|chainsaw man|evangelion|miku|vocaloid|genshin|valorant|overwatch|league of legends|dota|skyrim|fallout|"
    r"half ?life|portal|tf2|team fortress|halo|god of war|resident evil|silent hill|bendy|poppy|huggy|hello kitty|sanrio|lego|barbie|doge|meme|"
    r"left shark|floppa|layton|starbucks|coca ?cola|pepsi|mcdonalds?|lean|corpse|cadaver|gore|dead body|nude|naked|sexy|hentai|weed|cannabis|bong|swastika|nazi)\b")
_SIMPLES = re.compile(r"\b(?:low ?poly|lowpoly|cartoon|toon|stylized|stylised|voxel|blocky|chibi|pixel|cute|kawaii|toy|wip|test|simple|draft|untitled)\b")
# versiones raras: si alguien pide "un coche" se espera uno de la calle
_RAROS = re.compile(r"\b(?:steampunk|hot rod|wrecked|abandoned|apocalyptic|cyberpunk|space|alien|interceptor|environment|sci ?fi|futuristic|concept)\b")
_REALES = re.compile(r"\b(?:scan|scanned|3d scan|photogrammetry|realistic|pbr|antique|old|vintage|real|high poly|museum|4k)\b")


def _llano(texto):
    import unicodedata
    s = "".join(c for c in unicodedata.normalize("NFD", str(texto or "").lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _conviene(categoria, m):
    """Qué tan buen candidato es: que sea el objeto que se pidió, real y no de juguete; la popularidad solo desempata."""
    import math
    nombre = _llano(m.get("nombre"))
    palabras = [w for w in _llano(categoria).split() if len(w) > 2]
    p = min(3.0, math.log10(1 + max(0, m.get("p") or 0)))
    p += 4 if palabras and palabras[0] in nombre else 2 if any(w in nombre for w in palabras) else 0
    p -= 3 if _SIMPLES.search(nombre) else 0
    p += 2 if _REALES.search(nombre) else 0
    p += 3 if str(categoria).startswith("car_(") and re.search(r"\b(?:peugeot|nissan|toyota|volkswagen|ford|honda|chevrolet|mazda|sedan|hatchback)\b", nombre) else 0
    p -= 6 if _RAROS.search(nombre) and not _RAROS.search(_llano(categoria)) else 0
    tam = m.get("tam") or 0
    p -= 2 if tam < 300_000 else 0  # casi siempre son figuras simples
    p -= 4 if tam > MAX_BYTES_RAPIDO else 0  # los pesados solo si no hay otro
    return p


# elegidos mirando la foto de cada uno: el nombre no dice si un modelo está roto o flotando
_PREFERIDOS = {"car_(automobile)": "e32dd7e9"}


def obtener(categoria, evitar=()):
    """Devuelve (ruta_local_glb, credito) del mejor modelo de la categoría, o None."""
    ind = indice() or {}
    if not _permitida(str(categoria).lower()):
        return None
    opciones = ind.get(categoria) or ind.get(categoria.lower().replace(" ", "_")) or []
    opciones = sorted((m for m in opciones if not _AJENOS.search(_llano(m.get("nombre")))), key=lambda m: -_conviene(categoria, m))
    fijo = _PREFERIDOS.get(str(categoria).lower())
    if fijo:
        opciones = next(([m] for lista in ind.values() for m in lista if m["uid"].startswith(fijo)), []) + opciones
    for m in opciones:
        if m["uid"] in evitar:
            continue
        r = _bajar(m)
        if r:
            return r
    return None


def _bajar(m):
    """(ruta_local_glb, credito, uid) de un modelo del catálogo; lo baja la primera vez. None si no se pudo."""
    destino = os.path.join(MODELOS, m["uid"] + ".glb")
    if not os.path.exists(destino):
        try:
            os.makedirs(MODELOS, exist_ok=True)
            r = requests.get(f"{HF}/{m['ruta']}", timeout=180)
            r.raise_for_status()
            if not r.content[:4] == b"glTF":
                return None
            tmp = f"{destino}.{threading.get_ident()}.tmp"
            with open(tmp, "wb") as f:
                f.write(r.content)
            os.replace(tmp, destino)
        except Exception as err:
            print("Modelo no bajó:", m["uid"], err)
            return None
    credito = f"Modelo 3D \"{m['nombre']}\" de {m['autor'] or 'autor anónimo'} ({NOMBRE_LICENCIA.get(m['licencia'], m['licencia'])}) {m['url']}".strip()
    return destino, credito, m["uid"]


def obtener_fijo(nombre):
    """Un modelo elegido a mano para los cortos de amor (assets/amor/modelos.json). No necesita el índice."""
    from . import amor
    m = amor.modelos().get(nombre)
    return (_bajar(m) or _bajar(m)) if m else None  # segundo intento: sin la cama no hay recámara
