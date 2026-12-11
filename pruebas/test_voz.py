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


class Dialogo(Base):
    def test_un_reintento_no_regraba_las_lineas_ya_pagadas(self):  # error #10
        import numpy as np, subprocess
        from unittest import mock
        grabadas = []

        def generar(texto, mp3, pal, **k):
            if texto == "falla" and not grabadas.count("falla"):
                grabadas.append(texto)
                raise RuntimeError("ElevenLabs se cayó")
            grabadas.append(texto)
            open(mp3, "wb").write(b"ID3")
            json.dump({"duracion": 1.0, "palabras": [{"p": texto, "t0": 0.0, "t1": 0.5}]}, open(pal, "w"))

        lineas = [{"quien": "a", "texto": "hola"}, {"quien": "b", "texto": "falla"}, {"quien": "a", "texto": "adios"}]
        mp3, pal = os.path.join(self.tmp, "voz.mp3"), os.path.join(self.tmp, "palabras.json")
        with mock.patch.object(voz, "generar", side_effect=generar), \
                mock.patch.object(voz, "_pcm", return_value=np.zeros(4410, dtype="<i2")), \
                mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)):
            with self.assertRaises(RuntimeError):
                voz.generar_dialogo(lineas, {}, mp3, pal)
            voz.generar_dialogo(lineas, {}, mp3, pal)
        self.assertEqual(sorted(grabadas), ["adios", "falla", "falla", "hola"], "hola y adios se pagan una sola vez")
        self.assertEqual([w["p"] for w in json.load(open(pal))["palabras"]], ["hola", "falla", "adios"])
