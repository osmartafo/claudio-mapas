"""Los dos cerebros que cuidan el CONTENIDO de los guiones (no la estructura, que ya la revisan otros).

  Zepfilms  pregunta por la persona: qué quiere, qué hizo mal, cuánto le cuesta y en qué queda distinta.
  Rexan     pregunta por el que mira: por qué le importa, qué creía al revés, qué hay en juego y si dan ganas de discutirlo.
            Del guionista de Rexan se usa su criterio (el filtro de cinco notas y la regla de no inventar), no su voz ni sus temas.

Trabajan dos veces
  preparar()  antes de escribir: proponen cuatro contenidos, los califican y aquí se escoge el mejor.
  auditar()   después: leen SOLO el texto, como un desconocido, y tienen que copiar la frase que prueba cada cosa. Aquí se comprueba
              que esa frase de verdad esté en el guion, para que no se aprueben solos.
Si la IA falla en cualquiera de las dos, el video sigue: son un filtro, no un requisito.
"""
import json, re, unicodedata

NOTAS = ("personaje", "apuesta", "sorpresa", "te_toca", "se_ve")
MINIMO = 18  # de 25, el mismo corte del filtro de Rexan

CRITERIO = """LOS DOS CEREBROS
ZEPFILMS mira a la persona
- Quiere algo con todas sus fuerzas y hace algo que NO debería por conseguirlo: miente, esconde, presiona, se calla, no llega.
- Lo que hizo le cuesta algo que no se recupera: una persona, su familia, dinero, la confianza, una despedida.
- Al final sabe algo de sí mismo que al principio no admitía. Un personaje sin falla no le importa a nadie.
REXAN mira al que está viendo, del 1 al 5
- personaje: 5 si reconoces a esa persona (o eres tú). 1 si es cualquiera.
- apuesta: 5 si se puede perder algo grande. 1 si se trata de un objeto, un detalle bonito o una coincidencia.
- sorpresa: 5 si creías lo contrario. 1 si se adivina.
- te_toca: 5 si alguien lo manda diciendo "esto me pasó" o se pelea en los comentarios por quién tuvo la razón.
- se_ve: 5 si se cuenta con cosas y lugares que se pueden mostrar.
CONTENIDO QUE YA NO SE ACEPTA
- El ex que en secreto hacía algo lindo y el otro lo descubre por un objeto (el reloj, el boiler, la taza, la camisa).
- El fantasma amable, el cliente que ya estaba muerto, la regla heredada que se rompe porque sí.
- La pieza de un objeto que "no está de adorno" si saberlo no le cambia nada al que mira."""

GENEROS = {
    "amor": """AMOR: una confesión. Alguien admite lo que hizo dentro de una relación y nunca había dicho. No busca que lo perdonen.
Buenos terrenos: celos, dinero, una familia que opina, una mentira que creció, quedarse por miedo, irse sin explicar, una enfermedad,
no haber estado cuando hacía falta. Nada de violencia física ni de menores.""",
    "terror": """TERROR: el miedo sale de una culpa. Quien cuenta le hizo algo a alguien (o lo dejó pasar) y lo escondió. Lo que regresa
sabe exactamente qué hizo. La casa, el objeto o el juego que da miedo es el mismo de aquella vez. Sin sangre ni violencia a la vista.""",
}

PREPARAR = """Eres la sala de guionistas de STORY, un canal mexicano de videos cortos. Aquí no se escribe el guion: se decide QUÉ se va a contar.

{criterio}

{genero}

Con la IDEA que te dan, propón cuatro contenidos MUY distintos entre sí. La idea es un punto de partida: si es débil, busca qué
secreto humano hay detrás. El primero que se te ocurra seguro ya lo contó todo el mundo: no lo pongas.
Cada uno tiene que ser creíble, pasar en pocos lugares de una casa o un barrio y caber en un minuto.
Califícalos con dureza: un 5 es raro.

Responde SOLO con JSON
{{"historias": [{{"confesion": "lo que hizo, en una frase que diría esa persona y que obliga a preguntar por qué",
 "quiere": "", "hace_mal": "la decisión que no debió tomar", "le_cuesta": "lo que ya no se recupera",
 "se_calla": "lo que todavía no admite y sale al final", "a_debate": "la pregunta por la que la gente se pelearía en comentarios",
 "ultima_imagen": "lo último que se ve o se oye, sin explicarlo",
 "notas": {{"personaje": 0, "apuesta": 0, "sorpresa": 0, "te_toca": 0, "se_ve": 0}}}}]}}"""

AUDITAR = """Eres dos auditores de contenido en uno. Lees un guion corto por primera vez, no conoces a quien lo escribió y no le debes nada.
No opines de la estructura ni de la ortografía. Solo de esto: ¿lo que cuenta VALE la pena?

{criterio}

Para cada punto de "pruebas" copia la frase EXACTA del guion que lo demuestra. Si no hay ninguna, deja "". No la arregles ni la resumas.
{pruebas}
Las notas son del texto, no de la idea. Un guion correcto que no le mueve nada a nadie saca 12.
"ordenes": de cero a cuatro cambios de CONTENIDO, concretos (qué hecho cambiar y por cuál), empezando por el más grave. Vacío si ya funciona.

Responde SOLO con JSON
{{"pruebas": {{{claves}}}, "notas": {{"personaje": 0, "apuesta": 0, "sorpresa": 0, "te_toca": 0, "se_ve": 0}},
 "en_una_frase": "de qué trata, dicho a un amigo", "ordenes": []}}"""

PRUEBAS = {
    "historia": {"quiere": "dónde se nota lo que quería", "hace_mal": "lo que hizo y no debía", "le_cuesta": "lo que perdió por eso",
                 "se_descubre": "lo que cambia lo que creíamos de quien habla"},
    "explicacion": {"creias": "lo que la gente cree y no es cierto, o lo que no cuadra", "verdad": "la causa real",
                    "te_toca": "por qué le importa al que mira, o qué puede hacer con eso"},
}


def _plano(t):
    t = "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn")
    return " ".join(re.findall(r"\w+", t))


def total(notas):
    """Suma de las cinco notas, cada una entre 1 y 5; lo que falte o venga raro cuenta 1."""
    suma = 0
    for n in NOTAS:
        try:
            suma += max(1, min(5, int(float((notas or {}).get(n)))))
        except (TypeError, ValueError, OverflowError, AttributeError):
            suma += 1
    return suma


def _contadas(maximo=10):
    """Los títulos más nuevos del canal, para no volver a contar el mismo secreto."""
    import os
    from . import anticopia
    salida = []
    try:
        for ruta in sorted(anticopia._specs_publicados(), key=os.path.getmtime, reverse=True)[:maximo]:
            with open(ruta, encoding="utf-8") as f:
                salida.append(str(json.load(f).get("titulo") or "")[:90])
    except (OSError, ValueError, AttributeError):
        pass
    return [t for t in salida if t]


def preparar(tema, genero, cliente, llamar, detalle=""):
    """La mejor de cuatro historias, o None si no se pudo. Si ninguna llega al mínimo se piden otras cuatro, una sola vez."""
    sistema = PREPARAR.format(criterio=CRITERIO, genero=GENEROS[genero])
    pedido, mejor = f"IDEA: {tema}\n{detalle}".strip(), None
    ya = _contadas()
    if ya:
        pedido += "\nYA CONTADAS, busca otro secreto: " + "; ".join(ya)
    for vuelta in range(2):
        try:
            datos = llamar(cliente, sistema, pedido, 4000)
        except Exception as err:
            print("No se pudo preparar el contenido:", err)
            break
        lista = datos.get("historias") if isinstance(datos, dict) else None
        for h in lista if isinstance(lista, list) else []:
            if isinstance(h, dict) and all(str(h.get(k) or "").strip() for k in ("confesion", "hace_mal", "le_cuesta")):
                h = dict(h, total=total(h.get("notas")))
                if mejor is None or h["total"] > mejor["total"]:
                    mejor = h
        if mejor and mejor["total"] >= MINIMO:
            break
        pedido += "\n\nTus cuatro propuestas anteriores no llegaron: hay poco en juego. Trae otras, con una decisión más difícil de confesar."
    return mejor


def ficha(h):
    """El contenido elegido, listo para pegarse en el pedido del guionista."""
    if not h:
        return ""
    nombres = (("confesion", "Confesión"), ("quiere", "Quiere"), ("hace_mal", "Lo que hizo mal"), ("le_cuesta", "Lo que le costó"),
               ("se_calla", "Lo que no admite hasta el final"), ("a_debate", "Lo que se va a discutir"), ("ultima_imagen", "Última imagen"))
    return "\n\nCONTENIDO YA DECIDIDO (cuéntalo; no lo suavices ni hagas bueno a quien habla)\n" + "\n".join(
        f"{n}: {h[k]}" for k, n in nombres if str(h.get(k) or "").strip())


def _esta(cita, texto):
    """¿La frase citada de verdad sale del guion? Se perdona una palabra cambiada de cada cinco."""
    c, t = _plano(cita).split(), _plano(texto)
    if len(c) < 3:
        return False
    if " ".join(c) in t:
        return True
    trios = [" ".join(c[i:i + 3]) for i in range(len(c) - 2)]
    return sum(x in t for x in trios) >= len(trios) * 0.6


def auditar(texto, cliente, llamar, tipo="historia"):
    """{"aprobado", "total", "ordenes", "en_una_frase"}. "ordenes" ya incluye lo que dijo tener y no está en el texto."""
    pruebas = PRUEBAS[tipo]
    sistema = AUDITAR.format(criterio=CRITERIO, pruebas="\n".join(f"- {k}: {v}" for k, v in pruebas.items()),
                             claves=", ".join(f'"{k}": ""' for k in pruebas))
    try:
        d = llamar(cliente, sistema, "GUION\n" + texto, 3000)
        if not isinstance(d, dict) or not isinstance(d.get("notas"), dict):
            raise ValueError("respuesta sin notas")
    except Exception as err:
        print("Los auditores de contenido no contestaron:", err)
        return {"aprobado": True, "total": None, "ordenes": [], "en_una_frase": "", "error": str(err)[:160]}
    citas = d.get("pruebas") if isinstance(d.get("pruebas"), dict) else {}
    faltan = [f"Falta en el texto: {v}. Ponlo como un hecho, no como una explicación." for k, v in pruebas.items() if not _esta(citas.get(k) or "", texto)]
    suma = total(d["notas"])
    ordenes = d.get("ordenes") if isinstance(d.get("ordenes"), list) else []
    ordenes = [str(o).strip() for o in ordenes if str(o).strip()][:4]
    bien = suma >= MINIMO and not faltan
    if not bien and not faltan and not ordenes:
        flojas = sorted(NOTAS, key=lambda n: total({n: d["notas"].get(n)}))[:2]
        ordenes = ["Lo que cuenta importa poco. Sube " + " y ".join(flojas) + ": más en juego y una decisión más difícil de confesar."]
    return {"aprobado": bien, "total": suma, "notas": {n: d["notas"].get(n) for n in NOTAS}, "ordenes": faltan + ordenes,
            "en_una_frase": str(d.get("en_una_frase") or "")[:200]}
