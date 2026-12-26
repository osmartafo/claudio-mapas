"""guion_ficcion.py: normalización de líneas y el corto completo con Claude simulado."""
from pruebas import _entorno
from pruebas._entorno import Base, ClaudeFalso
import json, unittest
from unittest import mock

from story import guion_ficcion as gf


class Normalizar(Base):
    def test_formas_distintas_de_dialogo(self):
        datos = {"personajes": [{"id": "ana", "nombre": "Ana"}],
                 "dialogo": [{"personaje": "Ana", "linea": "Hola"}, {"speaker": "Narradora", "text": "Era tarde"},
                             "Ana: ¿Quién está ahí?", "Se apagó la luz", {"quien": "ana", "texto": ""}]}
        lineas = gf._normalizar_lineas(datos)
        self.assertEqual(lineas, [{"quien": "ana", "texto": "Hola"}, {"quien": "narrador", "texto": "Era tarde"},
                                  {"quien": "ana", "texto": "¿Quién está ahí?"}, {"quien": "narrador", "texto": "Se apagó la luz"}])

    def test_personaje_desconocido_se_agrega_con_voz(self):
        datos = {"personajes": [], "lineas": [{"quien": "Don Beto", "texto": "Ya cerramos"}]}
        lineas = gf._normalizar_lineas(datos)
        self.assertEqual(lineas[0]["quien"], "don_beto")
        self.assertEqual(datos["personajes"], [{"id": "don_beto", "nombre": "Don Beto", "voz": "hombre_joven"}])

    # antes fallaba, error #24
    def test_hora_con_dos_puntos_no_inventa_personaje(self):
        datos = {"personajes": [], "lineas": ["Eran las 2:00 de la mañana cuando sonó el teléfono"]}
        lineas = gf._normalizar_lineas(datos)
        self.assertEqual(lineas[0]["quien"], "narrador")
        self.assertEqual(datos["personajes"], [])


CONTENIDO = json.dumps({"historias": [{"confesion": "a", "hace_mal": "b", "le_cuesta": "c", "notas": {k: 4 for k in ("personaje", "apuesta", "sorpresa", "te_toca", "se_ve")}}]})
JUICIO = json.dumps({"pruebas": {}, "notas": {"personaje": 2}, "ordenes": ["más en juego"]})


class Corto(Base):
    def _con(self, respuestas):
        c = ClaudeFalso(respuestas)
        p = mock.patch.object(gf.anthropic, "Anthropic", c)
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch("story.catalogo.categorias_para", return_value=[])
        q.start()
        self.addCleanup(q.stop)
        return c

    def _base(self, personajes):
        return json.dumps({"premisa": "p", "personajes": personajes,
                           "lineas": [{"quien": "narrador", "texto": f"línea {i}"} for i in range(6)]})

    def test_corto_completo(self):
        c = self._con([CONTENIDO, self._base([{"id": "ana", "nombre": "Ana", "voz": "mujer_joven"}]), JUICIO, '{"calificacion": 8}',
                       json.dumps({"escenas": [{"linea": i} for i in range(1, 6)]})])
        spec = gf.escribir_ficcion("el taquero de las dos", "terror")
        self.assertEqual(spec["modo"], "terror")
        self.assertEqual(spec["voces"]["ana"], "mujer_joven")
        self.assertEqual(spec["voces"]["narrador"], "narrador_suspenso")
        self.assertEqual(len(c.llamadas), 5)

    def test_incompleto_pide_otra_vez_y_luego_falla(self):
        c = self._con([CONTENIDO, '{"premisa": "p"}', "nada", "nada"])
        with self.assertRaises(ValueError):
            gf.escribir_ficcion("idea", "terror")
        self.assertEqual(len(c.llamadas), 4, "contenido, y paso 1 con su reintento interno y un segundo intento")

    # antes fallaba, error #24
    def test_personajes_sin_id_no_tumban_el_corto(self):
        self._con([CONTENIDO, self._base([{"nombre": "Ana", "voz": "mujer_joven"}]), JUICIO, '{"calificacion": 8}',
                   json.dumps({"escenas": [{"linea": i} for i in range(1, 6)]})])
        spec = gf.escribir_ficcion("idea", "terror")  # hoy: KeyError 'id' después de pagar tres llamadas
        self.assertIn("narrador", spec["voces"])
