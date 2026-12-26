"""Pruebas del guionista con el Método Eslabón. Sin red, sin API y sin paquetes extra.

    python3 -m unittest pruebas.test_guionista -v

Si anthropic o json_repair no están instalados se usan módulos falsos. La IA se simula con respuestas guardadas,
buenas y malas, y se cuenta cada llamada para comprobar que nunca pase el tope.
"""
import json
import os
import shutil
import sys
import tempfile
import types
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

# ---------------- módulos falsos si faltan ----------------
try:
    import anthropic  # noqa: F401
except ImportError:
    falso = types.ModuleType("anthropic")

    class BadRequestError(Exception):
        pass

    class _Flujo:
        def __init__(self, respuesta):
            self.respuesta = respuesta

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get_final_message(self):
            return self.respuesta

    class _Mensajes:
        def __init__(self, dueno):
            self.dueno = dueno

        def stream(self, **params):
            self.dueno.pedidos.append(params)
            return _Flujo(self.dueno.respuestas.pop(0))

    class Anthropic:
        respuestas_globales = []

        def __init__(self, api_key=None, **k):
            self.api_key = api_key
            self.pedidos = []
            self.respuestas = Anthropic.respuestas_globales
            self.messages = _Mensajes(self)

    falso.Anthropic = Anthropic
    falso.BadRequestError = BadRequestError
    sys.modules["anthropic"] = falso

try:
    import json_repair  # noqa: F401
except ImportError:
    falso_jr = types.ModuleType("json_repair")
    falso_jr.repair_json = lambda s: s  # sin reparar: así se prueba de verdad el camino del JSON roto
    sys.modules["json_repair"] = falso_jr

TMP = tempfile.mkdtemp(prefix="prueba_guionista_")
os.environ["STORY_SALIDA"] = os.path.join(TMP, "videos")
os.environ["STORY_REFERENCIAS"] = os.path.join(TMP, "referencias")
os.environ["STORY_HECHOS"] = os.path.join(TMP, "hechos.json")
os.environ["STORY_VALIDAR_ZONAS"] = "0"
os.environ.setdefault("ANTHROPIC_API_KEY", "prueba")

from story import anticopia, cerebros, cifras, guionista, revisor  # noqa: E402

# ---------------- datos de prueba ----------------
GUION_MAPA = ("Guatemala reclama más de la mitad del país de al lado. Doce mil doscientos setenta y dos kilómetros cuadrados de Belice. "
              "¿De dónde sale ese reclamo? De un camino que nunca existió. En mil ochocientos cincuenta y nueve, Guatemala y Gran "
              "Bretaña firmaron un tratado. Guatemala reconocía los límites de la colonia británica. Y el artículo siete pedía abrir "
              "un camino de Guatemala a la costa del Atlántico. Ese camino nunca se hizo. Ambos gobiernos discutieron quién debía "
              "pagarlo. En mil novecientos treinta y nueve, Guatemala sostuvo que el tratado había caducado. En mil novecientos "
              "cuarenta y cinco, su Constitución declaró a Belice parte de Guatemala. Belice nació independiente en mil novecientos "
              "ochenta y uno. En dos mil diecinueve, el pleito llegó a la Corte Internacional de Justicia. Para Guatemala, un "
              "tratado cambió territorio por un camino. Como el camino nunca llegó, Guatemala sigue pidiendo medio país de al lado.")

HECHOS_MAPA = [
    {"id": "h1", "dato": "Guatemala reclama 12,272 km2, cerca de 53% de Belice, del río Sibún al Sarstún",
     "fuente": "https://en.wikipedia.org/wiki/Guatemalan_claim_to_Belizean_territory", "cita": "12,272 km2"},
    {"id": "h2", "dato": "En 1859 el tratado Wyke-Aycinena fijó los límites y Guatemala reconoció la soberanía británica",
     "fuente": "https://en.wikipedia.org/wiki/Guatemalan_claim_to_Belizean_territory", "cita": "1859"},
    {"id": "h3", "dato": "El artículo 7 pedía un camino de Guatemala a la costa del Atlántico, nunca se construyó",
     "fuente": "https://www.belizereferendum.gov.bz/dispute/about", "cita": "best efforts"},
    {"id": "h4", "dato": "En 1939 la cancillería de Guatemala sostuvo que el tratado había caducado; la Constitución de 1945 declaró a Belice parte de Guatemala",
     "fuente": "https://en.wikipedia.org/wiki/Guatemalan_claim_to_Belizean_territory", "cita": "1939"},
    {"id": "h5", "dato": "Belice se independizó en 1981; la Corte Internacional de Justicia recibió el caso en 2019",
     "fuente": "https://icj-cij.org/case/177", "cita": "2019"},
]

INVESTIGACION_MAPA = {"pregunta": "¿Por qué Guatemala reclama Belice?", "mecanismo": "un tratado cambió territorio por un camino que nunca se hizo",
                      "eslabon_escondido": "h3", "hechos": HECHOS_MAPA, "descartados": ["la guerra de castas"]}

GUION_MAPA_JSON = {"titulo": "El camino que nunca se hizo", "descripcion": "Belice y Guatemala. #historia #mapas #belice",
                   "pregunta": "¿De dónde sale ese reclamo?", "mecanismo": "tratado a cambio de un camino",
                   "eslabones": [{"texto": "el tratado", "hecho": "h2"}, {"texto": "el camino", "hecho": "h3"}],
                   "respuesta": "Para Guatemala, un tratado cambió territorio por un camino", "guion": GUION_MAPA, "revelacion": "cambió territorio por",
                   "trazas": [{"frase": "Doce mil", "hechos": ["h1"]}, {"frase": "artículo siete", "hechos": ["h3"]}]}

TERRITORIO = {"reclamo": [[-88.93, 17.0], [-88.3, 17.0], [-88.2, 16.5], [-88.9, 15.9], [-89.2, 15.9], [-89.15, 17.0]]}


def escenas_mapa():
    return [
        {"camara": [-88.5, 17.0, 8], "titulo": "Medio país en disputa", "zonas": [{"zona": "pais:GTM", "estilo": "oro"}, {"zona": "pais:BLZ", "estilo": "rojo"}]},
        {"desde": "Doce mil doscientos", "camara": [-88.7, 16.6, 4], "cifra": "12,272 km²", "zonas": [{"zona": "territorio:reclamo", "estilo": "rojo"}]},
        {"desde": "De dónde sale", "broll": {"motivo": "brujula"}, "titulo": "¿De dónde sale?"},
        {"desde": "De un camino", "camara": [-89.5, 15.5, 6], "titulo": "Un camino"},
        {"desde": "En mil ochocientos", "camara": [-60, 30, 55], "año": "1859"},
        {"desde": "Guatemala y Gran", "broll": {"motivo": "tratado"}, "titulo": "El tratado"},
        {"desde": "Guatemala reconocía los", "camara": [-88.6, 17.2, 5], "zonas": [{"zona": "pais:BLZ", "estilo": "contorno"}]},
        {"desde": "el artículo siete", "camara": [-89.6, 15.2, 5], "flechas": [{"puntos": [[-90.51, 14.63], [-88.6, 15.73]], "desde": "un camino de"}]},
        {"desde": "Ese camino nunca", "broll": {"motivo": "reloj"}, "titulo": "Nunca se hizo"},
        {"desde": "Ambos gobiernos discutieron", "camara": [-89.0, 16.0, 12], "cifra": "¿Quién paga?"},
        {"desde": "En mil novecientos treinta", "año": "1939", "broll": {"motivo": "libro"}},
        {"desde": "En mil novecientos cuarenta", "año": "1945", "camara": [-89.5, 16.0, 9], "zonas": [{"zona": "pais:GTM", "estilo": "oro"}]},
        {"desde": "Belice nació independiente", "año": "1981", "broll": {"motivo": "bandera"}},
        {"desde": "En dos mil", "año": "2019", "camara": [4.3, 52.08, 6], "pines": [{"texto": "La Haya", "lugar": [4.3, 52.08]}]},
        {"desde": "Para Guatemala un", "broll": {"motivo": "tratado"}, "titulo": "Tierra por camino"},
        {"desde": "Como el camino", "camara": [-88.7, 16.8, 7], "zonas": [{"zona": "territorio:reclamo", "estilo": "rojo", "mantener": True}]},
    ]


GUION_CURIOSIDAD = ("Cortas una cebolla y te arden los ojos sin tocarla. Lo que te hace llorar viaja por el aire. Al cortarla rompes sus "
                    "células. Una enzima convierte sus compuestos de azufre en un ácido inestable. Ese ácido se reacomoda y se vuelve "
                    "un gas irritante. El gas toca la parte húmeda de tu ojo y forma un ácido. Tus nervios reaccionan y tus "
                    "lagrimales sueltan agua para lavarlo. Pero la pieza clave se descubrió hasta dos mil dos. Un equipo japonés de "
                    "House Foods encontró la enzima que fabrica el gas. Antes se creía que el gas aparecía solo. En dos mil trece, ese "
                    "hallazgo ganó un premio Ig Nobel de química. Se cree que la planta usa el gas para que no se la coman. Enfriarla "
                    "o usar un cuchillo bien afilado ayuda, porque sueltas menos gas. Tus lágrimas no son tristeza. Son la cebolla "
                    "defendiéndose.")

HECHOS_CURIOSIDAD = [
    {"id": "h1", "dato": "Imai y su equipo de House Foods publicaron en Nature en 2002 la enzima lachrymatory-factor synthase",
     "fuente": "https://www.nature.com/articles/419685a", "cita": "previously undiscovered enzyme"},
    {"id": "h2", "dato": "El gas syn-propanethial-S-oxide llega al ojo y estimula las glándulas lagrimales",
     "fuente": "https://www.loc.gov/everyday-mysteries/food-and-nutrition/item/why-does-chopping-an-onion-make-you-cry/", "cita": "lachrymal glands"},
    {"id": "h3", "dato": "El trabajo ganó el Ig Nobel de química en 2013",
     "fuente": "https://www.scientificamerican.com/blog/scicurious-brain/ignobels-2013-the-tearless-onion/", "cita": "Ig Nobel"},
]


def modelo(obj):
    return {"objetos": [{"id": obj, "catalogo": obj, "tamano": 0.2, "pos": [0, 0, 0]}],
            "camara": [{"t": 0, "pos": [1, 1, 1], "mira": [0, 0.1, 0]}, {"t": 1, "pos": [0.4, 0.3, 0.4], "mira": [0, 0.1, 0]}]}


def escenas_curiosidad():
    return [
        {"tipo": "3d", "modelo": modelo("onion")},
        {"desde": "Lo que te", "tipo": "3d", "modelo": modelo("eye")},
        {"desde": "Al cortarla rompes", "tipo": "3d", "modelo": modelo("knife")},
        {"desde": "Una enzima convierte", "tipo": "ilustracion", "motivo": "fuego", "titulo": "Azufre"},
        {"desde": "Ese ácido se", "tipo": "3d", "modelo": modelo("flask")},
        {"desde": "El gas toca", "tipo": "3d", "modelo": modelo("eye")},
        {"desde": "Tus nervios reaccionan", "tipo": "3d", "modelo": modelo("eye")},
        {"desde": "Pero la pieza", "tipo": "ilustracion", "motivo": "libro", "titulo": "Dos mil dos"},
        {"desde": "Un equipo japonés", "tipo": "3d", "modelo": modelo("microscope")},
        {"desde": "En dos mil", "tipo": "3d", "modelo": modelo("trophy")},
        {"desde": "Se cree que", "tipo": "3d", "modelo": modelo("onion")},
        {"desde": "Tus lágrimas no", "tipo": "3d", "modelo": modelo("onion")},
    ]


def escribir(ruta, texto):
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(texto)


# ---------------- la IA simulada ----------------
class Bloque:
    def __init__(self, tipo, **k):
        self.type = tipo
        for a, b in k.items():
            setattr(self, a, b)


class Respuesta:
    def __init__(self, texto, urls=(), stop="end_turn"):
        self.content = []
        if urls:
            self.content.append(Bloque("web_search_tool_result", content=[{"type": "web_search_result", "url": u} for u in urls]))
        self.content.append(Bloque("text", text=texto))
        self.stop_reason = stop


def r_json(d, urls=()):
    return Respuesta(json.dumps(d, ensure_ascii=False), urls)


URLS_MAPA = [h["fuente"] for h in HECHOS_MAPA]


class IAFalsa:
    """Responde según el paso (por el prompt de sistema) con colas de respuestas; cuenta todas las llamadas."""
    def __init__(self, **colas):
        self.colas = {k: list(v) for k, v in colas.items()}
        self.llamadas = []

    def paso(self, sistema, contenido):
        if sistema is guionista.PROMPT_INVESTIGACION:
            return "investigacion"
        if sistema in (guionista.PROMPT_GUION, guionista.PROMPT_GUION_CURIOSIDAD):
            return "guion"
        if sistema is guionista.PROMPT_REPARAR:
            return "reparar"
        if sistema in (guionista.PROMPT_DIRECCION_MAPAS, guionista.PASO_DIRECCION):
            return "direccion"
        if sistema is guionista.PASO_AUDITORIA:
            return "auditoria"
        if sistema.startswith("Eres dos auditores"):
            return "cerebros"
        return "otro"

    def __call__(self, cliente, sistema, contenido, max_tokens, buscar, busquedas):
        p = self.paso(sistema, contenido)
        self.llamadas.append(p)
        if p == "cerebros" and p not in self.colas:  # los auditores aprueban salvo que la prueba diga otra cosa
            texto = contenido.split("\n", 1)[1]
            return r_json({"pruebas": {k: texto[:60] for k in ("creias", "verdad", "te_toca")}, "notas": {k: 4 for k in cerebros.NOTAS}, "ordenes": []})
        cola = self.colas.get(p) or []
        if not cola:
            raise AssertionError(f"llamada inesperada al paso {p}")
        return cola.pop(0) if len(cola) > 1 else cola[0]


class Base(unittest.TestCase):
    def setUp(self):
        guionista.reiniciar()
        anticopia._CACHE.clear()
        for c in ("videos", "referencias"):
            shutil.rmtree(os.path.join(TMP, c), ignore_errors=True)
            os.makedirs(os.path.join(TMP, c))
        self._original = guionista._una_llamada

    def tearDown(self):
        guionista._una_llamada = self._original

    def usar(self, ia):
        guionista._una_llamada = ia
        return ia

    def revisar_spec_mapa(self, spec):
        """Lo que motor.Short necesita, con los tipos de siempre."""
        for k, tipo in (("titulo", str), ("descripcion", str), ("fuentes", list), ("guion", str), ("revelacion", str),
                        ("escenas", list), ("formato", str), ("modo", str)):
            self.assertIsInstance(spec[k], tipo, k)
        toks = [revisor._n(w) for w in spec["guion"].split() if revisor._n(w)]
        self.assertNotIn("desde", spec["escenas"][0])
        previo = 0
        for e in spec["escenas"][1:]:
            obj = [revisor._n(w) for w in e["desde"].split() if revisor._n(w)]
            i = revisor._buscar(toks, obj, previo)
            self.assertIsNotNone(i, e["desde"])
            self.assertGreater(i, previo, e["desde"])
            previo = i
        for a, b in zip(spec["escenas"], spec["escenas"][1:]):
            self.assertFalse(revisor._es_broll(a) and revisor._es_broll(b), "dos dibujos seguidos")
        self.assertTrue(revisor._es_mapa(spec["escenas"][0]))
        self.assertTrue(revisor._es_mapa(spec["escenas"][-1]))
        self.assertFalse(cifras.tiene_digitos(spec["guion"]))
        self.assertTrue(125 <= revisor.contar_palabras(spec["guion"]) <= 150)
        for e in spec["escenas"]:
            if e.get("titulo"):
                self.assertLessEqual(len(e["titulo"].split()), 5)
            if e.get("cifra"):
                self.assertLessEqual(len(e["cifra"].split()), 4)
            if e.get("camara"):
                lon, lat, ancho = e["camara"]
                self.assertTrue(-180 <= lon <= 180 and -85 <= lat <= 85 and 3 <= ancho <= 60)
            for z in e.get("zonas", []):
                self.assertRegex(z["zona"], revisor._ZONA)


# ---------------- pruebas ----------------
class TestCifras(unittest.TestCase):
    def test_numeros(self):
        self.assertEqual(cifras.numero_a_letras(1859), "mil ochocientos cincuenta y nueve")
        self.assertEqual(cifras.numero_a_letras(12272), "doce mil doscientos setenta y dos")
        self.assertEqual(cifras.numero_a_letras(21000), "veintiún mil")
        self.assertEqual(cifras.numero_a_letras(1_000_000), "un millón")

    def test_texto(self):
        t = cifras.cifras_a_letras("En 1859, 21 personas y 53% del país; siglo XIX y Felipe II")
        self.assertEqual(t, "En mil ochocientos cincuenta y nueve, veintiuna personas y cincuenta y tres por ciento del país; "
                            "siglo diecinueve y Felipe segundo")
        self.assertEqual(cifras.letras_a_numeros("en mil ochocientos cincuenta y nueve, quince millones y un mapa"), [1859, 15_000_000])


class TestRevisorGuion(Base):
    def test_cifra_con_numero_se_repara_en_codigo(self):
        g, _, rep = revisor.revisar_guion(GUION_MAPA.replace("mil ochocientos cincuenta y nueve", "1859"), "mapas")
        self.assertIn("mil ochocientos cincuenta y nueve", g)
        self.assertFalse(rep["duros"])

    def test_200_palabras_es_duro(self):
        largo = GUION_MAPA + " " + " ".join(["Y el camino siguió en papel."] * 9)
        _, _, rep = revisor.revisar_guion(largo, "mapas")
        self.assertTrue(any("palabras" in d for d in rep["duros"]))

    def test_muletillas(self):
        _, _, rep = revisor.revisar_guion("¿Sabías que " + GUION_MAPA, "mapas")
        self.assertTrue(any("muletillas" in d for d in rep["duros"]))

    def test_cifra_sin_fuente(self):
        _, _, rep = revisor.revisar_guion(GUION_MAPA.replace("mil novecientos ochenta y uno", "mil novecientos ochenta y dos"),
                                          "mapas", HECHOS_MAPA)
        self.assertIn(1982, rep.get("cifras_sin_fuente", []))


class TestAntiCopia(Base):
    REF = ("A cambio de reconocer la frontera, Guatemala reconocía los límites de la colonia británica y esperaba un camino "
           "hasta el mar que jamás llegó. Por eso el mapa sigue partido.")

    def test_copiado_y_original(self):
        refs = [{"nombre": "canal_x.txt", "texto": self.REF, "tipo": "externa"}]
        self.assertTrue(anticopia.comparar(GUION_MAPA, refs)["copia"])
        original = GUION_MAPA.replace("Guatemala reconocía los límites de la colonia británica.",
                                      "Así aceptó la frontera que Londres ya marcaba.")
        self.assertFalse(anticopia.comparar(original, refs)["copia"])

    def test_nombres_propios_no_cuentan(self):
        refs = [{"nombre": "otro", "texto": "Desde entonces la Corte Internacional de Justicia de La Haya revisa casos.", "tipo": "externa"}]
        self.assertFalse(anticopia.comparar(GUION_MAPA, refs)["copia"])

    def test_frase_parecida(self):
        refs = [{"nombre": "otro", "texto": "Ese camino jamás se hizo. Ambos gobiernos pelearon quién debía pagarlo.", "tipo": "externa"}]
        r = anticopia.comparar(GUION_MAPA, refs)
        self.assertTrue(r["copia"])

    def test_gancho_repetido_y_molde(self):
        previos = [{"nombre": "v1", "gancho": "Esa tapita en la cabeza de tu guitarra no está de adorno."}]
        self.assertIsNotNone(anticopia.gancho_repetido("Ese hoyito en la tapa de tu pluma no está de adorno.", previos))
        self.assertIsNone(anticopia.gancho_repetido("Cortas una cebolla y te arden los ojos sin tocarla.", previos))

    def test_lee_carpetas(self):
        escribir(os.path.join(TMP, "referencias", "canal.srt"), "1\n00:00:01,000 --> 00:00:02,000\n" + self.REF + "\n")
        carpeta = os.path.join(TMP, "videos", "20261201-1200-otro-tema")
        os.makedirs(carpeta)
        escribir(os.path.join(carpeta, "spec.json"), json.dumps({"guion": "Guatemala reclama más de la mitad del país vecino. Otra cosa."}))
        refs = anticopia.todas()
        self.assertEqual({r["tipo"] for r in refs}, {"externa", "propia"})
        self.assertEqual(anticopia.ganchos_propios()[0]["gancho"], "Guatemala reclama más de la mitad del país vecino.")
        self.assertEqual(anticopia.todas(excluir_slug="otro-tema")[0]["tipo"], "externa")


class TestRevisorEscenas(Base):
    def test_desde_inexistente_y_ajuste(self):
        esc = escenas_mapa()
        esc[3]["desde"] = "camino de tierra roja"     # no existe: se quita o se ajusta a la ventana parecida
        esc[6]["desde"] = "Guatemala reconoció los"   # casi igual: se ajusta
        salida, _, rep = revisor.revisar_escenas(esc, GUION_MAPA, "mapas", TERRITORIO)
        self.assertTrue(rep["reparado"])
        spec = {"titulo": "t", "descripcion": "", "fuentes": [], "guion": GUION_MAPA, "revelacion": "x", "escenas": salida,
                "formato": "vertical", "modo": "mapas"}
        self.revisar_spec_mapa(spec)

    def test_dos_broll_seguidos(self):
        esc = escenas_mapa()
        esc[9] = {"desde": "Ambos gobiernos discutieron", "broll": {"motivo": "dinero"}, "titulo": "¿Quién paga?"}  # sigue a otro broll
        esc[-1]["broll"] = {"motivo": "frontera"}  # la última no puede ser dibujo
        salida, _, rep = revisor.revisar_escenas(esc, GUION_MAPA, "mapas", TERRITORIO)
        for a, b in zip(salida, salida[1:]):
            self.assertFalse(revisor._es_broll(a) and revisor._es_broll(b))
        self.assertTrue(revisor._es_mapa(salida[-1]))

    def test_zonas_coordenadas_y_textos(self):
        esc = escenas_mapa()
        esc[0]["zonas"] = [{"zona": "pais:gtm", "estilo": "dorado"}, {"zona": "Guatemala"}, {"zona": "territorio:no_existe"}]
        esc[0]["titulo"] = "Un título larguísimo que no cabe en la pantalla"
        esc[1]["camara"] = [17.0, -88.7, 200]          # lat y lon volteadas y ancho fuera de rango
        esc[7]["pines"] = [{"texto": "Lejos", "lugar": [500, 20]}]
        salida, _, _ = revisor.revisar_escenas(esc, GUION_MAPA, "mapas", TERRITORIO)
        self.assertEqual(salida[0]["zonas"], [{"zona": "pais:GTM", "estilo": "crema"}])
        self.assertLessEqual(len(salida[0]["titulo"].split()), 5)
        self.assertEqual(salida[1]["camara"], [-88.7, 17.0, 60.0])
        self.assertNotIn("pines", salida[7])

    def test_zonas_contra_el_mapa(self):
        salida, _, _ = revisor.revisar_escenas([{"camara": [0, 0, 10], "zonas": [{"zona": "pais:XYZ"}, {"zona": "pais:BLZ"}]}],
                                               GUION_MAPA, "mapas", {}, claves_geo={"pais:BLZ"})
        self.assertEqual([z["zona"] for z in salida[0]["zonas"]], ["pais:BLZ"])


class TestMapas(Base):
    TEMA = "¿Por qué Guatemala reclama Belice?"

    def test_mejor_caso_cuatro_llamadas(self):
        ia = self.usar(IAFalsa(investigacion=[r_json(INVESTIGACION_MAPA, URLS_MAPA)], guion=[r_json(GUION_MAPA_JSON)],
                               direccion=[r_json({"latitud_media": 17, "territorios": TERRITORIO, "escenas": escenas_mapa()})]))
        spec = guionista.escribir(self.TEMA, estilo_texto="ESTILO prueba")
        self.assertEqual(ia.llamadas, ["investigacion", "guion", "cerebros", "direccion"])
        self.revisar_spec_mapa(spec)
        self.assertEqual(spec["llamadas"], 4)
        self.assertEqual(spec["territorios"], TERRITORIO)
        self.assertTrue(set(spec["fuentes"]) <= set(URLS_MAPA))
        self.assertIn("gancho", spec["esqueleto"])
        self.assertIn("calificacion", spec["auditoria"])

    def test_json_roto_se_repite_una_vez(self):
        roto = Respuesta('Aquí va: {"pregunta": "x", "hechos": [{"id": "h1", "dato": "a" ', stop="max_tokens")
        ia = self.usar(IAFalsa(investigacion=[roto, r_json(INVESTIGACION_MAPA, URLS_MAPA)], guion=[r_json(GUION_MAPA_JSON)],
                               direccion=[r_json({"territorios": TERRITORIO, "escenas": escenas_mapa()})]))
        spec = guionista.escribir(self.TEMA)
        self.assertEqual(ia.llamadas, ["investigacion", "investigacion", "guion", "cerebros", "direccion"])
        self.revisar_spec_mapa(spec)

    def test_fuente_que_la_busqueda_no_vio_se_rechaza(self):
        inv = dict(INVESTIGACION_MAPA, hechos=HECHOS_MAPA + [{"id": "h9", "dato": "dato inventado", "fuente": "https://inventado.com/x"}])
        self.usar(IAFalsa(investigacion=[r_json(inv, URLS_MAPA)]))
        datos = guionista.investigar(self.TEMA)
        self.assertNotIn("h9", [h["id"] for h in datos["hechos"]])
        self.assertTrue(all(h["verificado"] for h in datos["hechos"]))

    def test_200_palabras_pide_una_reparacion(self):
        largo = dict(GUION_MAPA_JSON, guion=GUION_MAPA + " " + " ".join(["Y el camino siguió en papel."] * 9))
        ia = self.usar(IAFalsa(investigacion=[r_json(INVESTIGACION_MAPA, URLS_MAPA)], guion=[r_json(largo)],
                               reparar=[r_json({"guion": GUION_MAPA, "revelacion": "cambió territorio por"})],
                               direccion=[r_json({"territorios": TERRITORIO, "escenas": escenas_mapa()})]))
        spec = guionista.escribir(self.TEMA)
        self.assertEqual(ia.llamadas, ["investigacion", "guion", "reparar", "cerebros", "direccion"])
        self.revisar_spec_mapa(spec)

    def test_desde_inexistente_se_repara_sin_llamada(self):
        esc = escenas_mapa()
        esc[4]["desde"] = "en el año de"
        ia = self.usar(IAFalsa(investigacion=[r_json(INVESTIGACION_MAPA, URLS_MAPA)], guion=[r_json(GUION_MAPA_JSON)],
                               direccion=[r_json({"territorios": TERRITORIO, "escenas": esc})]))
        spec = guionista.escribir(self.TEMA)
        self.assertEqual(len(ia.llamadas), 4)
        self.revisar_spec_mapa(spec)

    def test_escenas_sin_desde_o_con_numero_no_tumban_el_guion(self):  # error #8
        esc = escenas_mapa()
        esc[3].pop("desde", None)
        esc[4]["desde"] = 1859
        esc[5]["zonas"] = [{"zona": "BLZ", "desde": 7}, "no es dict"]
        ia = self.usar(IAFalsa(investigacion=[r_json(INVESTIGACION_MAPA, URLS_MAPA)], guion=[r_json(GUION_MAPA_JSON)],
                               direccion=[r_json({"territorios": TERRITORIO, "escenas": esc})]))
        spec = guionista.escribir(self.TEMA)
        self.assertEqual(len(ia.llamadas), 4)
        for e in spec["escenas"][1:]:
            self.assertIsInstance(e["desde"], str)
            self.assertTrue(e["desde"].strip())
        self.revisar_spec_mapa(spec)

    def test_cifra_con_numero_sin_llamada(self):
        con_numero = dict(GUION_MAPA_JSON, guion=GUION_MAPA.replace("mil ochocientos cincuenta y nueve", "1859"))
        ia = self.usar(IAFalsa(investigacion=[r_json(INVESTIGACION_MAPA, URLS_MAPA)], guion=[r_json(con_numero)],
                               direccion=[r_json({"territorios": TERRITORIO, "escenas": escenas_mapa()})]))
        spec = guionista.escribir(self.TEMA)
        self.assertEqual(len(ia.llamadas), 4)
        self.assertIn("mil ochocientos cincuenta y nueve", spec["guion"])

    def test_copia_y_gancho_repetido_se_reescriben(self):
        escribir(os.path.join(TMP, "referencias", "canal_x.txt"), TestAntiCopia.REF)
        carpeta = os.path.join(TMP, "videos", "20261201-1200-otro-tema")
        os.makedirs(carpeta)
        escribir(os.path.join(carpeta, "spec.json"),
                 json.dumps({"guion": "Guatemala reclama más de la mitad del país vecino. Nada más que decir aquí."}))
        nuevo = (GUION_MAPA.replace("Guatemala reclama más de la mitad del país de al lado.", "Medio Belice aparece en un reclamo de su vecino.")
                 .replace("Guatemala reconocía los límites de la colonia británica.", "Así aceptó la frontera que Londres ya marcaba."))
        ia = self.usar(IAFalsa(investigacion=[r_json(INVESTIGACION_MAPA, URLS_MAPA)], guion=[r_json(GUION_MAPA_JSON)],
                               reparar=[r_json({"guion": nuevo})],
                               direccion=[r_json({"territorios": TERRITORIO, "escenas": escenas_mapa()})]))
        spec = guionista.escribir(self.TEMA)
        self.assertEqual(ia.llamadas, ["investigacion", "guion", "reparar", "cerebros", "direccion"])
        self.assertTrue(spec["guion"].startswith("Medio Belice aparece"))

    def test_copia_que_no_se_corrige_se_rechaza(self):
        escribir(os.path.join(TMP, "referencias", "canal_x.txt"), TestAntiCopia.REF)
        ia = self.usar(IAFalsa(investigacion=[r_json(INVESTIGACION_MAPA, URLS_MAPA)], guion=[r_json(GUION_MAPA_JSON)],
                               reparar=[r_json({"guion": GUION_MAPA})]))
        with self.assertRaises(ValueError):
            guionista.escribir(self.TEMA)
        self.assertLessEqual(len(ia.llamadas), 4)
        self.assertEqual(ia.llamadas.count("reparar"), 2)

    def test_tope_de_llamadas_con_todo_mal(self):
        largo = dict(GUION_MAPA_JSON, guion=GUION_MAPA + " " + " ".join(["Y el camino siguió en papel."] * 9))
        basura = Respuesta("no tengo JSON")
        ia = self.usar(IAFalsa(investigacion=[r_json(INVESTIGACION_MAPA, URLS_MAPA)], guion=[r_json(largo)],
                               reparar=[basura], direccion=[r_json({"escenas": escenas_mapa()[:3]})]))
        with self.assertRaises(ValueError):
            guionista.escribir(self.TEMA)
        self.assertLessEqual(len(ia.llamadas), 5)
        self.assertLessEqual(len(ia.llamadas) - 3, guionista.MAX_REPARACIONES)

    def test_mapas_falla_y_curiosidad_comparte_tope(self):
        """Como en fabrica: si el de mapas falla se hace curiosidad del mismo tema, sin repetir la búsqueda ni pasar el tope."""
        ia = self.usar(IAFalsa(investigacion=[r_json(INVESTIGACION_MAPA, URLS_MAPA)], guion=[r_json(GUION_MAPA_JSON)],
                               direccion=[r_json({"escenas": escenas_mapa()[:2]})]))
        with self.assertRaises(ValueError):
            guionista.escribir(self.TEMA)
        antes = len(ia.llamadas)
        with self.assertRaises(ValueError):  # la dirección simulada sigue mal: tampoco sale la curiosidad
            guionista.escribir_curiosidad(self.TEMA)
        self.assertEqual(ia.llamadas.count("investigacion"), 1)
        self.assertLessEqual(len(ia.llamadas), 9)
        self.assertLessEqual(ia.llamadas.count("reparar") + ia.llamadas.count("direccion") - 2, guionista.MAX_REPARACIONES)
        self.assertGreater(len(ia.llamadas), antes)


class TestCuriosidades(Base):
    TEMA = "Por qué las cebollas te hacen llorar"

    def ia_buena(self, **cambios):
        colas = dict(investigacion=[r_json({"pregunta": "¿Por qué lloras?", "mecanismo": "enzima, gas, ojo", "hechos": HECHOS_CURIOSIDAD},
                                           [h["fuente"] for h in HECHOS_CURIOSIDAD])],
                     guion=[r_json({"titulo": "La cebolla se defiende", "descripcion": "x #ciencia #cocina #curiosidades",
                                    "esqueleto": {"premisa": "la cebolla fabrica un gas", "pasos": ["a", "b", "c"]},
                                    "guion": GUION_CURIOSIDAD, "revelacion": "la cebolla defendiéndose", "objetos": ["onion", "knife"]})],
                     direccion=[r_json({"escenas": escenas_curiosidad()})])
        colas.update(cambios)
        return self.usar(IAFalsa(**colas))

    def test_mejor_caso(self):
        ia = self.ia_buena()
        spec = guionista.escribir_curiosidad(self.TEMA)
        self.assertEqual(ia.llamadas, ["investigacion", "guion", "cerebros", "direccion"])
        self.assertEqual(spec["modo"], "curiosidades")
        self.assertEqual(spec["escenas"][0]["tipo"], "3d")
        self.assertNotIn("desde", spec["escenas"][0])
        for k in ("premisa", "gancho", "pasos", "cierre"):
            self.assertIn(k, spec["esqueleto"])
        self.assertTrue(spec["fuentes"])

    def test_los_auditores_piden_mejor_contenido(self):
        nuevo = GUION_CURIOSIDAD.replace("Ese ácido", "Ese mismo ácido", 1)
        ia = self.ia_buena(cerebros=[r_json({"pruebas": {}, "notas": {"personaje": 1}, "ordenes": ["Di qué le cambia al que mira"]})],
                           reparar=[r_json({"guion": nuevo})])
        spec = guionista.escribir_curiosidad(self.TEMA)
        self.assertEqual(ia.llamadas, ["investigacion", "guion", "cerebros", "reparar", "direccion"])
        self.assertFalse(spec["cerebros"]["aprobado"])
        self.assertEqual(spec["guion"], nuevo)

    def test_dos_ilustraciones_seguidas(self):
        esc = escenas_curiosidad()
        esc[4] = {"desde": "Ese ácido se", "tipo": "ilustracion", "motivo": "fuego"}
        self.ia_buena(direccion=[r_json({"escenas": esc})])
        spec = guionista.escribir_curiosidad(self.TEMA)
        for a, b in zip(spec["escenas"], spec["escenas"][1:]):
            self.assertFalse(a.get("tipo") == "ilustracion" and b.get("tipo") == "ilustracion")

    def test_esqueleto_y_auditar(self):
        ia = self.ia_buena(auditoria=[r_json({"calificacion": 7, "problemas": ["peldaño flojo"], "funciona": ["arranque"],
                                              "guion": GUION_CURIOSIDAD.replace("dos mil dos", "2002")})])
        base = guionista.esqueleto(self.TEMA)
        self.assertEqual(ia.llamadas, ["investigacion", "guion", "cerebros"])
        self.assertIn("auditoria", base)
        self.assertIn("gancho", base["esqueleto"])
        aud = guionista.auditar_texto("Sabías que " + GUION_CURIOSIDAD)
        self.assertEqual(aud["calificacion"], 7)
        self.assertIn("dos mil dos", aud["guion"])
        self.assertTrue(any("muletillas" in p for p in aud["problemas"]))


class TestLlamadaReal(Base):
    """El camino de verdad de _una_llamada, con el cliente de anthropic falso (solo si no está instalado)."""
    def test_stream(self):
        if not hasattr(sys.modules["anthropic"].Anthropic, "respuestas_globales"):
            self.skipTest("anthropic real instalado")
        sys.modules["anthropic"].Anthropic.respuestas_globales[:] = [r_json({"ok": True})]
        cliente = guionista._cliente()
        datos, _ = guionista._pedir(cliente, guionista.Presupuesto(), "sistema", "hola", 100, "prueba", buscar=True, busquedas=2)
        self.assertEqual(datos, {"ok": True})
        params = cliente.pedidos[0]
        self.assertEqual(params["model"], guionista.MODELO)
        self.assertEqual(params["tools"][0]["max_uses"], 2)


if __name__ == "__main__":
    unittest.main()
