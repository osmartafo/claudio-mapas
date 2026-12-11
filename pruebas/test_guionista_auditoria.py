"""guionista.py con Claude simulado: JSON con texto alrededor, respuestas cortadas, reintentos y validación."""
from pruebas import _entorno
from pruebas._entorno import Base, ClaudeFalso, Mensaje
import json, unittest
from unittest import mock

import anthropic
from story import guionista


def escenas(n, con_desde=True):
    return [dict({"tipo": "3d"}, **({"desde": f"frase {i}"} if con_desde else {})) for i in range(n)]


class Llamar(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(guionista._ESFUERZO_OK, {"valor": True})
        p.start()
        self.addCleanup(p.stop)

    def test_json_con_texto_antes_y_despues(self):
        c = ClaudeFalso(['Claro, aquí va:\n{"guion": "hola", "n": 1}\nEspero que sirva.'])
        self.assertEqual(guionista._llamar(c, "sis", "pide", 100), {"guion": "hola", "n": 1})

    def test_respuesta_cortada_se_repara(self):
        c = ClaudeFalso([Mensaje('{"guion": "hola", "escenas": [{"desde": "a"}, {"desde": "b', "max_tokens")])
        d = guionista._llamar(c, "sis", "pide", 100)
        self.assertEqual(d["guion"], "hola")
        self.assertEqual(len(c.llamadas), 1)

    def test_sin_json_reintenta_con_el_doble_de_espacio(self):
        c = ClaudeFalso([Mensaje("Estuve pensando y...", "max_tokens"), '{"ok": true}'])
        self.assertEqual(guionista._llamar(c, "sis", "pide", 3000), {"ok": True})
        self.assertEqual([p["max_tokens"] for p in c.llamadas], [3000, 6000])
        self.assertIn("DIRECTO", c.llamadas[1]["messages"][0]["content"])

    def test_dos_respuestas_sin_json_dan_valueerror(self):
        c = ClaudeFalso(["nada", "tampoco"])
        with self.assertRaises(ValueError):
            guionista._llamar(c, "sis", "pide", 100)

    def test_busqueda_web_solo_cuando_se_pide(self):
        c = ClaudeFalso(['{"a": 1}', '{"a": 1}'])
        guionista._llamar(c, "sis", "x", 100, buscar=True, busquedas=2)
        guionista._llamar(c, "sis", "x", 100)
        self.assertEqual(c.llamadas[0]["tools"][0]["max_uses"], 2)
        self.assertNotIn("tools", c.llamadas[1])

    def test_si_la_api_no_acepta_esfuerzo_se_quita_y_se_repite(self):
        c = ClaudeFalso([anthropic.BadRequestError("output_config.effort: not supported"), '{"a": 1}'])
        self.assertEqual(guionista._llamar(c, "sis", "x", 100), {"a": 1})
        self.assertIn("extra_body", c.llamadas[0])
        self.assertNotIn("extra_body", c.llamadas[1])
        self.assertFalse(guionista._ESFUERZO_OK["valor"])

    def test_sistema_va_en_cache(self):
        c = ClaudeFalso(['{"a": 1}'])
        guionista._llamar(c, "sistema largo", "x", 100)
        self.assertEqual(c.llamadas[0]["system"][0]["cache_control"], {"type": "ephemeral"})


class Curiosidad(Base):
    def _con(self, respuestas):
        c = ClaudeFalso(respuestas)
        p = mock.patch.object(guionista.anthropic, "Anthropic", c)
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch("story.catalogo.categorias_para", return_value=[])
        q.start()
        self.addCleanup(q.stop)
        return c

    def test_tres_pasos_y_la_auditoria_reescribe(self):
        nuevo = " ".join(["palabra"] * 120)
        c = self._con(['{"guion": "original", "esqueleto": {"premisa": "x"}}',
                       json.dumps({"guion": nuevo, "calificacion": 7, "revelacion": "palabra"}),
                       json.dumps({"escenas": escenas(6)})])
        spec = guionista.escribir_curiosidad("tema")
        self.assertEqual(spec["guion"], nuevo)
        self.assertEqual(spec["guion_original"], "original")
        self.assertEqual(spec["modo"], "curiosidades")
        self.assertEqual(len(spec["escenas"]), 6)
        self.assertEqual(len(c.llamadas), 3)
        self.assertIn("tools", c.llamadas[0])  # solo el primer paso busca en la web

    def test_auditoria_fuera_de_rango_se_ignora(self):
        self._con(['{"guion": "original"}', '{"guion": "muy corto", "calificacion": 3}', json.dumps({"escenas": escenas(5)})])
        spec = guionista.escribir_curiosidad("tema")
        self.assertEqual(spec["guion"], "original")
        self.assertEqual(spec["auditoria"]["calificacion"], 3)

    def test_pocas_escenas_es_error(self):
        self._con(['{"guion": "g"}', '{"guion": ""}', json.dumps({"escenas": escenas(3)})])
        with self.assertRaises(ValueError):
            guionista.escribir_curiosidad("tema")

    @unittest.expectedFailure  # error #8
    def test_escenas_sin_desde_se_rechazan_antes_de_pagar_la_voz(self):
        self._con(['{"guion": "g"}', '{"guion": ""}', json.dumps({"escenas": escenas(6, con_desde=False)})])
        with self.assertRaises(ValueError):
            guionista.escribir_curiosidad("tema")


class Mapas(Base):
    def _con(self, respuestas):
        c = ClaudeFalso(respuestas)
        p = mock.patch.object(guionista.anthropic, "Anthropic", c)
        p.start()
        self.addCleanup(p.stop)
        return c

    def test_guion_completo(self):
        self._con([json.dumps({"guion": "texto", "escenas": escenas(8), "titulo": "T"})])
        spec = guionista.escribir("tema")
        self.assertEqual(spec["modo"], "mapas")
        self.assertEqual(spec["formato"], "vertical")

    def test_cortado_reintenta_una_vez_con_una_busqueda(self):
        c = self._con([json.dumps({"guion": "texto", "escenas": escenas(3)}),
                       json.dumps({"guion": "texto", "escenas": escenas(8)})])
        guionista.escribir("tema")
        self.assertEqual(len(c.llamadas), 2)
        self.assertEqual(c.llamadas[1]["tools"][0]["max_uses"], 1)
        self.assertIn("compacto", c.llamadas[1]["messages"][0]["content"])

    def test_peor_caso_son_dos_llamadas_con_busqueda(self):
        c = self._con(["sin json", "sin json"])
        with self.assertRaises(ValueError):
            guionista.escribir("tema")
        self.assertEqual(sum(1 for p in c.llamadas if "tools" in p), 2)

    @unittest.expectedFailure  # error #8
    def test_escenas_sin_desde_se_rechazan(self):
        self._con([json.dumps({"guion": "texto", "escenas": escenas(8, con_desde=False)})] * 2)
        with self.assertRaises(ValueError):
            guionista.escribir("tema")
