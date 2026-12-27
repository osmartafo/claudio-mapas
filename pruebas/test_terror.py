"""terror.py: del menú cerrado a escenas que siempre se pueden dibujar."""
from pruebas._entorno import Base
import json

from story import terror


def lee(nombre):
    return json.load(open(f"pruebas/{nombre}", encoding="utf-8"))


def L(*pares):
    return [{"quien": q, "texto": t} for q, t in pares]


class Menu(Base):
    def test_la_pagina_conoce_todo_el_menu(self):
        js, html = (open(f"assets/tres/{f}", encoding="utf-8").read() for f in ("mundo/terror.js", "mundo.html"))
        lugares = js[js.index("export const TERROR"):]
        for n in terror.LUGARES:
            self.assertRegex(lugares, rf"\b{n}\b")
        for n, (_, tomas, _) in terror.ACCIONES.items():
            if n not in ("ve_objeto", "llega_mensaje", "lugar"):
                self.assertRegex(js, rf"\n  {n}: ")
            faltan = [t for t in tomas if f"'{t}'" not in js + html]
            self.assertLessEqual(len(faltan), 1, f"{n}: {faltan}")  # uno puede ser el encuadre de reserva de la página
        for n in terror.OBJETOS:
            self.assertRegex(js, rf"\b{n}\b")

    def test_los_textos_para_la_ia_traen_todo(self):
        d, q = terror.direccion(), terror.lo_que_se_puede()
        for n in list(terror.LUGARES) + list(terror.ACCIONES) + list(terror.OBJETOS):
            self.assertIn(f'"{n}"', d)
        self.assertIn("puesto de tacos", q)
        self.assertNotIn("llena", q)


class Dirigir(Base):
    LINEAS = L(("narrador", "Cierro el puesto a las dos."), ("narrador", "Un señor dejó unas llaves."), ("chuy", "¿Me da mis llaves?"),
               ("yo", "Aquí están."), ("mama", "Hijo, él ya murió."), ("narrador", "Tocaron la puerta."), ("narrador", "Y volteé."))

    def _valida(self, escenas, lineas):
        self.assertEqual([e["linea"] for e in escenas], list(range(1, len(lineas) + 1)))
        for a in escenas:
            self.assertIn(a["accion"], terror.acciones_de(a["lugar"]))
        for a, b in zip(escenas, escenas[1:]):
            self.assertTrue(a["accion"] != b["accion"] or b["accion"] == "llama", (a, b))

    def test_sin_direccion_cada_linea_se_ve(self):
        e, otro = terror.dirigir({}, self.LINEAS)
        self._valida(e, self.LINEAS)
        self.assertEqual(e[1]["objeto"], "llaves")
        self.assertEqual(otro, "chuy")

    def test_respuestas_rotas_de_la_ia(self):
        for escenas in (None, ["x", None, {"linea": "tres"}], [{"linea": i, "lugar": "la luna", "accion": "explota"} for i in range(1, 8)],
                        [{"linea": i, "lugar": "puesto", "accion": "tocan"} for i in range(1, 8)],
                        [{"linea": i, "lugar": "calle", "accion": "ve_objeto", "objeto": "espada"} for i in range(1, 8)],
                        [{"linea": i, "lugar": "azotea", "accion": "aparece"} for i in range(1, 8)]):
            self._valida(terror.dirigir({"escenas": escenas}, self.LINEAS)[0], self.LINEAS)

    def test_quien_habla_se_ve_y_la_tercera_persona_va_por_telefono(self):
        e, _ = terror.dirigir({"otro": "chuy", "escenas": [{"linea": i, "lugar": "puesto", "accion": "lugar"} for i in range(1, 8)]}, self.LINEAS)
        self.assertIn(e[2]["accion"], ("frente_a_frente", "mirada"))
        self.assertIn(e[3]["accion"], ("frente_a_frente", "se_congela"))
        self.assertEqual(e[4]["accion"], "llama")

    def test_mensaje_sin_texto_no_se_dibuja(self):
        e, _ = terror.dirigir({"escenas": [{"linea": 1, "lugar": "cuarto", "accion": "llega_mensaje"}]}, self.LINEAS)
        self.assertNotEqual(e[0]["accion"], "llega_mensaje")


class Armar(Base):
    def test_la_muestra_queda_completa(self):
        d = lee("corto_terror.json")
        s = terror.armar(d, d)
        self.assertEqual(len(s["escenas"]), len(d["lineas"]))
        self.assertEqual(s["otro"], "nino")
        for e in s["escenas"]:
            self.assertIn(e["set"], s["sets"])
            m = e["mundo"]
            self.assertIn(m["toma"], terror.ACCIONES[m["accion"]][1])
        self.assertTrue(s["gente"]["ex"]["raro"])

    def test_yo_y_lo_que_llega_no_se_confunden(self):
        for i in range(40):
            for voz in ("hombre_joven", "mujer_madura", "nino"):
                g = terror.gente({}, i, "narrador_suspenso", voz)
                self.assertNotEqual(g["yo"]["arriba"], g["ex"]["arriba"])
                self.assertRegex(g["ex"]["piel"], r"^#[0-9A-F]{6}$")


class Pantalla(Base):
    def test_ni_letrero_ni_munecos_ni_grano(self):
        """Lo que quedó prohibido no puede volver sin que esto lo note."""
        import glob
        texto = lambda r: open(r, encoding="utf-8").read()
        from story import estilos, identidad, looks
        self.assertFalse(hasattr(identidad, "sello"))
        self.assertFalse(glob.glob("assets/tres/caricatura.js"))
        self.assertNotIn("crearPersonaje(", texto("assets/tres/escena.html"))
        self.assertNotIn("random", texto("assets/tres/mundo.html").split("fragmentShader")[1][:900])
        for f in ("story/estilos.py", "story/looks.py"):
            self.assertNotRegex(texto(f), r'"grano": 0\.0*[1-9]')
