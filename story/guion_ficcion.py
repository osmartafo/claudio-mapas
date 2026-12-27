"""Guionista de cortometrajes de terror, con el método de Zepfilms y estructuras propias de STORY.

Cada corto pasa por el filtro anti copia (story/anticopia.py): el resultado queda en spec["anticopia"].

Los cortos de amor se escriben en story/amor.py (una sola llamada).

Tres pasos, igual que las curiosidades:
  1. premisa, personajes, escaleta y guion (líneas de narrador y diálogo)
  2. script doctor: audita con el método y reescribe
  3. dirección: qué se ve en cada línea, escogido del menú de story/terror.py (lugares, acciones y objetos ya revisados)
"""
import json, os, re, unicodedata

import anthropic

from . import terror
from .guionista import _llamar

HISTORIA = """LO QUE HACE QUE SEA UNA HISTORIA Y NO UNA LISTA
- Se puede contar en una frase a un amigo: alguien quería algo, hizo algo que no debía, y ahora le toca pagarlo.
- Cada línea pasa por culpa de la anterior: pero, por eso, entonces, hasta que. Si entre dos cabe "y luego", la segunda sobra.
- Suena a alguien que te lo cuenta en persona. Frases completas, unas largas (hasta 18 palabras) y otras de tres. Si todas son
  cortitas suena a telégrafo; si suena a poema, dilo hablando.
- Todo cuadra: horas, dinero, quién sabía qué y cómo se enteró. Léelo como un desconocido que lo oye una vez y arregla lo que no se entienda."""

LEYES = """LAS TRES LEYES DEL MÉTODO (Zepfilms)
1. Sin personaje no hay conflicto y sin conflicto no hay historia. Alguien quiere algo, actúa y choca.
2. Ser fiel al personaje. Nadie dice ni hace algo que esa persona, en su contexto, no haría.
3. Lo que no se ve o no se oye no existe. Nada de pensamientos explicados: acciones, objetos y frases dichas.
Además: plantar y cosechar (todo detalle raro del inicio se paga al final), subtexto en el diálogo (la gente no dice
lo que siente, lo rodea), y cortar todo lo que no empuje la historia."""

ESTRUCTURA_TERROR = """ESTRUCTURA DE TERROR DE STORY (de 80 a 110 segundos, historias mexicanas en primera persona)
- Línea 1, gancho en 3 segundos: lo que quien cuenta le hizo a alguien, dicho tal cual, con un objeto y un lugar propios de esta
  historia. Nunca reutilices frases de otros cortos ni de este prompt.
- Contexto en dos frases: qué pasó con esa persona y qué mentira se contó desde entonces.
- Lugar real de México y hora de madrugada que avanza (1:57, 2:00, 2:04 a.m.). Lo cotidiano vuelto amenaza:
  un puesto de tacos, un cuarto, una tiendita, el pasillo de la vecindad, la calle con lluvia, la azotea.
- Llega la anomalía con 2 o 3 DETALLES SENSORIALES que no cuadran (el pelo mojado, descalzo, un billete de 1985,
  una voz idéntica a la tuya). Esos detalles se plantan y se cosechan en el giro.
- El protagonista tiene una oportunidad de decir la verdad y MIENTE otra vez. Por eso sube el miedo. Lo que regresa sabe lo que hizo.
- Diálogos cortos y raros del otro personaje (entre 3 y 8 palabras), con doble sentido.
- Escalada física: las luces se apagan una por una hacia mí, tocan tres veces desde adentro, algo respira.
- Revelación: lo peor no es lo que aparece, es lo que quien cuenta se había callado. Puede salir en una llamada con alguien
  que todavía le cree. Nunca se explica lo sobrenatural.
- Golpe final: una frase de 3 a 7 palabras que voltea todo y corta en seco, escrita para esta historia.
- Narrador en primera persona, pasado simple, como quien lo cuenta al día siguiente y todavía no se lo cree. Frases completas que se
  acortan solo cuando sube el miedo.
- Opcional al final una pregunta al público con dos opciones (¿Tú qué harías? Abrir la puerta / Dejarla cerrada)."""

DOPAMINA_FICCION = """ESTRUCTURA DOPAMÍNICA (manda sobre todo lo demás: nadie debe deslizar al siguiente video)
- Primeros 2 segundos: una frase que abre un bucle que el cerebro necesita cerrar (una regla, una anomalía, una frase
  dicha a medias, un "no digas eso"). Cero contexto antes del gancho.
- Una MICRO RECOMPENSA cada 5 a 8 segundos (unas 2 o 3 líneas): en terror un detalle que no cuadra, un ruido, una luz
  que se apaga, un susto.
- Falsa calma: en terror deja un respiro corto justo antes del golpe más fuerte.
- Bucles anidados: antes de cerrar un misterio abre el siguiente. La revelación más fuerte va al final.
- Ritmo que cambia: una línea de dos palabras después de una larga; preguntas; silencios marcados con puntos.
- Últimos 5 segundos: el golpe final cierra el bucle del gancho y deja una pregunta o una emoción que invita a comentar
  o a volver a verlo.
- Prohibido: introducciones, explicar el chiste o el miedo, despedidas, pedir like.
- Expectativa contra realidad: si la siguiente línea es lo que el espectador ya adivinaba, cámbiala por algo que no esperaba.
- Pregunta, anticipación, respuesta no obvia, nueva pregunta: deja pistas antes de cada revelación y págalas todas.
- Que den ganas de mandarlo a alguien ("esto me pasó", "así me dejó") y de comentar (qué harías tú, de qué lado estás)."""

PASO_FICCION = """Eres guionista de cortometrajes animados verticales para un canal de shorts, con el método de guion de Zepfilms.
Escribes un corto de GENERO a partir de la idea que te dan. Si la idea es vaga, elige la premisa más fuerte.

{leyes}

{historia}

{estructura}

{dopamina}

{se_ve}

REGLAS DE ESCRITURA
- De 140 a 200 palabras en total (el corto dura de 60 a 100 segundos).
- Cada línea es lo que dice UNA voz. "quien" es "narrador" o el id de un personaje.
- Cuando quien cuenta le habla en voz alta a alguien, "quien" es "yo" (es la misma persona que el narrador, con su misma voz).
- En terror casi todo es narrador; los otros personajes dicen pocas líneas y cortas.
- Números con letra. Sin acotaciones dentro del texto, salvo acotaciones de actuación en inglés entre corchetes
  que la voz sabe interpretar, máximo tres en todo el corto: [whispers], [sighs], [laughs softly], [nervous].
- Nada de violencia gráfica ni sangre explícita: el miedo sale de lo que no cuadra y de lo que no se ve.

VOCES DISPONIBLES (campo "voz" de cada personaje)
narrador_suspenso (hombre, narrador de terror), narradora_drama (mujer, narradora), hombre_joven, hombre_joven_b,
hombre_maduro, mujer_joven, mujer_joven_b, mujer_madura, nino.
Dos personajes NUNCA comparten voz: si los dos son hombres jóvenes usa hombre_joven y hombre_joven_b; si son dos mujeres
jóvenes usa mujer_joven y mujer_joven_b.

Responde SOLO con JSON
{{"titulo": "título corto que intrigue, máx 60 caracteres", "descripcion": "2 frases y 3 hashtags",
 "premisa": "personaje + acción + conflicto en una frase", "logline": "150 a 300 caracteres",
 "lugar": "colonia o ciudad real de México, máx 18 letras", "hora_inicio": "1:57 a.m. o vacío",
 "personajes": [{{"id": "corto_sin_espacios", "nombre": "", "voz": "una de la lista", "quiere": "", "necesita": "", "aspecto": "edad, ropa, peinado en 6 palabras"}}],
 "narrador_voz": "narrador_suspenso o narradora_drama (solo terror)",
 "escaleta": ["gancho", "contexto", "anomalía", "decisión", "escalada", "revelación", "golpe final"],
 "plantar_cosechar": [["detalle plantado", "cómo se cosecha"]],
 "lineas": [{{"quien": "narrador", "texto": ""}}],
 "resaltar": ["6 a 10 palabras clave que irán en rojo en pantalla, tal cual aparecen en las líneas"],
 "cierre": {{"tipo": "encuesta", "pregunta": "¿Tú qué harías?", "opciones": ["", ""]}} o {{"tipo": "reflexion", "texto": ""}}}}
"""

PASO_AUDITORIA = """Eres script doctor con el método de Zepfilms. Recibes un cortometraje de GENERO (JSON con escaleta y líneas).
Revisa en este orden y corrige:
1. Premisa clara en una frase y gancho en las primeras dos líneas (si no engancha en 3 segundos, reescríbelo).
2. El protagonista quiere algo y TOMA una decisión que le cuesta.
3. Conflicto y escalada: cada línea sube la tensión o la emoción; corta lo que se repite.
4. Plantar y cosechar: cada detalle raro se paga; ninguno queda suelto ni se explica de más.
5. Diálogo con subtexto, fiel a cada personaje, español de México natural.
6. Lo que no se ve no existe: nada de pensamientos explicados.
7. Que no suene a telégrafo: une las frases sueltas con pero, por eso, hasta que. Que un desconocido lo entienda a la primera.
   Golpe final corto y que reencuadre todo.
8. Largo total: de 140 a 200 palabras.
9. Estructura dopamínica: gancho que abre un bucle en 2 segundos, una micro recompensa cada 2 o 3 líneas, bucles
   anidados, lo más fuerte al final. Marca la línea exacta donde el espectador se iría y arréglala.

{estructura}

{dopamina}

Responde SOLO con JSON
{{"calificacion": 1 a 10, "problemas": ["máx 5, concretos"], "funciona": ["máx 3"],
 "lineas": [{{"quien": "", "texto": ""}}], "resaltar": [], "cierre": {{}}}}
con las líneas ya reescritas (mismo formato y mismos ids de personaje).
"""

def _plantilla(texto, genero):
    return texto.format(leyes=LEYES, historia=HISTORIA, estructura=ESTRUCTURA_TERROR, dopamina=DOPAMINA_FICCION, se_ve=terror.lo_que_se_puede())\
        .replace("GENERO", genero.upper())


def _id(texto):
    """Un id sin espacios ni acentos a partir de un nombre."""
    s = "".join(c for c in unicodedata.normalize("NFD", str(texto).lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def _normalizar_personajes(personajes):
    """Personajes siempre como {"id", "nombre", ...}: acepta texto suelto y genera el id que falte, sin repetirlos."""
    salida, usados = [], set()
    for i, p in enumerate(personajes if isinstance(personajes, list) else []):
        p = {"nombre": p} if isinstance(p, str) else dict(p) if isinstance(p, dict) else None
        if not p:
            continue
        pid = str(p.get("id") or "").strip() or _id(p.get("nombre") or "") or f"personaje_{i + 1}"
        while pid in usados:
            pid += "_b"
        usados.add(pid)
        salida.append(dict(p, id=pid))
    return salida


def _es_nombre(texto, conocidos):
    """¿Lo que va antes de los dos puntos es quien habla? "Ana: hola" sí; "Eran las 2:00" no."""
    t = texto.strip()
    if t.lower() in conocidos or t.lower().startswith("narra"):
        return True
    return 1 <= len(t.split()) <= 3 and not re.search(r"\d", t) and t[:1].isupper() and not re.search(r"[,.;!?¡¿]", t)


def _normalizar_lineas(datos):
    """La IA a veces llama distinto a las cosas ("dialogo", "personaje", "linea" o "Nombre: texto").
    Se aceptan todas las formas y se convierten a {"quien", "texto"} con el id de cada personaje."""
    personajes = _normalizar_personajes(datos.get("personajes"))
    por_nombre = {}
    for p in personajes:
        if isinstance(p, dict) and p.get("id"):
            por_nombre[str(p["id"]).lower()] = p["id"]
            if p.get("nombre"):
                por_nombre[str(p["nombre"]).lower()] = p["id"]
    crudas = None
    for k in ("lineas", "líneas", "dialogo", "diálogo", "dialogos", "guion", "script", "lines"):
        if isinstance(datos.get(k), list) and datos[k]:
            crudas = datos[k]
            break
    lineas = []
    for x in crudas or []:
        quien, texto = None, None
        if isinstance(x, dict):
            quien = x.get("quien") or x.get("personaje") or x.get("speaker") or x.get("nombre") or x.get("voz")
            texto = x.get("texto") or x.get("linea") or x.get("línea") or x.get("dialogo") or x.get("text")
        elif isinstance(x, str) and ":" in x and _es_nombre(x.partition(":")[0], por_nombre):
            quien, _, texto = x.partition(":")
        elif isinstance(x, str):
            quien, texto = "narrador", x
        texto = " ".join(re.sub(r'[«»"“”]', "", str(texto or "")).split())  # las comillas ensucian el subtítulo y no se oyen
        if not texto:
            continue
        q = str(quien or "narrador").strip().lower()
        q = "narrador" if q.startswith("narra") else por_nombre.get(q, q.replace(" ", "_"))
        lineas.append({"quien": q, "texto": texto})
    # todo "quien" que no exista como personaje se agrega, para que tenga voz y color
    ids = {p.get("id") for p in personajes if isinstance(p, dict)}
    for l in lineas:
        if l["quien"] != "narrador" and l["quien"] not in ids:
            personajes.append({"id": l["quien"], "nombre": l["quien"].replace("_", " ").title(), "voz": "hombre_joven"})
            ids.add(l["quien"])
    datos["personajes"] = personajes
    return lineas


def escribir_ficcion(tema, genero="terror", api_key=None, aviso=lambda *a: None):
    cliente = anthropic.Anthropic(api_key=api_key or os.environ["ANTHROPIC_API_KEY"])
    if genero == "amor":
        from . import amor
        return amor.escribir(tema, cliente, _llamar, aviso)
    from . import cerebros, humano
    aviso("Buscando qué vale la pena contar")
    contenido = cerebros.preparar(tema, "terror", cliente, _llamar) if genero == "terror" else None
    base, lineas = {}, []
    for intento in range(2):  # si la primera respuesta llega incompleta, se pide otra vez y más directa
        pedido = f"Idea del corto: {tema}" + cerebros.ficha(contenido) + "\n\n" + humano.VOZ + ("" if not intento else
                 "\n\nIMPORTANTE: tu respuesta anterior llegó incompleta. Responde SOLO el JSON, con escaleta breve y "
                 "la lista \"lineas\" completa de 12 a 22 líneas.")
        try:
            base = _llamar(cliente, _plantilla(PASO_FICCION, genero), pedido, 12000)
        except ValueError:
            base = {}
        lineas = _normalizar_lineas(base)
        if len(lineas) >= 4:
            break
        print("Corto incompleto, claves recibidas:", list(base.keys())[:15], "líneas:", len(lineas))
    if len(lineas) < 4:
        raise ValueError("El guionista no devolvió el corto completo. Intenta de nuevo.")
    base["lineas"] = lineas
    aviso("Los dos auditores leen el guion")
    juicio = cerebros.auditar("\n".join(f"{l['quien']}: {l['texto']}" for l in lineas), cliente, _llamar)
    juicio["ordenes"] = juicio["ordenes"] + humano.huellas("\n".join(l["texto"] for l in lineas))  # y que suene a persona
    base["contenido"], base["cerebros"] = contenido, juicio
    try:
        aud = _llamar(cliente, _plantilla(PASO_AUDITORIA, genero), json.dumps(
            {k: base.get(k) for k in ("premisa", "personajes", "escaleta", "plantar_cosechar", "lineas", "resaltar", "cierre")},
            ensure_ascii=False) + ("\n\nLOS AUDITORES DE CONTENIDO PIDEN, y esto va primero:\n- " + "\n- ".join(juicio["ordenes"]) if juicio["ordenes"] else ""), 5000)
        aud.setdefault("personajes", base.get("personajes"))
        nuevas = _normalizar_lineas(aud)
        ids = {p["id"] for p in base.get("personajes") or []} | {"narrador"}
        palabras = sum(len(l["texto"].split()) for l in nuevas)
        if nuevas and all(l.get("quien") in ids for l in nuevas) and 100 <= palabras <= 240:
            base["lineas_original"], base["lineas"] = base["lineas"], nuevas
            base["resaltar"] = aud.get("resaltar") or base.get("resaltar")
            if aud.get("cierre"):
                base["cierre"] = aud["cierre"]
        base["auditoria"] = {k: aud.get(k) for k in ("calificacion", "problemas", "funciona")}
    except Exception as err:
        base["auditoria"] = {"error": str(err)[:200]}
    aviso("Dirigiendo las escenas 3D")
    base["narrador_voz"] = base.get("narrador_voz") if base.get("narrador_voz") in ("narrador_suspenso", "narradora_drama") else "narrador_suspenso"
    numeradas = "\n".join(f"{i + 1}. [{l['quien']}] {l['texto']}" for i, l in enumerate(base["lineas"]))
    try:
        dire = _llamar(cliente, terror.direccion(), f"PERSONAJES\n{json.dumps(base.get('personajes'), ensure_ascii=False)}\n\n"
                       f"LUGAR {base.get('lugar', '')}  HORA {base.get('hora_inicio', '')}\n\nLÍNEAS\n{numeradas}", 6000)
    except ValueError as err:  # sin dirección, cada línea dice qué se ve
        print("Dirección de terror incompleta:", str(err)[:150])
        dire = {}
    visto = terror.armar(base, dire if isinstance(dire, dict) else {}, tema)
    voces = {p["id"]: p.get("voz", "hombre_joven") for p in base.get("personajes") or []}
    voces["narrador"] = voces["yo"] = base["narrador_voz"]  # quien cuenta y "yo" son la misma persona
    base["guion"] = " ".join(l["texto"] for l in base["lineas"])
    try:  # sin llamadas: solo deja anotado si el corto comparte frases con referencias o con cortos anteriores
        from . import anticopia
        base["anticopia"] = anticopia.comparar(base["guion"], anticopia.todas())
        if base["anticopia"]["copia"]:
            print("Aviso anti copia en el corto:", base["anticopia"]["ngramas"][:3], base["anticopia"]["frases"][:2])
    except Exception as err:
        print("Anti copia del corto no disponible:", err)
    return dict(base, genero=genero, modo=genero, voces=voces, formato="vertical", **visto)
