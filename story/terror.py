"""Lo que se ve en los cortos de terror: lugares de noche con gente que actúa (assets/tres/mundo/terror.js).

Antes la IA inventaba los sets, los objetos y la cámara, y salían tomas negras o detrás de una cabeza. Ahora solo escoge de este menú
lugar, acción y objeto para cada línea; la cámara, la luz y los encuadres los pone el código, y todos están revisados.
"""
import random, re, unicodedata

from . import mundos

LUGARES = {
    "puesto": "un puesto de tacos en la calle mojada, de madrugada: toldo a rayas, trompo, comal, tres focos. Tiene mostrador",
    "tienda": "una tiendita de abarrotes abierta de noche: anaqueles, mostrador de vidrio, refri, luz de tubo y la puerta de la calle. Tiene mostrador",
    "cuarto": "una recámara: cama, buró con lámpara, ropero entreabierto, ventana con luna y una puerta",
    "pasillo": "el pasillo largo de una vecindad: focos en fila, puertas de vecinos y una puerta al fondo",
    "calle": "una calle de barrio con lluvia: casas con balcón, faroles y piso que refleja",
    "azotea": "la azotea de noche: ropa tendida, tinaco y la ciudad abajo",
}
_PUERTA, _FOCOS, _MOSTRADOR = {"tienda", "cuarto", "pasillo"}, {"puesto", "tienda", "cuarto", "pasillo"}, {"puesto", "tienda"}

# acción: (qué se ve, encuadres en orden de preferencia, dónde se puede; None es en todos)
ACCIONES = {
    "trabaja": ("quien cuenta atiende o acomoda cosas, tranquilo", ("medio", "cerca", "perfil"), _MOSTRADOR),
    "camina_solo": ("quien cuenta camina y voltea a los lados", ("medio", "espalda"), {"calle", "pasillo", "azotea"}),
    "se_congela": ("quien cuenta se queda quieto, con los ojos muy abiertos", ("cerca", "medio", "perfil", "lejos"), None),
    "voltea": ("quien cuenta voltea despacio y atrás, lejos, hay alguien parado", ("medio", "cerca"), None),
    "retrocede": ("quien cuenta se hace para atrás", ("medio", "cerca"), None),
    "llama": ("quien cuenta habla por celular, con el teléfono en la oreja", ("medio", "cerca", "lejos", "perfil"), None),
    "llega": ("la otra persona sale de lo oscuro y se acerca caminando", ("sobre_yo", "general"), {"puesto", "calle", "pasillo", "tienda"}),
    "frente_a_frente": ("los dos parados, hablando", ("sobre_yo", "sobre_ex"), None),
    "mirada": ("la cara de la otra persona, que no parpadea y ladea la cabeza", ("cerca", "medio"), None),
    "detras": ("la otra persona sale de lo oscuro justo detrás de quien cuenta", ("medio", "cerca"), None),
    "aparece": ("alguien parado a lo lejos; parpadea la luz y cada vez está más cerca", ("espalda", "solo"), {"puesto", "calle", "pasillo", "tienda", "cuarto"}),
    "se_apagan": ("los focos se apagan uno por uno", ("medio", "espalda"), _FOCOS),
    "tocan": ("tocan tres veces a la puerta y la puerta se sacude", ("espalda", "puerta"), _PUERTA),
    "abre_puerta": ("la puerta se abre sola y detrás hay alguien", ("puerta", "espalda"), _PUERTA),
    "ve_objeto": ('un objeto de cerca, en la mano (llena "objeto")', ("objeto",), None),
    "llega_mensaje": ('el celular en la mano con un mensaje que se lee (llena "mensaje" y "de")', ("mensaje",), None),
    "lugar": ("el lugar sin nadie", ("lugar",), _FOCOS | {"calle"}),
}
OBJETOS = {"llaves": "un juego de llaves viejas", "billete": "un billete viejo de cien pesos", "foto": "una foto vieja de dos personas, con una cara rayada",
           "nota": 'un papel escrito a mano (llena "mensaje")', "reloj": "un reloj despertador con la hora en rojo"}
CON_OTRO = {"voltea", "llega", "frente_a_frente", "mirada", "detras", "aparece", "abre_puerta"}
VECES = 2

DIRECCION = """Eres director de cortos de terror animados. Recibes un corto ya escrito, con sus líneas numeradas. Para cada línea escoges qué se ve,
siempre del menú. La cámara, la luz y los personajes los pone el motor.

LUGARES
{lugares}

ACCIONES ("yo" es quien cuenta, "otro" es lo que llega o la persona con la que habla)
{acciones}

OBJETOS para ve_objeto
{objetos}

CÓMO ESCOGER
- Una entrada por línea, con lo que la línea dice. Si la línea habla de las llaves, se ven las llaves; si alguien toca, se ve la puerta.
- La historia pasa en dos lugares, tres si de verdad se mueve: el recuerdo, la llamada o lo que pasó después casi siempre es en otro
  lado. Uno solo cansa la vista. No regreses a un lugar sin motivo.
- "otro" no se ve antes de que la historia lo traiga. La primera vez que sale es "llega", "voltea", "aparece" o "abre_puerta".
- Cuando habla el otro: "frente_a_frente" o "mirada". Cuando se habla con alguien por teléfono: "llama".
- Ninguna acción más de dos veces y nunca dos líneas seguidas con la misma. Los objetos, solo los que cuentan algo: de uno a tres.
- El último susto va en la última o penúltima línea: "detras", "aparece", "abre_puerta" o "se_apagan".
- "mensaje": máximo ocho palabras, nada que no diga la historia. "hora": solo en la línea donde avanza el reloj.

Responde SOLO con JSON
{{"otro": "id del personaje que se ve frente a quien cuenta, o vacío", "atiende": "yo" u "otro" (quién está detrás del mostrador),
 "edad_yo": "joven|maduro|mayor", "edad_otro": "joven|maduro|mayor",
 "escenas": [{{"linea": 1, "lugar": "", "accion": "", "objeto": "", "mano": "yo|otro", "mensaje": "", "de": "", "hora": "2:00 a.m. o vacío", "golpe": false}}]}}
"""


def acciones_de(lugar):
    return [k for k, (_, _, donde) in ACCIONES.items() if donde is None or lugar in donde]


def direccion():
    en = lambda d: "" if d is None else f" (solo en {', '.join(k for k in LUGARES if k in d)})"
    return DIRECCION.format(lugares="\n".join(f'- "{k}": {v}' for k, v in LUGARES.items()),
                            acciones="\n".join(f'- "{k}": {que}{en(d)}' for k, (que, _, d) in ACCIONES.items()),
                            objetos="\n".join(f'- "{k}": {v}' for k, v in OBJETOS.items()))


def lo_que_se_puede():
    """Para quien escribe: que la historia pase donde sí la podemos dibujar."""
    return ("LO QUE SE PUEDE VER (escribe una historia que pase aquí, en uno o dos lugares)\n" + "\n".join(f"- {v}" for v in LUGARES.values()) +
            "\nSe pueden ver de cerca: " + "; ".join(v.split(" (llena")[0] for v in OBJETOS.values()) + "; un mensaje en el celular.\n"
            "En pantalla salen quien cuenta y UNA persona más. Si hay alguien más, se oye por teléfono.")


def _es_hombre(voz):
    return not str(voz or "").startswith(("mujer", "narradora"))


def _norm(t):
    return "".join(c for c in unicodedata.normalize("NFD", str(t or "").lower()) if unicodedata.category(c) != "Mn").strip()


_APAGADA = ("#8C5A4E", "#8A7048", "#7E4A56", "#6E7F86", "#9A8468", "#5F7060", "#74525E")  # quien cuenta: ropa con color, sin gritar


def gente(datos, semilla, voz_yo="narrador_suspenso", voz_otro="hombre_joven"):
    """Quien cuenta y lo que llega: siempre distintos entre sí. Lo que llega trae la piel apagada, no parpadea y viste oscuro."""
    edad = lambda k, voz: datos.get(k) if datos.get(k) in mundos.EDADES else "maduro" if "madur" in str(voz) else "joven"
    rng = random.Random(str(semilla))
    if re.search(r"\b(don|dona) [a-z]", _norm(datos.get("trato"))):  # si le dicen doña Chela, no puede verse de veinte años
        datos = dict(datos, edad_yo="mayor")
    yo = mundos._persona(rng, _es_hombre(voz_yo), _APAGADA, edad("edad_yo", voz_yo))
    ex = mundos._persona(rng, _es_hombre(voz_otro), ("#4A5560", "#56604E", "#5C4E5E", "#6A6258"), edad("edad_otro", voz_otro), yo)
    ex.update(raro=True, piel=_apaga(ex["piel"]), lentes=False, capucha=False)
    if voz_otro == "nino":
        ex.update(alto=0.74, pelo="#24130D", barba=False, cuerpo=0.93, edad="joven", corte="corto")
    return {"yo": yo, "ex": ex}


def _apaga(color, k=0.6):
    a, b = (int(color[i:i + 2], 16) for i in (1, 3, 5)), (0x9A, 0xA4, 0xA6)
    return "#" + "".join(f"{round(x + (y - x) * k):02X}" for x, y in zip(a, b))


_PISTAS = (  # si la IA no dijo qué se ve, la línea misma da la pista
    (r"\bllaves?\b", "ve_objeto", "llaves"), (r"\bbillete\b", "ve_objeto", "billete"), (r"\b(foto|retrato)\b", "ve_objeto", "foto"),
    (r"\b(nota|papel|recado)\b", "ve_objeto", "nota"), (r"\b(toc(o|aron|an|a)|golpe(s|aron)?)\b.*\bpuerta|\btres (veces|golpes)", "tocan", ""),
    (r"\b(se abrio|abri|abrio)\b", "abre_puerta", ""), (r"\b(apag|foco|luz)", "se_apagan", ""), (r"\b(llame|marque|contest|telefono)", "llama", ""),
    (r"\b(volte|atras de mi|detras)", "voltea", ""), (r"\b(llego|se acerco|venia)\b", "llega", ""))
_RESERVA = ("se_congela", "retrocede", "voltea", "camina_solo", "lugar", "trabaja")
_RESERVA_OTRO = ("frente_a_frente", "mirada")


def _otra(lugar, posibles, veces, previa):
    libres = [a for a in posibles if a in acciones_de(lugar) and a != previa] or [a for a in acciones_de(lugar) if a != previa and a not in ("ve_objeto", "llega_mensaje")]
    return min(libres, key=lambda a: veces.get(a, 0))


def _otro_id(datos, lineas):
    hablan = [l["quien"] for l in lineas if l["quien"] not in ("narrador", "yo")]
    pedido = str(datos.get("otro") or "")
    return pedido if pedido in hablan else max(hablan, key=hablan.count) if hablan else ""


def dirigir(datos, lineas):
    """Deja una escena válida por línea, aunque la IA se equivoque de nombre, se salte líneas o repita. No gasta llamadas."""
    otro, por_linea = _otro_id(datos, lineas), {}
    for e in datos.get("escenas") or []:
        try:
            por_linea.setdefault(int(e.get("linea")), e)
        except (AttributeError, TypeError, ValueError):
            pass
    salida, veces, previa, lugar = [], {}, None, None
    primero = next((_norm(e.get("lugar")) for _, e in sorted(por_linea.items()) if _norm(e.get("lugar")) in LUGARES), "pasillo")
    objetos = set()
    for n, l in enumerate(lineas, 1):
        e = por_linea.get(n) or {}
        lugar = _norm(e.get("lugar")) if _norm(e.get("lugar")) in LUGARES else lugar or primero
        accion, objeto, habla = _norm(e.get("accion")), _norm(e.get("objeto")), l["quien"]
        mensaje = " ".join(re.sub(r'[«»"“”]', "", str(e.get("mensaje") or "")).split()[:10])
        if accion not in ACCIONES:
            accion, objeto = next(((a, o) for p, a, o in _PISTAS if re.search(p, _norm(l["texto"])) and a in acciones_de(lugar)), ("", ""))
        if accion == "ve_objeto" and (objeto not in OBJETOS or objeto in objetos or (objeto == "nota" and not mensaje)) or accion == "llega_mensaje" and not mensaje:
            accion = ""
        if habla == otro and habla and accion not in ("frente_a_frente", "mirada", "detras", "llega", "voltea"):
            accion = ""  # quien habla se ve
        if habla == "yo" and accion not in ("frente_a_frente", "llama", "se_congela", "retrocede"):
            accion = "frente_a_frente" if n > 1 and lineas[n - 2]["quien"] == otro and previa != "frente_a_frente" else "llama" if previa == "llama" or not otro else "se_congela"
        tercera = lambda k: 0 < k <= len(lineas) and lineas[k - 1]["quien"] not in ("narrador", "yo", otro)
        if habla not in ("narrador", "yo", otro) or habla != otro and tercera(n - 1) and tercera(n + 1):  # la llamada no se corta a la mitad
            accion = "llama"  # una tercera persona solo se oye por teléfono
        if accion not in acciones_de(lugar) or accion == previa and accion != "llama" or veces.get(accion, 0) >= VECES and accion != "llama":
            accion = _otra(lugar, _RESERVA_OTRO if habla == otro and habla else _RESERVA, veces, previa)
        veces[accion], previa = veces.get(accion, 0) + 1, accion
        r = {"linea": n, "lugar": lugar, "accion": accion, "hora": str(e.get("hora") or "").strip()[:12], "golpe": bool(e.get("golpe"))}
        if accion == "ve_objeto":
            objetos.add(objeto)
            r.update(objeto=objeto, mano="ex" if _norm(e.get("mano")) == "otro" else "yo")
        if accion in ("ve_objeto", "llega_mensaje"):
            r.update(mensaje=mensaje, de=str(e.get("de") or "Número desconocido")[:20])
        salida.append(r)
    return salida, otro


def armar(base, datos, tema=""):
    """Los sets y las escenas del corto. El encuadre cambia siempre de una toma a la siguiente y las largas traen su segundo ángulo."""
    escenas, otro = dirigir(datos, base["lineas"])
    voces = {p["id"]: p.get("voz") for p in base.get("personajes") or []}
    trato = " ".join(l["texto"] for l in base["lineas"] if otro and l["quien"] == otro)
    g = gente(dict(datos, trato=trato), base.get("titulo") or base.get("premisa") or tema, base.get("narrador_voz"), voces.get(otro) or "hombre_maduro")
    atiende = "ex" if _norm(datos.get("atiende")) == "otro" else "yo"
    sets = {k: {"mundo": k, "terror": True, "momento": "noche", "gente": g, "atiende": atiende, "objetos": []} for k in {e["lugar"] for e in escenas}}
    salida, usados, previo, hora = [], {}, None, base.get("hora_inicio") or "2:00"
    for i, e in enumerate(escenas):
        hora = e["hora"] or hora
        tomas = ACCIONES[e["accion"]][1]
        habla = base["lineas"][i]["quien"]
        if e["accion"] == "frente_a_frente" and habla == otro and otro:
            tomas = ("sobre_yo",)
        elif e["accion"] == "frente_a_frente" and habla == "yo":
            tomas = ("sobre_ex",)
        toma = min((t for t in tomas if t != previo or len(tomas) == 1), key=lambda t: usados.get((e["accion"], t), 0))
        usados[(e["accion"], toma)] = usados.get((e["accion"], toma), 0) + 1
        previo = toma
        m = {"accion": e["accion"], "toma": toma, "hora": str(hora).split(" ")[0]}
        m.update({k: e[k] for k in ("objeto", "mano", "mensaje", "de") if k in e})
        s = {"linea": e["linea"], "set": e["lugar"], "mundo": m, "golpe": e["golpe"] or e["accion"] in ("detras", "tocan", "aparece")}
        if e["hora"]:
            s["hora"] = e["hora"]
        if len(tomas) > 1:
            otra = min((t for t in tomas if t != toma), key=lambda t: usados.get((e["accion"], t), 0))
            s["otra_toma"] = {"toma": otra}
        elif e["accion"] in ("ve_objeto", "llega_mensaje", "lugar"):  # el detalle dura poco: después se ve la reacción
            posibles = [("se_congela", t) for t in ACCIONES["se_congela"][1]] + [("trabaja", "perfil")] * (e["lugar"] in _MOSTRADOR and i < len(escenas) / 2)
            a, t = min(posibles, key=lambda p: usados.get(p, 0))
            usados[(a, t)] = usados.get((a, t), 0) + 1
            s["otra_toma"] = {"accion": a, "toma": t, "_tramo": [0, 1]}
        salida.append(s)
    return {"sets": sets, "escenas": salida, "gente": g, "otro": otro}
