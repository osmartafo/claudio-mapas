"""ShortDiorama: el motor diorama con la misma interfaz que motor.Short, para que fabrica.py solo elija motor."""
import os

from . import render as R
from . import traductor


class ShortDiorama:
    motor = "diorama"

    def __init__(self, spec, voz, calidad=None):
        self.spec, self.voz = spec, voz
        self.avisos = []
        self.plan, escenas = traductor.traducir(spec, voz, self.avisos)
        self._poligonos = self.plan.pop("_poligonos")
        self.escenas = escenas
        for e in self.escenas:  # misma forma que Short.escenas
            if e.get("_broll") and isinstance(e.get("broll"), dict):
                e["broll"].setdefault("_ti", e["_t0"])
                e["broll"].setdefault("_tf", e["_t1"])
        self.duracion = self.plan["duracion"]
        self.T_FIN = self.plan["t_fin"]
        self.creditos = []
        self.calidad = R.perfil(calidad)["nombre"]
        for a in self.avisos:
            print("Aviso diorama:", a)

    def eventos(self):
        return traductor.eventos(self.escenas, self.spec, self.voz, self.T_FIN)

    def preparar_3d(self, carpeta, aviso=None):
        return None  # el diorama no tiene escenas 3D

    def trabajo(self, base, aviso=print):
        return R.preparar_trabajo(self.plan, self._poligonos, base, self.calidad, aviso=aviso)

    def render(self, salida, voz_mp3=None, musica_wav=None, progreso=None, sfx_wav=None):
        base = os.path.dirname(os.path.abspath(salida))
        trabajo = self.trabajo(base)
        bloques = R.renderizar(trabajo, self.calidad, progreso=progreso)
        R.unir(bloques, salida, self.duracion, voz_mp3=voz_mp3, musica_wav=musica_wav, sfx_wav=sfx_wav)
        if os.environ.get("STORY_DIORAMA_GUARDAR") != "1":  # los bloques solo sirven para reanudar
            import shutil
            shutil.rmtree(os.path.join(trabajo, "bloques"), ignore_errors=True)
        return salida

    def fotos(self, tiempos, carpeta, calidad=None):
        """Cuadros sueltos para revisar (dibuja en un proceso aparte con su propio OpenGL)."""
        import subprocess
        import sys
        cal = R.perfil(calidad or self.calidad)["nombre"]
        trabajo = R.preparar_trabajo(self.plan, self._poligonos, carpeta, cal)
        env = R.entorno_gl()
        env["PYTHONPATH"] = R.RAIZ + os.pathsep + env.get("PYTHONPATH", "")
        r = subprocess.run([sys.executable, "-m", "story.diorama.render", "cuadros", trabajo, cal, carpeta] + [str(t) for t in tiempos],
                           cwd=R.RAIZ, env=env, capture_output=True, text=True)
        R.cerrar_xvfb()
        if r.returncode != 0:
            raise RuntimeError(r.stderr[-2000:])
        return [l.split()[0] for l in r.stdout.splitlines() if l.strip()]
