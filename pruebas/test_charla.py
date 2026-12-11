"""charla.py con Claude simulado."""
from pruebas import _entorno
from pruebas._entorno import Base, ClaudeFalso
import json, unittest
from unittest import mock

import anthropic
from story import charla


class Responder(Base):
    def setUp(self):
        super().setUp()
        charla.historial.clear()

    def _con(self, respuestas):
        c = ClaudeFalso(respuestas)
        p = mock.patch.object(charla.anthropic, "Anthropic", c)
        p.start()
        self.addCleanup(p.stop)
        return c

    def test_ideas_y_video(self):
        self._con([json.dumps({"respuesta": "Van", "ideas": [f"idea {i}" for i in range(10)], "video": None}),
                   '{"respuesta": "Va", "video": {"tema": "Alaska", "modo": "mapas"}}'])
        r, video, ideas = charla.responder(1, "ideas")
        self.assertEqual((r, video, len(ideas)), ("Van", None, 8))
        r, video, ideas = charla.responder(1, "hazme el de Alaska")
        self.assertEqual(video, {"tema": "Alaska", "modo": "mapas"})

    def test_respuesta_sin_json_se_usa_como_texto(self):
        self._con(["hola, ¿qué tema quieres?"])
        r, video, ideas = charla.responder(1, "hola")
        self.assertEqual((video, ideas), (None, []))
        self.assertTrue(r)

    def test_si_la_api_rechaza_esfuerzo_repite_sin_el(self):
        c = self._con([anthropic.BadRequestError("effort"), '{"respuesta": "ok"}'])
        self.assertEqual(charla.responder(1, "x")[0], "ok")
        self.assertNotIn("extra_body", c.llamadas[1])

    @unittest.expectedFailure  # error #22
    def test_historial_largo_empieza_con_mensaje_del_usuario(self):
        c = self._con(['{"respuesta": "ok"}'] * 12)
        for i in range(10):
            charla.responder(1, f"mensaje {i}")
        self.assertEqual(c.llamadas[-1]["messages"][0]["role"], "user")
