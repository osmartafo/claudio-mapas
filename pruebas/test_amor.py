"""amor.py: el motor de letra grande de los cortos de amor."""
from pruebas import _entorno
from pruebas._entorno import Base
import json, os, subprocess, tempfile, unittest

import numpy as np

from story.amor import AmorLetra, W, H, FPS


class VozFalsa:
    def __init__(self, lineas):
        self.palabras, t = [], 0.3
        for ln in lineas:
            for w in ln["texto"].split():
                self.palabras.append({"p": w, "t0": t, "t1": t + 0.3, "quien": ln["quien"]})
                t += 0.36
            t += 0.6
        self.duracion = t


SPEC = {"genero": "amor", "titulo": "prueba", "resaltar": ["llaves"],
        "lineas": [{"quien": "dani", "texto": "Vine por mis cosas."}, {"quien": "leo", "texto": "Están en la caja."},
                   {"quien": "dani", "texto": "Ya."}, {"quien": "dani", "texto": "Te dejo las llaves."}],
        "cierre": {"tipo": "reflexion", "texto": "Hay gente que se va. Y se queda."}}


class Motor(Base):
    def setUp(self):
        super().setUp()
        self.a = AmorLetra(SPEC, VozFalsa(SPEC["lineas"]))

    def test_cada_voz_tiene_su_lado(self):
        self.assertEqual(self.a.lado["dani"], "izq")
        self.assertEqual(self.a.lado["leo"], "der")
        self.assertNotEqual(self.a.color["dani"], self.a.color["leo"])

    def test_duracion_incluye_la_reflexion(self):
        self.assertGreater(self.a.duracion, self.a.T_FIN + 3)
        self.assertEqual(self.a.escenas, [])

    def test_las_frases_bajan_sin_encimarse(self):
        cajas = [b["caja"] for b in self.a.bloques]
        for c0, c1 in zip(cajas, cajas[1:]):
            self.assertLess(c0[3], c1[1])

    def test_palabra_resaltada_en_rojo(self):
        ultima = self.a.bloques[-1]["items"][-1]
        self.assertNotEqual(ultima["img"]["color"], self.a.color["dani"])

    def test_cuadro_con_letra_y_sin_negro(self):
        b = self.a.bloques[1]
        cuadro = self.a.dibujar(b["t1"] + 0.3, 0)
        self.assertEqual(cuadro.shape, (H, W, 3))
        self.assertGreater(cuadro.max(), 150)   # se ve letra clara
        self.assertGreater(cuadro.mean(), 4)    # el fondo no es negro puro

    def test_nada_se_congela(self):
        t = self.a.bloques[0]["t1"] + 0.2
        self.assertNotEqual(self.a.camara(t), self.a.camara(t + 1.0))

    def test_eventos_son_pocos(self):
        self.assertLessEqual(len(self.a.eventos()), 3)

    @unittest.skipUnless(subprocess.run(["which", "ffmpeg"], capture_output=True).returncode == 0, "sin ffmpeg")
    def test_render_corto(self):
        spec = dict(SPEC, lineas=SPEC["lineas"][:2], cierre={})
        a = AmorLetra(spec, VozFalsa(spec["lineas"]))
        with tempfile.TemporaryDirectory() as d:
            salida = a.render(os.path.join(d, "v.mp4"))
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", salida],
                               capture_output=True, text=True)
            self.assertAlmostEqual(float(json.loads(r.stdout)["format"]["duration"]), a.duracion, delta=0.5)
