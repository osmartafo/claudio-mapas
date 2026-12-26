"""Cortos de amor (story/amor.py): sin gastar créditos."""
from pruebas import _entorno
from pruebas._entorno import Base
import copy, json, os
from unittest import mock

from story import amor, catalogo, generos

MUESTRAS = json.load(open(os.path.join(os.path.dirname(__file__), "amor_muestras.json"), encoding="utf-8"))

CON_SET = [n for n, l in amor.LUGARES.items() if not l.get("mundos")]


def borrador(pareja="mujer_y_hombre"):
    return copy.deepcopy(MUESTRAS[pareja])


class Lugares(Base):
    def test_todo_lo_que_usan_los_lugares_existe(self):
        mods = amor.modelos()
        for nombre in CON_SET:
            for momento in ("antes", "ahora"):
                s = amor.escenario(nombre, momento)
                ids = [o["id"] for o in s["objetos"]]
                self.assertEqual(len(ids), len(set(ids)), f"{nombre} {momento}: ids repetidos")
                for o in s["objetos"]:
                    self.assertNotIn("solo", o)
                    if "fijo" in o:
                        self.assertIn(o["fijo"], mods)
                    if o.get("sobre"):
                        self.assertIn(o["sobre"], ids[:ids.index(o["id"])], "lo que sostiene va antes")
                self.assertFalse([o for o in s["objetos"] if o.get("forma") == "personaje"], "en amor no hay muñecos")

    def test_antes_y_ahora_son_distintos_en_todos(self):
        for nombre in CON_SET:
            a, b = amor.escenario(nombre, "antes"), amor.escenario(nombre, "ahora")
            self.assertNotEqual(a["ambiente"], b["ambiente"])

    def test_cada_modelo_trae_autor_y_licencia(self):
        for k, m in amor.modelos().items():
            for campo in ("uid", "ruta", "nombre", "licencia", "url"):
                self.assertTrue(m.get(campo), f"{k} sin {campo}")


class Guion(Base):
    def test_las_muestras_pasan_la_revision(self):
        for p, m in MUESTRAS.items():
            self.assertEqual(amor.revisar(amor.normalizar(m), m["reflexion"], m["objeto"], p, m["forma"]), [], p)

    def test_la_revision_caza_lo_que_no_gusta(self):
        m = borrador()
        m["lineas"][3]["texto"] = "Mi alma se rompió en pedazos cuando supe que nuestro destino era estar separados toda la vida."
        malo = " ".join(amor.revisar(amor.normalizar(m), "Suelta.", "guitarra", "dos_mujeres", "dos_lados"))
        for pista in ("demasiado largas", "alma", "ella", "reflexión", "guitarra", "ex"):
            self.assertIn(pista, malo)

    def test_una_sola_llamada_si_sale_bien(self):
        llamar = mock.Mock(return_value=borrador())
        with mock.patch.object(amor, "elegir", return_value=("mujer_y_hombre", "una_voz")):
            spec = amor.escribir("todavía compro dos cafés", None, llamar)
        self.assertEqual(llamar.call_count, 1)
        self.assertEqual(spec["revision"], [])
        self.assertEqual(spec["cierre"]["tipo"], "reflexion")

    def test_corrige_una_vez_y_no_mas(self):
        mala = borrador()
        mala["reflexion"] = "Sanar."
        llamar = mock.Mock(side_effect=[mala, borrador()])
        with mock.patch.object(amor, "elegir", return_value=("mujer_y_hombre", "una_voz")):
            spec = amor.escribir("idea", None, llamar)
        self.assertEqual(llamar.call_count, 2)
        self.assertEqual(spec["revision"], [])

    def test_si_la_correccion_falla_usa_el_borrador(self):
        mala = borrador()
        mala["reflexion"] = "Sanar."
        with mock.patch.object(amor, "elegir", return_value=("mujer_y_hombre", "una_voz")):
            spec = amor.escribir("idea", None, mock.Mock(side_effect=[mala, ValueError("sin red")]))
        self.assertEqual(spec["cierre"]["texto"], "Sanar.")
        self.assertTrue(spec["revision"])

    def test_lugares_y_tomas_inventados_no_rompen_nada(self):
        m = borrador()
        for l in m["lineas"]:
            l.update(lugar="luna", toma="dron", momento="mañana", quien="narrador")
        spec = amor.armar(m, "mujer_y_hombre", "una_voz")
        for e in spec["escenas"]:
            self.assertIn(e["set"], spec["sets"])

    def test_vacio_se_rechaza(self):
        for d in ({}, {"lineas": None}, {"lineas": ["texto suelto"]}):
            with self.assertRaises(ValueError):
                amor.armar(d, "dos_hombres", "una_voz")

    def test_no_se_repite_la_misma_toma_seguida(self):
        for p, m in MUESTRAS.items():
            es = amor.armar(m, p, m["forma"])["escenas"]
            for a, b in zip(es, es[1:]):
                self.assertFalse("set" in a and a["set"] == b.get("set") and a["toma"] == b["toma"], p)

    def test_lugares_especiales_con_tope_y_a_su_hora(self):
        m = borrador()
        for l in m["lineas"]:
            l.update(lugar="mar", toma="velero", momento="antes")
        lineas = amor.normalizar(m)
        self.assertEqual(sum(l["lugar"] == "mar" for l in lineas), 2, "nunca más de dos en todo el corto")
        self.assertNotIn(lineas[-1]["lugar"], ("mar", "jardin", "calle", "mensaje"), "el final siempre cae en la casa")
        m["lineas"][2]["momento"] = "ahora"  # la playa solo existe en el recuerdo
        self.assertNotEqual(amor.normalizar(m)[2]["lugar"], "mar")
        m["lineas"][3].update(lugar="mensaje", momento="ahora")
        self.assertNotEqual(amor.normalizar(m)[3]["lugar"], "mensaje", "sin frase no hay monitor")

    def test_el_mensaje_llega_a_la_escena(self):
        m = borrador()
        spec = amor.armar(m, "mujer_y_hombre", "una_voz")
        self.assertIn("¿Cómo te fue hoy?", [e.get("mensaje") for e in spec["escenas"]])
        self.assertIn("calle", [e.get("mundo") for e in spec["escenas"]])
        self.assertFalse([k for k in spec["sets"] if k.startswith(("mensaje", "calle", "mar", "jardin"))])


class Parejas(Base):
    def test_la_idea_manda(self):
        self.assertEqual(amor.elegir("dos hombres y una sola almohada")[0], "dos_hombres")
        self.assertEqual(amor.elegir("ella y su novia escogieron ese sillón")[0], "dos_mujeres")

    def test_se_turnan_todas(self):
        hist, vistas = [], []
        for i in range(8):
            with mock.patch.object(amor, "_historial", return_value=list(hist)):
                p, f = amor.elegir("la taza que nadie usa")
            hist.append((i, p, f))
            vistas.append(p)
        self.assertEqual(set(vistas[:4]), set(amor.PAREJAS))
        self.assertEqual(set(vistas[4:]), set(amor.PAREJAS))

    def test_dos_voces_distintas_y_del_genero_correcto(self):
        for p, (yo, ex, pronombre, _) in amor.PAREJAS.items():
            self.assertNotEqual(yo, ex)
            self.assertTrue(ex.startswith("hombre" if pronombre == "él" else "mujer"), p)


class Prendido(Base):
    def test_amor_viene_prendido(self):
        self.assertFalse(generos.apagado("amor"))

    def test_fijo_se_pide_por_nombre_sin_indice(self):
        with mock.patch.object(catalogo, "_bajar", return_value=("/x.glb", "crédito", "u")) as b, \
                mock.patch.object(catalogo, "indice", side_effect=AssertionError("no hace falta")):
            self.assertEqual(catalogo.obtener_fijo("cama")[2], "u")
            self.assertIsNone(catalogo.obtener_fijo("no existe"))
        b.assert_called_once()
