"""Ningún texto se sale de la pantalla: ni la pregunta final ni nada que pase por motor.escribe."""
import unittest

import numpy as np
import skia

from story import identidad, motor

LARGA = "Chela ya había sido asaltada por alguien que tocó igual, ¿tú qué habrías hecho a las dos de la mañana?"


def orillas(dibuja, W=1080, H=1920, margen=20):
    """La luz más fuerte que quedó pegada a los lados."""
    s = skia.Surface(W, H)
    with s as c:
        c.clear(skia.ColorBLACK)
        dibuja(c)
    a = s.makeImageSnapshot().toarray()[:, :, :3]
    a = a[200:1700]
    return int(max(a[:, :margen].max(), a[:, -margen:].max())), int(np.max(a))


class TextoCabe(unittest.TestCase):
    def test_pregunta_final(self):
        for p in ("¿Tú qué harías?", "Chela ya había sido asaltada. ¿Tú qué habrías hecho?", LARGA, "¿Y si fuera el electroencefalografista?"):
            lado, centro = orillas(lambda c: identidad.tarjeta_final(c, 1080, 1920, 6, 0, 8, "terror", {
                "tipo": "encuesta", "pregunta": p, "opciones": ["Abrir la cortina de la tienda", "Dejarla cerrada toda la noche"]}))
            self.assertLess(lado, 90, p)
            self.assertGreater(centro, 200)

    def test_cualquier_texto(self):
        f = motor.fuente("Anton-Regular", 92)
        for centro, x in ((True, 540), (False, 175)):
            lado, luz = orillas(lambda c: motor.escribe(c, LARGA, x, 900, f, "#FFFFFF", centro=centro))
            self.assertLess(lado, 90)
            self.assertGreater(luz, 200)

    def test_lo_que_cabe_no_cambia(self):
        s = skia.Surface(1080, 1920)
        f = motor.fuente("Anton-Regular", 92)
        with s as c:
            self.assertAlmostEqual(motor.escribe(c, "HOLA", 540, 900, f, "#FFFFFF"), motor.mide(f, "HOLA"), places=2)


if __name__ == "__main__":
    unittest.main()
