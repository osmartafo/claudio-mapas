"""El guionista de STORY con el Método Eslabón (docs/metodo-guion-story.md).

Un video ya no sale de una sola llamada gigante. Sale de pasos separados y baratos
  a. investigación con búsqueda web: hechos con la URL de donde salieron (y se comprueba que esa URL sí la vio la búsqueda)
  b. guion a partir de esos hechos, sin búsqueda
  c. director de escenas, sin búsqueda
  d. revisor en código (story/revisor.py y story/anticopia.py): palabras, cifras con letra, muletillas, copia, gancho repetido,
     desde en orden, textos cortos, coordenadas, zonas, ritmo de dibujos. Repara en código todo lo que puede.
Solo lo que el código no puede arreglar gasta una llamada de reparación, y nunca más de dos por tema.

El formato de salida es el mismo de siempre (motor.Short y fabrica lo consumen igual). Se agregan campos opcionales
  hechos, metodo, revision, auditoria, esqueleto, llamadas
"""
import gzip
import json
import os
import re
import time
import unicodedata

from json_repair import repair_json
import anthropic

from . import actos, anticopia, gasto, humano, revisor
from .revisor import ESCENAS_MIN

MODELO = os.environ.get("STORY_MODELO", "claude-haiku-5-5")
MAX_REPARACIONES = 2  # tope duro: nunca más de dos llamadas de reparación por tema
HECHOS_MIN = int(os.environ.get("STORY_HECHOS_MIN", "3"))

# ================================ el método ================================
METODO = """MÉTODO ESLABÓN (el método propio de STORY)
Un video de STORY no cuenta una anécdota. Explica un MECANISMO, una cadena de causas que se puede decir como
"pasó A, eso obligó a B, y por eso hoy vemos C". Cada eslabón es un hecho comprobado con fuente.

0. QUE IMPORTE. Antes de explicar algo contesta dos cosas. ¿Qué cree la gente que NO es cierto? ¿Qué le cambia saberlo al que está
   viendo (su cuerpo, su dinero, su casa, su seguridad, su país)? Si la respuesta es "nada", busca otro ángulo del mismo tema.
   Una pieza curiosa que no le cambia nada a nadie no es un video.
1. ÁNGULO. De todo lo que se sabe del tema elige el eslabón escondido, la causa que casi nadie conoce y que, una vez dicha,
   ordena todo lo demás. Si la historia se puede contar sin un "porque", ese ángulo no sirve.
2. PREGUNTA DE ARRANQUE. La primera frase pone frente al espectador algo concreto y comprobable que no cuadra (lo que se ve
   en el mapa o en el objeto) y deja abierta una sola pregunta que el video va a contestar. Es una afirmación precisa,
   con un dato, nunca una fórmula ni una pregunta retórica.
3. ESCALERA DE REVELACIONES. Tres o cuatro peldaños. Cada peldaño contesta lo que dejó abierto el anterior y abre lo
   siguiente. Cada uno trae un dato nuevo (año, cifra, nombre, lugar, medida) que cambia lo que el espectador creía.
   El peso sube de lo pequeño a lo grande, de una decisión a sus consecuencias.
4. DATO CON FUENTE. Solo se dice lo que está en la lista de hechos verificados. Una cifra que no está en los hechos no se dice.
   Si un hecho es discutido, se dice quién lo afirma.
5. RESPUESTA Y REGRESO. La respuesta cierra la pregunta de arranque con el mecanismo completo, en el penúltimo momento.
   La última frase vuelve a la imagen o a la palabra clave de la primera, ya con su significado nuevo.
6. RITMO VISUAL. Una idea por toma. Cada toma muestra la evidencia de lo que dice la voz (la zona, la ruta, la pieza, la cifra).
   La imagen agrega, no repite.
7. VOZ. Español de México, claro, sin solemnidad y sin exagerar. Frases completas de cuatro a dieciocho palabras, unidas con
   pero, por eso, entonces: que suene a alguien que te lo explica, no a una lista de datos. Verbos concretos. Cifras, años y medidas SIEMPRE con letra. Prohibido: "sabías que", "en este video", "no vas a creer",
   "quédate hasta el final", pedir like, seguir o comentar, "increíble", "fascinante", "no manches", "spoiler",
   "la razón es más extraña de lo que crees", "no está de adorno", "y eso no fue lo peor", frases hechas y adjetivos sin dato.

""" + humano.VOZ + "\n"

PROMPT_INVESTIGACION = """Eres el INVESTIGADOR de STORY, un canal de shorts que explica por qué las cosas son como son.
Tu trabajo no es escribir el guion. Es encontrar el mecanismo del tema y los hechos que lo prueban.

CON LA BÚSQUEDA WEB
- Haz búsquedas precisas (máximo las que te permiten). Prefiere fuentes primarias, oficiales, académicas, museos,
  enciclopedias y medios serios. Nada de redes sociales, foros ni sitios de curiosidades sin autor.
- Junta de seis a diez hechos. Cada hecho es UNA afirmación comprobable (con año, cifra, nombre, lugar o medida cuando exista).
- Cada hecho lleva la URL EXACTA de una página que apareció en tus resultados y una cita textual corta de esa página.
  Si no tienes la URL exacta, el hecho no va. En los hechos las cifras van con número, tal como las dice la fuente.
- Si dos fuentes no coinciden, escribe las dos versiones en "dato" y di quién afirma cada una.
- Encuentra el mecanismo, la cadena de causas, y marca cuál hecho es el eslabón escondido (lo que casi nadie sabe).
- "creencia": lo que casi todos creen del tema y tus fuentes desmienten o matizan. "te_toca": en qué le afecta al que mira. Sin exagerar.
- Anota en "descartados" los ángulos obvios o anecdóticos que NO conviene usar.

Responde SOLO con JSON compacto
{"pregunta": "la pregunta que el video va a contestar, en una línea",
 "mecanismo": "A, por eso B, por eso C, en una o dos frases",
 "eslabon_escondido": "h3", "creencia": "", "te_toca": "",
 "hechos": [{"id": "h1", "dato": "afirmación", "fuente": "https://...", "cita": "texto corto copiado de la fuente"}],
 "descartados": ["ángulo que no se usa"]}
"""

PROMPT_GUION = """Eres el GUIONISTA de STORY, un canal de documentales cortos de historia y geografía con mapas.
Personalidad: documental sobrio y elegante, con ritmo de short. Curiosidad, rigor y claridad. Cero clickbait.

""" + METODO + """

RECIBES la investigación (pregunta, mecanismo y hechos con id) y el estilo del narrador de este video.
ESCRIBE un guion de 125 a 150 palabras (de cincuenta a cincuenta y ocho segundos de voz) con estas funciones, en este orden.
Son funciones, no frases fijas. Redáctalas con palabras propias para este tema.
- Arranque (una o dos frases). La pregunta de arranque, con un hecho que se pueda mostrar en el mapa desde el segundo cero.
- Peldaños (tres o cuatro). Cada uno con un hecho de la lista, cada uno más pesado que el anterior.
- Respuesta. El mecanismo completo que contesta el arranque.
- Regreso. Una frase final que retoma la palabra o la imagen de la primera frase.
REGLAS
- El tema que te dan es solo el asunto. No copies su redacción como primera frase.
- Usa solo hechos de la lista. Cada cifra, año o nombre del guion sale de un hecho y lo anotas en "trazas".
- Cifras y años con letra (mil ochocientos cincuenta y nueve, doce mil kilómetros cuadrados). Sin rayas ni comillas.
- "revelacion" son 2 o 3 palabras EXACTAS del guion donde cae la respuesta.

Responde SOLO con JSON compacto
{"titulo": "máximo 70 caracteres, sin clickbait", "descripcion": "2 a 4 frases y 3 hashtags al final",
 "pregunta": "", "mecanismo": "", "eslabones": [{"texto": "qué revela este peldaño", "hecho": "h2"}], "respuesta": "",
 "guion": "texto completo que leerá la voz", "revelacion": "",
 "trazas": [{"frase": "fragmento del guion", "hechos": ["h1"]}]}
"""

PROMPT_GUION_CURIOSIDAD = """Eres el GUIONISTA de STORY para shorts de curiosidades en 3D (por qué las cosas cotidianas son como son).
Tono: alguien que sabe mucho y te lo explica claro, en segunda persona, en español de México, sin exagerar.

""" + METODO + """

RECIBES la investigación (pregunta, mecanismo y hechos con id) y el estilo del narrador de este video.
ESCRIBE un guion de 125 a 150 palabras con estas funciones, en este orden. Son funciones, no frases fijas.
- Arranque. El objeto, el animal o la situación concreta que el espectador conoce, y lo que no cuadra de eso.
- Peldaños (tres o cuatro). El mecanismo paso por paso, como si lo armaras frente a la cámara, cada paso con un verbo de
  acción y un dato concreto (medida, material, año, nombre) de la lista de hechos.
- Respuesta. El eslabón escondido que explica todo.
- Regreso. La última frase vuelve al objeto o la palabra del arranque, ya con su significado nuevo.
REGLAS
- El tema que te dan es solo el asunto. No copies su redacción como primera frase.
- Usa solo hechos de la lista y anota cuáles en "trazas". Cifras con letra. Sin rayas ni comillas.
- Cada frase se puede mostrar en pantalla con un objeto 3D.

Responde SOLO con JSON compacto
{"titulo": "máx 70 caracteres", "descripcion": "2 a 4 frases y 3 hashtags",
 "esqueleto": {"premisa": "el mecanismo en una frase", "gancho": "la frase de arranque", "promesa": "la pregunta que deja abierta",
   "pasos": ["peldaño 1", "peldaño 2", "peldaño 3"], "giro": "el peldaño que cambia lo que creías", "remate": "la respuesta",
   "siembra": "qué del arranque se paga al final", "cierre": "la frase de regreso"},
 "guion": "texto completo que leerá la voz", "revelacion": "2 o 3 palabras exactas del guion",
 "trazas": [{"frase": "fragmento", "hechos": ["h1"]}],
 "objetos": ["8 a 15 objetos físicos para mostrar en 3D, en inglés y en singular (onion, knife, eye)"]}
"""

PROMPT_REPARAR = """Eres el script doctor de STORY. Recibes un guion, los hechos verificados y la lista de problemas que encontró
el revisor automático. Corrige SOLO esos problemas y protege lo demás.

""" + METODO + """

- Si sobran o faltan palabras, ajusta quitando relleno o agregando un dato de la lista, nunca inventando.
- Si comparte frases con otros textos, reescribe esas frases con palabras propias y otra construcción.
- Si el gancho repite uno anterior del canal, escribe una pregunta de arranque nueva, con otra forma y otro dato.
- Cifras con letra. Sin muletillas. Mantén los hechos.

Responde SOLO con JSON {"guion": "guion corregido", "revelacion": "2 o 3 palabras exactas del guion"}
"""

PROMPT_DIRECCION_MAPAS = """Eres el DIRECTOR de escenas de STORY para un short vertical con mapas. Recibes el guion final y los hechos.
Dirige UN CAMBIO FUERTE DE TOMA CADA 2.5 A 3.5 SEGUNDOS, de 16 a 22 escenas. Cada escena empieza cuando la voz dice su "desde".
Ritmo visual del método: una idea por toma y cada toma muestra la evidencia de lo que dice la voz. Alterna sin repetir dos
veces seguidas el mismo tipo de toma: mapa abierto (continente), acercamiento fuerte (país, estado o ciudad), dibujo animado
(broll), zona que se pinta, flecha que avanza, pin con nombre, cifra grande. La primera toma ya se mueve y muestra el lugar
del arranque desde el segundo cero.

Responde SOLO con JSON compacto
{"latitud_media": 30,
 "territorios": {"nombre_corto": [[lon, lat], [lon, lat], ...]},
 "escenas": [{"desde": "2 o 3 palabras EXACTAS del guion", "camara": [lon_centro, lat_centro, ancho_en_grados],
   "año": "1859", "titulo": "máximo 5 palabras", "cifra": "máximo 4 palabras",
   "zonas": [{"zona": "pais:GTM", "estilo": "oro", "desde": "palabras exactas", "mantener": false}],
   "etiquetas": [{"texto": "máximo 3 palabras", "lugar": [lon, lat], "desde": "palabras exactas"}],
   "pines": [{"texto": "máximo 3 palabras", "lugar": [lon, lat], "desde": "palabras exactas"}],
   "flechas": [{"puntos": [[lon, lat], [lon, lat]], "desde": "palabras exactas"}],
   "broll": {"motivo": "tratado", "desde": "palabras exactas"}}]}

REGLAS
- La primera escena no lleva "desde". Todo "desde" copia 2 o 3 palabras que aparecen tal cual en el guion, en orden.
- Cada escena con 1 o 2 cosas, nunca vacía. "titulo" solo en 5 a 7 escenas clave (arranque, cada peldaño, respuesta).
- "año" en cada escena donde cambia la época. Textos en pantalla cortos: titulo 5 palabras, cifra 4, etiquetas y pines 3.
  En pantalla las cifras pueden ir con número (1859, 12 mil km²). La voz ya las dice con letra.
- Zonas: "pais:XXX" con código ISO de 3 letras, "estado:ISO:nombre" (estado:USA:texas) o "territorio:nombre_corto" definido
  en "territorios" (de 6 a 14 puntos). Estilos: oro (protagonista), rojo (pérdida o conflicto), crema (contexto),
  contorno (solo borde), foco (oscurece lo demás).
- "camara": ancho de 3 grados (una ciudad) a 60 (un continente). Entre mapas seguidos cambia mucho el ancho para que el corte pegue.
- "broll" es un dibujo animado que tapa el mapa de 3 a 5 segundos. Motivos: muralla, barco, tratado, ejercito, ciudad, tren,
  avion, montanas, rio, corona, bandera, batalla, multitud, reloj, puente, brujula, frontera, libro, fuego, dinero.
  De 5 a 7 por video. Nunca dos broll seguidos. La primera y la última escena son de mapa.
- Coordenadas reales con máximo 2 decimales (lon negativa al oeste, lat negativa al sur). Sin campos vacíos.
"""

PASO_DIRECCION = """Eres el director de animación 3D de STORY. Recibes un guion final y su esqueleto.
Dirige el video con UN CORTE CADA 2.5 A 4 SEGUNDOS (12 a 18 escenas), con modelos 3D reales.
Reglas de STORY para el 3D: la cámara nunca se queda quieta (cada toma se acerca o se desliza); lo que pasa en pantalla cae
justo antes de su palabra; la luz sigue el tono de lo que se cuenta (clara para explicar, cálida para el peligro, nocturna
para el misterio); nada a menos de 2 m del lente tapando lo importante; una cifra va discreta arriba, sin tapar el objeto;
la imagen muestra la evidencia, la voz no describe lo que ya se ve.

ESCENA 3D (el tipo principal, 70 a 85 por ciento)
{"desde": "2 o 3 palabras exactas del guion", "tipo": "3d", "cifra": "opcional, máximo 4 palabras",
 "modelo": {
   "objetos": [
     {"id": "cebolla", "catalogo": "onion", "tamano": 0.1, "pos": [0, 0, 0], "rot": [0, 30, 0]},
     {"id": "tabla", "catalogo": "cutting board", "tamano": 0.4, "pos": [0, 0, 0]},
     {"id": "base", "forma": "cilindro", "radio": 0.02, "alto": 0.5, "pos": [1, 1, 0], "color": "#FF5A4E"}
   ],
   "camara": [{"t": 0, "pos": [0.6, 0.4, 0.7], "mira": [0, 0.05, 0]}, {"t": 1, "pos": [0.25, 0.15, 0.3], "mira": [0, 0.05, 0]}],
   "animar": [{"id": "cebolla", "t0": 0, "t1": 1, "girar": [0, 40, 0]}],
   "etiquetas": [{"texto": "capa", "en": [0, 0.12, 0], "t0": 0.4}],
   "flechas": [{"de": [0.3, 0.3, 0.1], "a": [0.05, 0.08, 0], "t0": 0.5}]
 }}
REGLAS DEL 3D
- Usa SIEMPRE modelos reales con "catalogo": el nombre EXACTO de una categoría de la lista que te doy, la más cercana a lo
  que dice la voz. "tamano" es la medida mayor del objeto real en metros. Los modelos se apoyan solos en el piso (y = 0).
- PROHIBIDO armar con formas simples algo orgánico o reconocible: partes del cuerpo, personas, animales, comida, plantas,
  vehículos. Si no hay categoría, muestra otro objeto REAL de la lista que cuente la misma idea, o usa una ilustración.
  Una escena hecha solo de formas simples se elimina automáticamente.
- Formas simples ("forma": caja, cilindro, cono, esfera, toro, capsula, engrane, resorte, tubo, plano) SOLO para piezas que
  no existan en la lista o para señalar algo, con "color" y opcional "material" (metal, madera, plastico, vidrio, brillo, luz).
- Pocos objetos por escena (1 a 4) sin encimarse. "camara": 2 a 4 puntos con "t" de 0 a 1, a 1.5 a 3 veces el tamaño del objeto.
- "animar": "girar", "mover", "escala", "aparece", "desaparece", "girar_siempre", "rebote".
- Escenas seguidas pueden repetir el set con otra cámara. "etiquetas" de 1 a 2 palabras, "flechas" para señalar la pieza.

LAS COSAS ACTÚAN ("actos" dentro de "modelo", de 0 a 2 por escena, en al menos la mitad)
{"verbo": "cae", "id": "cebolla", "t": 0.4, "alto": 0.3}. "t" son segundos desde que empieza la escena.
""" + actos.menu() + """
Muestra el mecanismo FUNCIONANDO, no la pieza quieta: lo que la voz explica tiene que pasar en pantalla.

ESCENA ILUSTRACION (10 a 20 por ciento, para ideas abstractas)
{"desde": "palabras exactas", "tipo": "ilustracion", "motivo": "reloj", "titulo": "máximo 5 palabras"}
Motivos: muralla, barco, tratado, ejercito, ciudad, tren, avion, montanas, rio, corona, bandera, batalla, multitud, reloj, puente,
brujula, frontera, libro, fuego, dinero.

REGLAS GENERALES
- La primera escena no lleva "desde" y es 3D con el objeto del arranque.
- Todo "desde" copia 2 o 3 palabras que aparecen tal cual en el guion, en orden.
- Nunca dos ilustraciones seguidas. JSON compacto, números con máximo 2 decimales.

Responde SOLO con JSON {"escenas": [ ... ]}
"""

PASO_AUDITORIA = """Eres el script doctor de STORY. Recibes un guion de short y lo que ya encontró el revisor automático.
Revísalo con el Método Eslabón y sé exigente.

""" + METODO + """

PREGUNTAS DEL REVISOR
1. ¿Explica un mecanismo (una cadena de causas) o solo cuenta una anécdota?
2. ¿La primera frase es una pregunta de arranque concreta, con un dato, sin fórmulas?
3. ¿Cada peldaño contesta el anterior, trae un dato nuevo y pesa más? Marca el peldaño flojo.
4. ¿Hay datos sin fuente, vagos o exagerados?
5. ¿La respuesta cierra la pregunta y la última frase regresa a la primera?
6. ¿Suena a persona de México hablando, con frases cortas, sin muletillas ni frases hechas?
Luego REESCRIBE el guion corrigiendo lo que encontraste, con 125 a 150 palabras, cifras con letra, sin inventar datos.

Responde SOLO con JSON
{"calificacion": 1 a 10 del guion recibido, "problemas": ["problema concreto y en qué frase"], "funciona": ["lo que se protegió"],
 "guion": "guion reescrito"}
"""

# nombres de antes, por si algo de fuera los busca
PASO_GUION = PROMPT_GUION_CURIOSIDAD
SISTEMA = PROMPT_GUION
SISTEMA_CURIOSIDADES = PROMPT_GUION_CURIOSIDAD


# ================================ llamadas ================================
_ESFUERZO_OK = {"valor": True}  # si la API no acepta el ajuste de esfuerzo, se deja de mandar


def _una_llamada(cliente, sistema, contenido, max_tokens, buscar, busquedas):
    params = dict(model=MODELO, max_tokens=max_tokens, messages=[{"role": "user", "content": contenido}],
                  system=[{"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}])
    if buscar:
        params["tools"] = [{"type": "web_search_20250305", "name": "web_search",
                            "max_uses": busquedas or int(os.environ.get("STORY_BUSQUEDAS", "3"))}]
    if _ESFUERZO_OK["valor"]:
        # esfuerzo bajo: el modelo piensa poco y gasta sus tokens en el JSON
        params["extra_body"] = {"output_config": {"effort": os.environ.get("STORY_ESFUERZO", "low")}}
    try:
        with cliente.messages.stream(**params) as flujo:
            return gasto.claude(MODELO, flujo.get_final_message())
    except anthropic.BadRequestError as err:
        if "extra_body" in params and ("effort" in str(err) or "output_config" in str(err)):
            _ESFUERZO_OK["valor"] = False
            params.pop("extra_body")
            with cliente.messages.stream(**params) as flujo:
                return gasto.claude(MODELO, flujo.get_final_message())
        raise


def _texto_de(r):
    return "".join(getattr(b, "text", "") or "" for b in getattr(r, "content", []) or [] if getattr(b, "type", "") == "text")


def _json_de(texto):
    """El primer objeto JSON útil del texto (tolera texto antes, después y JSON cortado)."""
    for i in [m.start() for m in re.finditer(r"\{", texto or "")][:6]:
        for trozo in (texto[i:texto.rfind("}") + 1], texto[i:]):
            if not trozo:
                continue
            try:
                datos = json.loads(trozo)
            except ValueError:
                try:
                    datos = json.loads(repair_json(trozo))
                except Exception:
                    datos = None
            if isinstance(datos, dict) and datos:
                return datos
    return None


def _llamar(cliente, sistema, contenido, max_tokens, buscar=False, busquedas=None):
    """Pide JSON a la IA, con un segundo intento si no llega. Lo usan los cortos de ficción y /auditar."""
    if not buscar:  # con la Mac del dueño conectada, escribe su sesión de Claude; si no puede, sigue la API
        from . import taller
        datos = _json_de(taller.escribir(sistema, contenido + "\n\nResponde DIRECTO con el JSON, sin explicaciones antes ni después.") or "")
        if datos:
            return datos
    ultimo = None
    for intento in range(2):
        tope = max_tokens if not intento else min(32000, int(max_tokens * 2))
        pedido = contenido if not intento else contenido + "\n\nResponde DIRECTO con el JSON, sin explicaciones antes ni después."
        r = _una_llamada(cliente, sistema, pedido, tope, buscar, busquedas)
        datos = _json_de(_texto_de(r))
        if datos:
            return datos
        ultimo = getattr(r, "stop_reason", None)
        print(f"Respuesta de la IA sin JSON útil (motivo {ultimo}, intento {intento + 1})")
    raise ValueError(f"La IA no devolvió el formato esperado (motivo {ultimo}). Intenta de nuevo.")


class Presupuesto:
    """Cuenta las llamadas de un tema. Las de reparación (incluido repetir un JSON roto) tienen tope duro."""
    def __init__(self, max_reparaciones=MAX_REPARACIONES):
        self.max_reparaciones = max_reparaciones
        self.llamadas = []

    @property
    def reparaciones(self):
        return sum(1 for _, rep in self.llamadas if rep)

    def puede_reparar(self):
        return self.reparaciones < self.max_reparaciones

    def gastar(self, paso, reparacion=False):
        if reparacion and not self.puede_reparar():
            raise RuntimeError("Se acabaron las llamadas de reparación de este tema")
        self.llamadas.append((paso, reparacion))


_PRESUPUESTOS = {}     # slug -> (hora, Presupuesto): si mapas falla y fabrica pasa a curiosidad, se comparte el tope
_INVESTIGACIONES = {}  # slug -> (hora, investigación): la curiosidad de respaldo no vuelve a pagar la búsqueda
_VIGENCIA = 30 * 60


def _slug(tema):
    s = unicodedata.normalize("NFD", (tema or "").lower())
    s = "".join(c for c in s if c.isalnum() or c == " ")
    return "-".join(s.split()[:6])


def _presupuesto(tema):
    clave = _slug(tema)
    hora, p = _PRESUPUESTOS.get(clave, (0, None))
    if p is None or time.time() - hora > _VIGENCIA:
        p = Presupuesto()
    _PRESUPUESTOS[clave] = (time.time(), p)
    return p


def _cerrar_presupuesto(tema):
    _PRESUPUESTOS.pop(_slug(tema), None)


def reiniciar():
    """Olvida presupuestos e investigaciones guardadas (para pruebas)."""
    _PRESUPUESTOS.clear()
    _INVESTIGACIONES.clear()


def _pedir(cliente, pres, sistema, contenido, max_tokens, paso, buscar=False, busquedas=None, reparacion=False):
    """Una llamada que debe regresar JSON. Si llega roto y queda presupuesto, se repite una vez (cuenta como reparación)."""
    pres.gastar(paso, reparacion)
    r = _una_llamada(cliente, sistema, contenido, max_tokens, buscar, busquedas)
    datos = _json_de(_texto_de(r))
    if getattr(r, "stop_reason", None) == "max_tokens":  # cortada por tope: lo que repare json_repair viene incompleto
        datos = None
    if datos is None and pres.puede_reparar():
        print(f"{paso}: la respuesta no trajo JSON útil (motivo {getattr(r, 'stop_reason', None)}), reintento")
        pres.gastar(paso + " (JSON roto)", True)
        r = _una_llamada(cliente, sistema, contenido + "\n\nResponde DIRECTO con el JSON, sin texto antes ni después.",
                         min(32000, max_tokens * 2), buscar, busquedas)
        datos = _json_de(_texto_de(r))
    if datos is None:
        raise ValueError(f"La IA no devolvió el formato esperado en {paso}. Intenta de nuevo.")
    return datos, r


def _cliente(api_key=None):
    return anthropic.Anthropic(api_key=api_key or os.environ["ANTHROPIC_API_KEY"])


# ================================ a. investigación ================================
def _url_norm(u):
    u = (u or "").strip().lower()
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"^www\.", "", u)
    u = re.split(r"[?#]", u)[0]
    return u.rstrip("/")


def _campo(x, nombre):
    return x.get(nombre) if isinstance(x, dict) else getattr(x, nombre, None)


def _urls_vistas(r):
    """Las URL que la búsqueda web sí devolvió (resultados y citas). Vacío si no hubo búsqueda."""
    vistas = set()
    for b in _campo(r, "content") or []:
        if _campo(b, "type") == "web_search_tool_result":
            contenido = _campo(b, "content")
            for x in contenido if isinstance(contenido, list) else []:
                if _campo(x, "url"):
                    vistas.add(_url_norm(_campo(x, "url")))
        for c in _campo(b, "citations") or []:
            if _campo(c, "url"):
                vistas.add(_url_norm(_campo(c, "url")))
    return vistas


def _vista(url, vistas):
    u = _url_norm(url)
    return any(u == v or u.startswith(v + "/") or v.startswith(u + "/") for v in vistas)


def investigar(tema, modo="mapas", cliente=None, pres=None, busquedas=None):
    """Paso a: hechos con fuente. Si la búsqueda devolvió resultados, solo pasan los hechos cuya URL está entre ellos."""
    clave = _slug(tema)
    hora, guardada = _INVESTIGACIONES.get(clave, (0, None))
    if guardada and time.time() - hora < _VIGENCIA:
        return json.loads(json.dumps(guardada))
    cliente = cliente or _cliente()
    pres = pres or _presupuesto(tema)
    var = "STORY_BUSQUEDAS_CURIOSIDAD" if modo == "curiosidades" else "STORY_BUSQUEDAS"
    busquedas = busquedas or int(os.environ.get(var, "2" if modo == "curiosidades" else "3"))
    tipo = "una curiosidad de objetos, cuerpo, naturaleza o vida diaria" if modo == "curiosidades" else "historia y geografía con mapas"
    datos, r = _pedir(cliente, pres, PROMPT_INVESTIGACION, f"Tema del video ({tipo}): {tema}", 4000, "investigación",
                      buscar=True, busquedas=busquedas)
    vistas = _urls_vistas(r)
    hechos, rechazados = [], []
    for i, h in enumerate(datos.get("hechos") or []):
        if not isinstance(h, dict):
            continue
        url = str(h.get("fuente") or h.get("url") or "").strip()
        dato = str(h.get("dato") or "").strip()
        if not dato or not re.match(r"^https?://[^\s/]+\.[^\s]+$", url):
            rechazados.append(dato or str(h)[:80])
            continue
        h = {"id": str(h.get("id") or f"h{i + 1}"), "dato": dato, "fuente": url, "cita": str(h.get("cita") or "").strip()[:300],
             "verificado": _vista(url, vistas) if vistas else None}
        if h["verificado"] is False:  # la IA citó una página que su búsqueda nunca le mostró
            rechazados.append(dato)
            continue
        hechos.append(h)
    if len(hechos) < HECHOS_MIN:
        raise ValueError(f"La investigación solo encontró {len(hechos)} datos con fuente comprobable. Prueba con otro enfoque del tema.")
    inv = {"creencia": str(datos.get("creencia") or "").strip()[:300], "te_toca": str(datos.get("te_toca") or "").strip()[:300],
           "pregunta": str(datos.get("pregunta") or "").strip(), "mecanismo": str(datos.get("mecanismo") or "").strip(),
           "eslabon_escondido": datos.get("eslabon_escondido"), "hechos": hechos,
           "descartados": [str(x) for x in (datos.get("descartados") or [])][:6], "rechazados": rechazados[:10],
           "busqueda_comprobada": bool(vistas)}
    _INVESTIGACIONES[clave] = (time.time(), inv)
    return json.loads(json.dumps(inv))


def _resumen_hechos(inv):
    return json.dumps({"pregunta": inv.get("pregunta"), "mecanismo": inv.get("mecanismo"),
                       "eslabon_escondido": inv.get("eslabon_escondido"), "creencia": inv.get("creencia"), "te_toca": inv.get("te_toca"),
                       "hechos": [{"id": h["id"], "dato": h["dato"]} for h in inv["hechos"]]}, ensure_ascii=False)


# ================================ b. guion + d. revisión ================================
def _referencias(tema):
    try:
        return anticopia.todas(excluir_slug=_slug(tema) or None), anticopia.ganchos_propios(excluir_slug=_slug(tema) or None)
    except Exception as err:  # el filtro nunca tumba un video por no poder leer el disco
        print("Anti copia sin referencias:", err)
        return [], []


def _revisado(cliente, pres, base, inv, modo, tema, aviso):
    """Revisa en código y, si queda algo que el código no arregla, pide reparación (con tope)."""
    refs, ganchos = _referencias(tema)
    pregunta = base.get("pregunta") or inv.get("pregunta")
    guion, rev, rep = revisor.revisar_guion(base.get("guion"), modo, inv["hechos"], base.get("revelacion"), pregunta, refs, ganchos)
    while rep["duros"] and pres.puede_reparar():
        aviso("Corrigiendo el guion")
        pedido = json.dumps({"guion": guion, "problemas": rep["duros"] + rep["avisos"], "palabras": rep.get("palabras"),
                             "hechos": [{"id": h["id"], "dato": h["dato"]} for h in inv["hechos"]]}, ensure_ascii=False)
        try:
            arreglo, _ = _pedir(cliente, pres, PROMPT_REPARAR, pedido, 3000, "reparar guion", reparacion=True)
        except (ValueError, RuntimeError) as err:
            print("Reparación del guion falló:", err)
            break
        if not arreglo.get("guion"):
            continue
        nuevo = revisor.revisar_guion(arreglo["guion"], modo, inv["hechos"], arreglo.get("revelacion") or rev, pregunta, refs, ganchos)
        if len(nuevo[2]["duros"]) <= len(rep["duros"]) or rep.get("bloqueante"):
            guion, rev, rep = nuevo
    if rep.get("bloqueante") and os.environ.get("STORY_ANTICOPIA", "estricto") != "aviso":
        raise ValueError("El guion se parece demasiado a otro texto o repite un gancho del canal. " + "; ".join(rep["duros"])[:300])
    return guion, rev, rep


def _fuentes(base, inv):
    usados = set()
    for t in base.get("trazas") or []:
        if isinstance(t, dict):
            usados |= {str(i) for i in (t.get("hechos") or [t.get("hecho")]) if i}
    for e in base.get("eslabones") or []:
        if isinstance(e, dict) and e.get("hecho"):
            usados.add(str(e["hecho"]))
    elegidos = [h for h in inv["hechos"] if h["id"] in usados] or inv["hechos"]
    return list(dict.fromkeys(h["fuente"] for h in elegidos))


def _esqueleto(base, inv, guion):
    """El esqueleto con las mismas claves que ya muestra el bot (texto_auditoria)."""
    frs = anticopia.frases(guion)
    pasos = [e.get("texto", "") if isinstance(e, dict) else str(e) for e in base.get("eslabones") or []]
    es = dict(base.get("esqueleto") or {})
    es.setdefault("premisa", base.get("mecanismo") or inv.get("mecanismo"))
    es.setdefault("gancho", frs[0] if frs else "")
    es.setdefault("promesa", base.get("pregunta") or inv.get("pregunta"))
    if pasos:
        es.setdefault("pasos", pasos)
    es.setdefault("remate", base.get("respuesta"))
    es["cierre"] = frs[-1] if frs else es.get("cierre", "")
    es["gancho"] = frs[0] if frs else es.get("gancho", "")
    return {k: v for k, v in es.items() if v}


def _auditoria(rep_g, rep_e=None, inv=None):
    funciona = [f"{rep_g.get('palabras')} palabras"]
    if not rep_g.get("bloqueante"):
        funciona.append("sin frases copiadas y con gancho nuevo")
    if inv:
        funciona.append(f"{len(inv['hechos'])} hechos con fuente" + (" comprobada por la búsqueda" if inv.get("busqueda_comprobada") else ""))
    problemas = rep_g.get("duros", []) + rep_g.get("avisos", []) + (rep_e or {}).get("duros", [])
    return {"calificacion": revisor.calificar(rep_g, rep_e), "problemas": problemas[:8], "funciona": funciona,
            "reparado_en_codigo": (rep_g.get("reparado", []) + (rep_e or {}).get("reparado", []))[:20]}


def _guion(cliente, pres, tema, inv, estilo_texto, modo, aviso):
    sistema = PROMPT_GUION_CURIOSIDAD if modo == "curiosidades" else PROMPT_GUION
    pedido = f"Tema del video: {tema}\n\nINVESTIGACIÓN\n{_resumen_hechos(inv)}\n\n{estilo_texto}".strip()
    base, _ = _pedir(cliente, pres, sistema, pedido, 3000, "guion")
    if not base.get("guion"):
        raise ValueError("El guionista no devolvió el guion. Intenta de nuevo.")
    guion, rev, rep = _revisado(cliente, pres, base, inv, modo, tema, aviso)
    guion, rev, rep = _con_cerebros(cliente, pres, base, inv, modo, tema, guion, rev, rep, aviso)
    return base, guion, rev, rep


def _con_cerebros(cliente, pres, base, inv, modo, tema, guion, rev, rep, aviso):
    """Los dos auditores de contenido leen el guion; si no lo aprueban se corrige una vez, sin perder lo que ya estaba bien."""
    if not pres.puede_reparar():  # si ya no se puede corregir, no se paga por la opinión
        return guion, rev, rep
    from . import cerebros, humano
    aviso("Los dos auditores leen el guion")
    juicio = base["cerebros"] = cerebros.auditar(
        guion, cliente, lambda c, s, t, n: _pedir(c, pres, s, t, n, "auditar contenido")[0], "explicacion")
    voz = humano.huellas(guion)
    if voz:
        juicio["ordenes"], juicio["aprobado"] = juicio["ordenes"] + voz, False
    if juicio["aprobado"] or not pres.puede_reparar():
        return guion, rev, rep
    pedido = json.dumps({"guion": guion, "problemas": juicio["ordenes"], "palabras": rep.get("palabras"), "creencia": inv.get("creencia"),
                         "te_toca": inv.get("te_toca"), "hechos": [{"id": h["id"], "dato": h["dato"]} for h in inv["hechos"]]}, ensure_ascii=False)
    try:
        arreglo, _ = _pedir(cliente, pres, PROMPT_REPARAR, pedido, 3000, "mejorar contenido", reparacion=True)
        if arreglo.get("guion"):
            refs, ganchos = _referencias(tema)
            nuevo = revisor.revisar_guion(arreglo["guion"], modo, inv["hechos"], arreglo.get("revelacion") or rev,
                                          base.get("pregunta") or inv.get("pregunta"), refs, ganchos)
            if len(nuevo[2]["duros"]) <= len(rep["duros"]) and not nuevo[2].get("bloqueante"):
                return nuevo
    except (ValueError, RuntimeError) as err:
        print("No se pudo mejorar el contenido:", err)
    return guion, rev, rep


# ================================ c. dirección ================================
_GEO = {"claves": None, "cargado": False}


def _claves_geo():
    """Las zonas que el motor sabe pintar (para validar sin abrir el motor). None si no se pueden leer."""
    if os.environ.get("STORY_VALIDAR_ZONAS", "1") == "0":
        return None
    if not _GEO["cargado"]:
        _GEO["cargado"] = True
        try:
            ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "datos", "geo.json.gz")
            with gzip.open(ruta, "rt", encoding="utf-8") as f:
                _GEO["claves"] = frozenset(json.load(f).keys())
        except Exception as err:
            print("No pude leer las zonas del mapa:", err)
    return _GEO["claves"]


def _dirigir(cliente, pres, sistema, pedido, modo, guion, max_tokens, aviso):
    dire, _ = _pedir(cliente, pres, sistema, pedido, max_tokens, "dirección")
    claves = _claves_geo() if modo == "mapas" else None
    escenas, terr, rep = revisor.revisar_escenas(dire.get("escenas"), guion, modo, dire.get("territorios"), claves)
    if rep["duros"] and pres.puede_reparar():
        aviso("Ajustando las escenas")
        nota = "\n\nTU DIRECCIÓN ANTERIOR TUVO ESTOS PROBLEMAS, corrígelos. " + "; ".join(rep["duros"] + rep["reparado"][:8])
        try:
            otra, _ = _pedir(cliente, pres, sistema, pedido + nota, max_tokens, "reparar dirección", reparacion=True)
            e2, t2, r2 = revisor.revisar_escenas(otra.get("escenas"), guion, modo, otra.get("territorios"), claves)
            if len(r2["duros"]) < len(rep["duros"]) or len(e2) > len(escenas):
                dire, escenas, terr, rep = otra, e2, t2, r2
        except (ValueError, RuntimeError) as err:
            print("Reparación de la dirección falló:", err)
    if len(escenas) < ESCENAS_MIN.get(modo, 4):
        raise ValueError("El director no armó suficientes escenas. Intenta de nuevo.")
    return dire, escenas, terr, rep


# ================================ entradas públicas ================================
def escribir(tema, api_key=None, estilo_texto="", modo="mapas"):
    """Guion de mapas con el Método Eslabón. Las reparaciones van por dentro y tienen tope; ya no hay reintento completo."""
    return _escribir(tema, api_key, estilo_texto, modo)


def _escribir(tema, api_key=None, estilo_texto="", modo="mapas", busquedas=None, aviso=lambda *a: None):
    cliente = _cliente(api_key)
    pres = _presupuesto(tema)
    inv = investigar(tema, "mapas", cliente, pres, busquedas)
    base, guion, rev, rep_g = _guion(cliente, pres, tema, inv, estilo_texto, "mapas", aviso)
    pedido = (f"GUION FINAL\n{guion}\n\nHECHOS\n{_resumen_hechos(inv)}\n\n"
              "Recuerda que cada desde copia palabras exactas de este guion, en orden.")
    dire, escenas, terr, rep_e = _dirigir(cliente, pres, PROMPT_DIRECCION_MAPAS, pedido, "mapas", guion,
                                          int(os.environ.get("STORY_TOKENS", "12000")), aviso)
    metodo = {k: base.get(k) or inv.get(k) for k in ("pregunta", "mecanismo", "eslabones", "respuesta")}
    spec = {
        "titulo": base.get("titulo") or tema, "descripcion": base.get("descripcion", ""), "fuentes": _fuentes(base, inv),
        "guion": guion, "revelacion": rev, "latitud_media": dire.get("latitud_media", 30), "escenas": escenas,
        "formato": "vertical", "modo": modo or "mapas",
        "metodo": {k: v for k, v in metodo.items() if v}, "hechos": inv["hechos"], "esqueleto": _esqueleto(base, inv, guion),
        "auditoria": _auditoria(rep_g, rep_e, inv), "revision": {"guion": rep_g, "escenas": rep_e},
        "llamadas": len(pres.llamadas),
    }
    if terr:
        spec["territorios"] = terr
    _cerrar_presupuesto(tema)
    return spec


def escribir_curiosidad(tema, api_key=None, estilo_texto="", aviso=lambda *a: None):
    """Curiosidad en 3D con el Método Eslabón: investigación, guion, revisión en código y dirección 3D con modelos reales."""
    cliente = _cliente(api_key)
    pres = _presupuesto(tema)
    inv = investigar(tema, "curiosidades", cliente, pres)
    base, guion, rev, rep_g = _guion(cliente, pres, tema, inv, estilo_texto, "curiosidades", aviso)
    aviso("Dirigiendo las escenas 3D")
    esq = _esqueleto(base, inv, guion)
    try:
        from . import catalogo
        cats = catalogo.categorias_para(base.get("objetos") or [], guion)
    except Exception:
        cats = []
    lista = ("CATEGORÍAS DISPONIBLES PARA \"catalogo\": " + ", ".join(cats)) if cats else \
        "El catálogo de modelos todavía se está preparando: no uses \"catalogo\", arma los objetos con formas simples bien proporcionadas."
    pedido = f"{lista}\n\nESQUELETO\n{json.dumps(esq, ensure_ascii=False)}\n\nGUION FINAL\n{guion}"
    _, escenas, _, rep_e = _dirigir(cliente, pres, PASO_DIRECCION, pedido, "curiosidades", guion, 16000, aviso)
    spec = dict(base, guion=guion, revelacion=rev, escenas=escenas, formato="vertical", modo="curiosidades", latitud_media=30,
                fuentes=_fuentes(base, inv), hechos=inv["hechos"], esqueleto=esq,
                metodo={k: v for k, v in (("pregunta", inv.get("pregunta")), ("mecanismo", inv.get("mecanismo"))) if v},
                auditoria=_auditoria(rep_g, rep_e, inv), revision={"guion": rep_g, "escenas": rep_e}, llamadas=len(pres.llamadas))
    spec.pop("trazas", None)
    _cerrar_presupuesto(tema)
    return spec


def esqueleto(tema, api_key=None):
    """Para /esqueleto: investigación, escaleta y guion revisado, sin escenas ni video. Trae su propia auditoría."""
    cliente = _cliente(api_key)
    pres = _presupuesto(tema)
    modo = "mapas"
    try:
        from .fabrica import modo_de
        modo = "curiosidades" if modo_de(tema) == "curiosidades" else "mapas"
    except Exception:
        pass
    inv = investigar(tema, modo, cliente, pres)
    base, guion, rev, rep = _guion(cliente, pres, tema, inv, "", modo, lambda *a: None)
    _cerrar_presupuesto(tema)
    return dict(base, guion=guion, revelacion=rev, esqueleto=_esqueleto(base, inv, guion), hechos=inv["hechos"],
                fuentes=_fuentes(base, inv), auditoria=_auditoria(rep, None, inv), llamadas=len(pres.llamadas))


def auditar_texto(texto, api_key=None):
    """Para /auditar: el revisor en código primero (gratis) y una llamada que diagnostica y reescribe."""
    refs, ganchos = _referencias("")
    limpio, _, rep = revisor.revisar_guion(texto, "mapas", None, None, None, refs, ganchos)
    cliente = _cliente(api_key)
    pedido = json.dumps({"guion": texto, "revisor_automatico": rep["duros"] + rep["avisos"]}, ensure_ascii=False)
    aud = _llamar(cliente, PASO_AUDITORIA, pedido, 3000)
    problemas = list(dict.fromkeys([str(p) for p in (aud.get("problemas") or [])] + rep["duros"] + rep["avisos"]))
    nuevo = revisor.limpiar(aud.get("guion") or limpio)
    return dict(aud, guion=nuevo, problemas=problemas[:10], calificacion=aud.get("calificacion") or revisor.calificar(rep))
