"""actos.py: lo que la IA pide que hagan los objetos se limpia antes de llegar a la escena."""
from pruebas import _entorno
from pruebas._entorno import Base
import json, os, unittest

from story import actos, revisor

OBJ = [{"id": "silla"}, {"id": "foco1"}]


class Actos(Base):
    def test_quita_lo_inventado_y_acota_los_numeros(self):
        r = actos.limpiar([{"verbo": "explota", "id": "silla"}, {"verbo": "cae", "id": "fantasma"}, {"verbo": "desliza", "id": "silla"},
                           {"verbo": "cae", "id": "silla", "alto": 900, "script": "x"}, "basura", None], OBJ)
        self.assertEqual(r, [{"verbo": "cae", "id": "silla", "alto": 2.5}])

    def test_maximo_tres(self):
        self.assertEqual(len(actos.limpiar([{"verbo": "suena", "id": "silla"}] * 9, OBJ)), 3)
        self.assertEqual(actos.limpiar("cae", OBJ), [])

    def test_la_pagina_sabe_hacer_cada_verbo(self):
        js = open("assets/tres/vida.js", encoding="utf-8").read()
        for v in actos.VERBOS:
            self.assertRegex(js, rf"\n    {v}\(a")

    def test_no_queda_nada_de_las_escenas_copiadas(self):
        self.assertFalse(os.path.exists("assets/motores"))
        for f in ("corto_terror", "curiosidad_muestra", "amor_muestras"):
            t = open(f"pruebas/{f}.json", encoding="utf-8").read()
            self.assertNotIn('"mundo"', t)
            self.assertNotIn('"blando"', t)


if __name__ == "__main__":
    unittest.main()
