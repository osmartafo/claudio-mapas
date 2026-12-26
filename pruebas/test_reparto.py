"""Quién dibuja cada escena: la Mac las tomas de objetos, Railway los lugares con gente, y qué pasa si alguien falla."""
from pruebas import _entorno  # noqa: F401
from pruebas._entorno import Base
import os, types
from unittest import mock

from story import motor, taller, tres

GENTE, OBJETO = {"mundo": "calle"}, {"objetos": [1]}


class Reparto(Base):
    def correr(self, mac, falla_mac=False, errores=(), modelos=(GENTE, OBJETO, GENTE)):
        esc = [{"tipo": "3d", "modelo": dict(m), "_t0": i, "_t1": i + 1} for i, m in enumerate(modelos)]
        s = types.SimpleNamespace(escenas=esc, _resolver_catalogo=lambda: None, _sin_cuadros=mock.Mock())
        hechas, aqui, errores = set(), [], list(errores)

        def dibuja_mac(t, fps, aviso=None):
            if not falla_mac:
                hechas.update(c for _, _, c in t)
            return not falla_mac

        def dibuja_aqui(t, **k):
            aqui.append([os.path.basename(c)[-2:] for _, _, c in t])
            if errores:
                raise errores.pop(0)
            hechas.update(c for _, _, c in t)
        with mock.patch.object(taller, "conectada", return_value=mac), mock.patch.object(taller, "soportado", side_effect=lambda m: "objetos" in m), \
                mock.patch.object(taller, "dibujar", side_effect=dibuja_mac) as m, mock.patch.object(tres, "render_paralelo", side_effect=dibuja_aqui), \
                mock.patch.object(tres, "completa", side_effect=lambda c, d, f: c in hechas):
            motor.Short.preparar_3d(s, self.tmp)
        return m, aqui, [bool(e.get("_cuadros")) for e in esc]

    def test_cada_quien_dibuja_lo_suyo(self):
        m, aqui, listas = self.correr(True)
        self.assertEqual(len(m.call_args.args[0]), 1)
        self.assertEqual((aqui, listas), ([["00", "02"]], [True] * 3))

    def test_sin_mac_todo_aqui(self):
        m, aqui, listas = self.correr(False)
        m.assert_not_called()
        self.assertEqual((aqui, listas), ([["00", "01", "02"]], [True] * 3))

    def test_si_la_mac_falla_se_dibuja_aqui(self):
        for modelos in ((GENTE, OBJETO), (OBJETO, OBJETO)):
            self.assertTrue(all(self.correr(True, falla_mac=True, modelos=modelos)[2]))

    def test_trabada_se_repite_una_vez_pero_sin_tiempo_no(self):
        self.assertTrue(all(self.correr(False, errores=[TimeoutError("llevan 240 s sin avanzar")])[2]))
        _, aqui, _ = self.correr(False, errores=[TimeoutError("llevan 240 s sin avanzar")] * 3)
        self.assertEqual(len(aqui), 2)
        _, aqui, _ = self.correr(False, errores=[TimeoutError("tardaron más de 3600 s")])
        self.assertEqual(len(aqui), 1)
