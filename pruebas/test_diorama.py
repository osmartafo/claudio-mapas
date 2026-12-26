"""Pruebas sin red ni OpenGL del traductor del diorama y de la caída al motor clásico.

    python3 -m unittest pruebas.test_diorama -v
"""
import json
import math
import os
import sys
import unittest
from unittest import mock

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, "pruebas", "diorama"))

from palabras_falsas import palabras  # noqa: E402
import story.diorama as diorama  # noqa: E402
from story.diorama import traductor  # noqa: E402
from story.diorama.camara import Camara, Marco, huella  # noqa: E402
from story.diorama.tiempos import Voz  # noqa: E402

SPEC = json.load(open(os.path.join(RAIZ, "pruebas", "diorama", "spec_ejemplo.json")))


def voz_de(spec):
    d = palabras(spec["guion"])
    return Voz(d["palabras"], d["duracion"])


class TraductorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.voz = voz_de(SPEC)
        cls.avisos = []
        cls.plan, cls.escenas = traductor.traducir(SPEC, cls.voz, cls.avisos)

    def test_caja_cubre_camaras_y_huellas(self):
        lon0, lon1, lat0, lat1 = self.plan["caja"]
        for e in self.plan["escenas"]:
            lon, lat, _ = e["camara"]
            self.assertTrue(lon0 < lon < lon1 and lat0 < lat < lat1, e)
        for k in self.plan["cam_keys"]:
            self.assertTrue(lon0 < k["lon"] < lon1 and lat0 < k["lat"] < lat1, k)
        # lo que ve la cámara en cada momento cae dentro de la caja (con un poco de holgura de redondeo)
        marco = Marco(self.plan["caja"], self.plan["centro"])
        cam = Camara(self.plan["cam_keys"], self.plan["duracion"], self.plan["cam_inicio"])
        t = 0.0
        while t < self.plan["duracion"]:
            for lo, la in huella(marco, cam.en(t)):
                self.assertTrue(lon0 - 2 <= lo <= lon1 + 2 and lat0 - 2 <= la <= lat1 + 2, (t, lo, la))
            t += 1.0
        self.assertEqual([x % 2 for x in self.plan["caja"]], [0, 0, 0, 0])  # redondeada a 2 grados para reusar caché
        self.assertLessEqual(lon1 - lon0, traductor.LADO_MAX_LON + 4)

    def test_canales_por_zona(self):
        claves = [c["clave"] for c in self.plan["canales"]]
        self.assertEqual(len(claves), len(set(claves)))
        for esperado in ("territorio:mesilla", "territorio:cesion", "estado:USA:texas", "pais:MEX", "pais:USA",
                         "estado:USA:arizona", "estado:USA:newmexico"):
            self.assertIn(esperado, claves)
        self.assertEqual(len(self.plan["_poligonos"]), len(claves))
        estilos = {(claves[z["canal"]], z["estilo"]) for z in self.plan["zonas"]}
        self.assertIn(("territorio:mesilla", "foco"), estilos)
        self.assertIn(("pais:USA", "contorno"), estilos)
        self.assertIn(("territorio:cesion", "rojo"), estilos)
        foco = next(z for z in self.plan["zonas"] if z["estilo"] == "foco")
        self.assertEqual(foco["foco"], 1.0)
        contorno = next(z for z in self.plan["zonas"] if z["estilo"] == "contorno")
        self.assertEqual(contorno["fill"], 0.0)
        mantener = [z for z in self.plan["zonas"] if z["sale"] > self.plan["t_fin"]]
        self.assertTrue(mantener)  # la zona con "mantener" sigue hasta el final

    def test_zona_inexistente_no_truena(self):
        spec = json.loads(json.dumps(SPEC))
        spec["escenas"][1]["zonas"].append({"zona": "pais:XXX", "estilo": "oro"})
        spec["escenas"][2]["zonas"].append({"zona": "territorio:no_existe", "estilo": "rojo"})
        avisos = []
        plan, _ = traductor.traducir(spec, self.voz, avisos)
        self.assertNotIn("pais:XXX", [c["clave"] for c in plan["canales"]])
        self.assertTrue(any("XXX" in a for a in avisos))

    def test_camara_sale_antes_de_la_palabra(self):
        keys = self.plan["cam_keys"]
        escenas = self.plan["escenas"]
        self.assertEqual(keys[0]["t"], 0.0)
        for k, e in zip(keys[1:len(escenas)], escenas[1:]):
            lead = e["tw"] - k["t"]
            self.assertGreaterEqual(lead, 0.13 - 1e-6)
            self.assertLessEqual(lead, 0.8 + 1e-6)
        tiempos = [k["t"] for k in keys]
        self.assertEqual(tiempos, sorted(tiempos))
        self.assertGreater(keys[-1]["t"], self.plan["t_fin"] - 1)  # el cierre se aleja

    def test_camara_continua_y_nunca_quieta(self):
        marco = Marco(self.plan["caja"], self.plan["centro"])
        cam = Camara(self.plan["cam_keys"], self.plan["duracion"], self.plan["cam_inicio"])
        dt = 1 / 30
        prev = None
        quieto = 0.0
        for n in range(int(self.plan["duracion"] * 30)):
            e = cam.en(n * dt)
            if prev is not None:
                # sin cortes: nada salta más de un 8 % de la distancia en un cuadro
                dpos = math.hypot((e[0] - prev[0]) * marco.cosm, e[1] - prev[1])
                self.assertLess(dpos, 0.08 * e[2] + 0.05, n)
                self.assertLess(abs(math.log(e[2] / prev[2])), 0.08, n)
                cambio = dpos / e[2] + abs(e[3] - prev[3]) + abs(e[4] - prev[4])
                quieto = quieto + dt if cambio < 1e-5 else 0.0
                self.assertLess(quieto, 1.5, n)
            prev = e
        # cambios fuertes de ancho entre escenas
        dists = [k["dist"] for k in self.plan["cam_keys"]]
        self.assertGreater(max(dists) / min(dists), 4)

    def test_desde_inexistente_no_truena(self):
        spec = json.loads(json.dumps(SPEC))
        spec["escenas"].insert(3, {"desde": "palabras que nadie dijo", "camara": [-100, 30, 20], "titulo": "Fantasma"})
        spec["escenas"][4]["zonas"][0]["desde"] = "tampoco se dijo esto"
        spec["escenas"][5]["flechas"] = [{"puntos": [[-100, 30]], "desde": "nada"}]  # flecha de un punto: se ignora
        avisos = []
        plan, escenas = traductor.traducir(spec, self.voz, avisos)
        self.assertNotIn("Fantasma", [l for t in plan["textos"] for l in t["lineas"]])
        self.assertTrue(any("nadie" in a for a in avisos))
        self.assertEqual(len(escenas), len(self.escenas))
        t0s = [e["t0"] for e in plan["escenas"]]
        self.assertEqual(t0s, sorted(t0s))

    def test_textos_grandes(self):
        for t in self.plan["textos"]:
            self.assertGreaterEqual(t["tam"], 92)  # nunca texto chico
            for l in t["lineas"]:
                self.assertLessEqual(traductor.ancho_texto(l, t["peso"], t["tam"]) + t["x"], 1080 - 60, l)
            self.assertLess(t["entra"], t["sale"])
        anos = [t for t in self.plan["textos"] if t["tipo"] == "año"]
        self.assertEqual(anos[1]["cuenta_desde"], "1853")  # 1853 -> 1848 corre como contador

    def test_spec_minimo_sin_camaras(self):
        spec = {"guion": "Hola mundo esto es una prueba corta de mapas", "escenas": [{"titulo": "Hola"}, {"desde": "una prueba"}]}
        v = voz_de(spec)
        plan, escenas = traductor.traducir(spec, v)
        self.assertEqual(len(escenas), 2)
        self.assertEqual(len(plan["cam_keys"]), 3)

    def test_plan_es_json(self):
        limpio = {k: v for k, v in self.plan.items() if not k.startswith("_")}
        json.loads(json.dumps(limpio))

    def test_eventos(self):
        ev = traductor.eventos(self.escenas, SPEC, self.voz, self.plan["t_fin"])
        tipos = [t for _, t in ev]
        self.assertEqual(tipos.count("whoosh"), len(self.escenas) - 1)
        self.assertIn("riser", tipos)
        self.assertEqual(ev[-1][1], "golpe")


class _Falso:
    def __init__(self, nombre):
        self.nombre = nombre
        self.escenas, self.duracion, self.T_FIN, self.creditos = [], 10.0, 9.0, []

    def render(self, salida, **kw):
        return f"{self.nombre}:{salida}"


class RespaldoTest(unittest.TestCase):
    def setUp(self):
        self.voz = voz_de(SPEC)
        self.parche_reg = mock.patch.object(diorama, "_registrar", lambda err: None)
        self.parche_reg.start()

    def tearDown(self):
        self.parche_reg.stop()

    def test_las_curiosidades_no_van_al_motor_de_mapas(self):
        # error crítico del 11 de diciembre: salían como un mapa vacío, sin el objeto 3D
        for cambio in ({"modo": "curiosidades"}, {"escenas": [{"tipo": "3d", "modelo": {"objetos": []}}]}, {"formato": "horizontal"}):
            s = diorama.crear_short(dict(SPEC, **cambio), self.voz, lambda: "clasico")
            self.assertEqual(s, "clasico", cambio)
        self.assertTrue(diorama.sirve(dict(SPEC, modo="mapas", formato="vertical")))

    def test_cae_al_clasico_si_el_diorama_no_se_arma(self):
        with mock.patch("story.diorama.motor.ShortDiorama", side_effect=RuntimeError("sin OpenGL")):
            s = diorama.crear_short(SPEC, self.voz, lambda: _Falso("clasico"))
        self.assertEqual(s.nombre, "clasico")

    def test_cae_al_clasico_si_el_render_truena(self):
        class Roto(_Falso):
            def render(self, salida, **kw):
                raise RuntimeError("llvmpipe se cayó")
        with mock.patch("story.diorama.motor.ShortDiorama", return_value=Roto("diorama")):
            s = diorama.crear_short(SPEC, self.voz, lambda: _Falso("clasico"))
            self.assertEqual(s.motor, "diorama")
            self.assertEqual(s.render("v.mp4", voz_mp3="a.mp3"), "clasico:v.mp4")
            self.assertEqual(s.motor, "clasico")

    def test_variable_motor(self):
        with mock.patch.dict(os.environ, {"STORY_MOTOR": "clasico"}):
            s = diorama.crear_short(SPEC, self.voz, lambda: _Falso("clasico"))
        self.assertEqual(s.nombre, "clasico")
        with mock.patch.dict(os.environ, {"STORY_MOTOR": "diorama"}):
            s = diorama.crear_short(SPEC, self.voz, lambda: _Falso("clasico"))
        self.assertIsInstance(s, diorama.ShortConRespaldo)
        self.assertGreater(s.duracion, self.voz.duracion)
        self.assertTrue(s.eventos())
        self.assertIsNone(s.preparar_3d("/tmp"))


if __name__ == "__main__":
    unittest.main()
