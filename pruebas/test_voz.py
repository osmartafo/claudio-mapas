"""voz.py con ElevenLabs simulado."""
from pruebas import _entorno
from pruebas._entorno import Base, HTTPFalso, Resp
import base64, json, os, unittest

from story import voz


def respuesta_voz(texto):
    chars = list(texto)
    ini = [i * 0.05 for i in range(len(chars))]
    fin = [t + 0.05 for t in ini]
    return Resp(200, {"audio_base64": base64.b64encode(b"ID3audio").decode(),
                      "alignment": {"characters": chars, "character_start_times_seconds": ini,
                                    "character_end_times_seconds": fin}})


class Palabras(Base):
    def test_junta_caracteres_en_palabras(self):
        p = voz.a_palabras(list("hola  mundo"), [0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.0], [x + .1 for x in [0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.0]])
        self.assertEqual([w["p"] for w in p], ["hola", "mundo"])
        self.assertEqual(p[0]["t0"], 0)
        self.assertEqual(p[1]["t1"], 1.1)


class Generar(Base):
    def test_si_la_primera_voz_falla_usa_la_siguiente_y_quita_acotaciones(self):
        http = HTTPFalso([("post", "text-to-speech", [Resp(401, {"detail": "voz no disponible"}),
                                                      respuesta_voz("[susurra] hola mundo")])]).instalar(self)
        mp3, pal = os.path.join(self.tmp, "v.mp3"), os.path.join(self.tmp, "p.json")
        voz.generar("[susurra] hola mundo", mp3, pal, api_key="k")
        self.assertEqual(http.cuantas("post", "text-to-speech"), 2)
        d = json.load(open(pal))
        self.assertEqual([w["p"] for w in d["palabras"]], ["hola", "mundo"])
        self.assertEqual(open(mp3, "rb").read(), b"ID3audio")

    def test_si_todas_fallan_explica_el_error(self):
        HTTPFalso([("post", "text-to-speech", Resp(401, {"detail": {"message": "quota exceeded"}}))]).instalar(self)
        with self.assertRaises(RuntimeError) as ctx:
            voz.generar("hola", os.path.join(self.tmp, "v.mp3"), os.path.join(self.tmp, "p.json"), api_key="k")
        self.assertIn("quota exceeded", str(ctx.exception))

    @unittest.expectedFailure  # error #25
    def test_acotacion_de_varias_palabras_no_sale_en_subtitulos(self):
        HTTPFalso([("post", "text-to-speech", respuesta_voz("[en voz baja] no abras"))]).instalar(self)
        pal = os.path.join(self.tmp, "p.json")
        voz.generar("[en voz baja] no abras", os.path.join(self.tmp, "v.mp3"), pal, api_key="k")
        self.assertEqual([w["p"] for w in json.load(open(pal))["palabras"]], ["no", "abras"])
