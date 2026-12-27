"""El bot no debe creerse los 48 núcleos del servidor de Railway: así se cayó el 27 de diciembre de 2026."""
import os, unittest
from unittest import mock

from story import maquina


class Maquina(unittest.TestCase):
    def con(self, nucleos, cpu, memoria, **env):
        archivos = {"/sys/fs/cgroup/cpu.max": cpu.split(), "/sys/fs/cgroup/memory.max": memoria.split()}
        return (mock.patch.object(maquina.os, "sched_getaffinity", lambda _: set(range(nucleos)), create=True),
                mock.patch.object(maquina, "_lee", lambda r: archivos[r]), mock.patch.dict(os.environ, env))

    def prueba(self, esperado, *a, **env):
        from story.diorama import render
        x, y, z = self.con(*a, **env)
        with x, y, z:
            os.environ.pop("STORY_PROCESOS", None)
            self.assertEqual(render.reparto(), esperado)

    def test_railway(self):
        self.prueba((4, 2), 48, "800000 100000", str(8 * 1024 ** 3))

    def test_sin_limite_declarado_tampoco_se_desboca(self):
        self.prueba((4, 2), 48, "max 100000", "max")

    def test_con_poca_memoria_dibuja_menos_a_la_vez(self):
        self.prueba((1, 8), 48, "800000 100000", str(3 * 1024 ** 3))

    def test_maquina_chica(self):
        self.prueba((1, 2), 2, "max 100000", "max")

    def test_los_dibujantes_no_abren_un_hilo_por_nucleo(self):
        for f in ("story/diorama/render.py", "Dockerfile"):
            self.assertIn("OPENBLAS_NUM_THREADS", open(f, encoding="utf-8").read())
        self.assertNotIn("grano", open("story/diorama/render.py", encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
