"""tres.py: una escena 3D trabada no deja la cola tomada (error #6 de docs/auditoria.md)."""
from pruebas import _entorno  # noqa: F401
from pruebas._entorno import Base
import os, time
from concurrent.futures import Future
from unittest import mock

from story import tres


class GrupoColgado:
    """Como ProcessPoolExecutor, pero sus trabajos nunca terminan (Chromium/WebGL trabado sin morir)."""
    def __init__(self, *a, **k):
        self.proc = mock.Mock()
        self._processes = {1: self.proc}
        self.apagado = []
        GrupoColgado.ultimo = self

    def submit(self, *a, **k):
        return Future()

    def shutdown(self, wait=True, cancel_futures=False):
        self.apagado.append(wait)


class Limite(Base):
    def test_vence_mata_los_navegadores_y_avisa(self):
        trabajos = [({"objetos": []}, 1.0, os.path.join(self.tmp, "escena3d_00"))]
        inicio = time.monotonic()
        with mock.patch.object(tres, "ProcessPoolExecutor", GrupoColgado), \
                mock.patch.dict(os.environ, {"STORY_3D_LIMITE": "0.3"}), self.assertRaises(TimeoutError):
            tres.render_paralelo(trabajos, fps=10)
        self.assertLess(time.monotonic() - inicio, 5)
        GrupoColgado.ultimo.proc.kill.assert_called_once()
        self.assertNotIn(True, GrupoColgado.ultimo.apagado, "esperar a un proceso colgado volvería a trabar el bot")

    def test_esperar_regresa_cuando_terminan(self):
        f = Future()
        f.set_result(True)
        self.assertTrue(tres._esperar([f], 5))

    def test_cada_cuadro_lleva_tiempo_limite_en_el_navegador(self):
        import inspect
        fuente = inspect.getsource(tres.render_escenas)
        self.assertIn("Promise.race([window.cuadro(u)", fuente)
        self.assertIn("set_default_timeout", fuente)
