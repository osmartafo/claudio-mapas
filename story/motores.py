"""Los tres motores de animación para escenas más complejas (assets/motores), detrás de una lista cerrada.

  mundo     lugares completos y vivos: un barrio mexicano de noche, un jardín con cerezo, una bahía al atardecer
  mensaje   un monitor que alumbra un cuarto oscuro mientras alguien escribe una frase
  blando    un pastel, una gelatina o una figura de plastilina con una palabra encima, que se mueve al tocarla

La IA solo escribe el nombre ("mundo": "cerezo"); la cámara, la luz y el tiempo están aquí, probados a ojo. Cuestan más
de dibujar que una escena normal, así que hay un tope por video (STORY_MUNDOS_MAX, 2 por omisión).
"""
import copy
import os
import re

# nombre -> (página, toma del motor, qué se ve). Solo las tomas que se ven bien en vertical de principio a fin.
MUNDOS = {
    "calle": ("barrio", "calle", "calle mexicana de noche, mojada por la lluvia, con papel picado y ventanas prendidas"),
    "plaza": ("barrio", "dron", "plaza de barrio con kiosco vista desde arriba, de noche"),
    "sendero": ("jardin", "sendero", "camino de piedras en un bosque de noche, con faroles"),
    "puente": ("jardin", "puente", "puente de madera sobre un estanque, de noche"),
    "cerezo": ("jardin", "cerezo", "cerezo enorme en flor soltando pétalos, de noche"),
    "estanque": ("jardin", "estanque", "estanque con nenúfares bajo el cerezo"),
    "horizonte": ("bahia", "horizonte", "sol metiéndose en el mar"),
    "pueblo": ("bahia", "pueblo", "pueblo de colores junto al mar, al atardecer"),
    "velero": ("bahia", "velero", "velero navegando al atardecer"),
    "faro": ("bahia", "faro", "faro encendido al anochecer"),
}
BLANDOS = {  # motor -> (punto exacto de cocción, sabores, sabor de fábrica)
    "pastel": (55, ("fresa", "vainilla", "chocolate", "limon", "mora"), "chocolate"),
    "gelatina": (6, ("fresa", "mango", "limon", "mora", "uva"), "fresa"),
    "plastilina": (45, ("rojo", "azul", "amarillo", "verde", "morado"), "amarillo"),
}
MOLDES = ("flor", "corazon", "nube", "campana", "panal")
PAGINAS = {"barrio": "barrio.html", "jardin": "jardin.html", "bahia": "bahia.html", "cuarto": "cuarto.html?video",
           "pastel": "pastel.html#modo=respaldo", "gelatina": "gelatina.html#modo=respaldo", "plastilina": "plastilina.html#modo=respaldo"}
# cuántas veces más tarda un cuadro que el de una escena normal, sin tarjeta gráfica: reparte el trabajo y fija el tiempo límite
PESO = {"barrio": 3.0, "jardin": 3.0, "bahia": 1.5, "cuarto": 1.5}


def tope():
    try:
        return max(0, int(os.environ.get("STORY_MUNDOS_MAX", "2")))
    except ValueError:
        return 2


def _texto(t, maximo):
    return re.sub(r"\s+", " ", re.sub(r"[<>\[\]{}]", "", str(t or ""))).strip()[:maximo].strip()


def modelo(e):
    """El modelo listo para dibujar de una escena que pide un motor, o None si no lo pide o lo pide mal."""
    if not isinstance(e, dict):
        return None
    m = e.get("modelo") if isinstance(e.get("modelo"), dict) else {}
    if m.get("motor") in PAGINAS:
        return m
    pide = lambda k: e.get(k) or m.get(k)
    mundo = pide("mundo")
    if isinstance(mundo, str) and mundo.strip().lower() in MUNDOS:
        pagina, toma, _ = MUNDOS[mundo.strip().lower()]
        return {"motor": pagina, "toma": toma, "_reexpuesta": True}
    mensaje = _texto(pide("mensaje"), 60) if isinstance(pide("mensaje"), str) else ""
    if mensaje:
        return {"motor": "cuarto", "texto": mensaje, "_reexpuesta": True}
    blando = pide("blando")
    if isinstance(blando, str) and blando.strip().lower() in BLANDOS:
        blando = blando.strip().lower()
        barra, sabores, fabrica = BLANDOS[blando]
        sabor, molde = str(pide("sabor") or "").lower(), str(pide("molde") or "").lower()
        return {"motor": blando, "_reexpuesta": True, "palabra": _texto(pide("palabra"), 12), "barra": barra,
                "sabor": sabor if sabor in sabores else fabrica, "molde": molde if molde in MOLDES else "flor"}
    return None


def para_dibujar(m, segundos, fps):
    """Lo que recibe la página del motor: el modelo con su número de cuadros y, donde toca, el guion de cámara y luz."""
    d = copy.deepcopy(m)
    d["_n"], d["_fps"] = max(1, round(segundos * fps)), fps
    if d["motor"] == "cuarto":
        ritmo = max(9, round(len(d["texto"]) / max(0.8, segundos * 0.6)))  # termina de escribirse con aire para leerlo
        d["guion"] = {"camara": [[0, [-0.3, 0.2, 1.3, 38]], [round(segundos, 2), [0.1, 0.1, 1.05, 38], "inOut"]],
                      "lampara": [[0, 1], [round(segundos * 0.55, 2), 0.2, "out"]], "pantalla": [[0, "type"]],
                      "texto": [[0, ""], [0.25, d["texto"], ritmo]]}
    elif d["motor"] in BLANDOS:
        d["inicio"] = {k: d[k] for k in ("molde", "sabor", "barra", "palabra")}
        d["eventos"] = [{"t": 0, "camara": {"zoom": 1.45, "giro": -14}},
                        {"t": 0, "camara": {"zoom": 1.6, "giro": 14}, "dur": round(max(1.0, segundos), 2)},
                        {"t": round(segundos * 0.35, 2), "apachurrar": [0.4, -0.1], "fuerza": 1.2}]
    return d


def pagina(m):
    return "motores/" + PAGINAS[m["motor"]] if m.get("motor") in PAGINAS else "tres/escena.html"


def peso(m):
    return PESO.get(m.get("motor"), 1.0)


def aplicar(escenas):
    """Convierte en escenas 3D las que piden un motor, hasta el tope del video, y regresa la lista. Una de más o repetida
    vuelve a su set si lo tiene; si no tenía nada más que mostrar se quita, y la escena anterior dura más."""
    salida, usadas, quedan = [], set(), tope()
    for e in escenas:
        m = modelo(e)
        if m:
            clave = (m["motor"], m.get("toma") or m.get("texto") or m.get("palabra"))
            if quedan > 0 and clave not in usadas:
                usadas.add(clave)
                quedan -= 1
                e["modelo"], e["tipo"] = m, "3d"
            else:
                for k in ("mundo", "mensaje", "blando"):
                    e.pop(k, None)
                if isinstance(e.get("modelo"), dict) and not e["modelo"].get("objetos"):
                    e.pop("modelo")
                if not e.get("modelo") and not e.get("pantalla") and not e.get("broll"):
                    if salida:
                        continue
                    e["tipo"] = "ilustracion"
                    e.setdefault("motivo", "libro")
        salida.append(e)
    return salida


def menu():
    """La lista para el prompt del director."""
    return "; ".join(f"{k} ({v[2]})" for k, v in MUNDOS.items())
