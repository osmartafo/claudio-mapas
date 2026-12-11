"""Prueba de punta a punta del motor diorama, sin servicios de pago.

    python3 pruebas/diorama/correr_prueba.py cuadros rapida 0.5 6 14      # cuadros sueltos
    python3 pruebas/diorama/correr_prueba.py video rapida                  # video completo con audio
    python3 pruebas/diorama/correr_prueba.py medir rapida 5               # segundos por cuadro

Usa pruebas/diorama/spec_ejemplo.json, tiempos por palabra simulados, voz silenciosa y un tono suave como música.
Todo sale en pruebas/diorama/salida/ (ignorado por git).
"""
import json
import os
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
sys.path.insert(0, RAIZ)
sys.path.insert(0, AQUI)
SALIDA = os.path.join(AQUI, "salida")

from palabras_falsas import palabras  # noqa: E402
from story.diorama.tiempos import Voz  # noqa: E402
from story.diorama.motor import ShortDiorama  # noqa: E402


def armar(calidad):
    os.makedirs(SALIDA, exist_ok=True)
    spec = json.load(open(os.path.join(AQUI, "spec_ejemplo.json")))
    ruta = os.path.join(SALIDA, "palabras.json")
    json.dump(palabras(spec["guion"]), open(ruta, "w"), ensure_ascii=False)
    v = Voz.de_archivo(ruta)
    return spec, v, ShortDiorama(spec, v, calidad=calidad)


def audio(short, v):
    voz = os.path.join(SALIDA, "voz.mp3")
    mus = os.path.join(SALIDA, "musica.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=mono", "-t", f"{v.duracion:.2f}",
                    "-c:a", "libmp3lame", voz], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"sine=frequency=110:sample_rate=44100,volume=0.25", "-f", "lavfi", "-i", "sine=frequency=165:sample_rate=44100,volume=0.18",
                    "-filter_complex", "[0][1]amix=inputs=2,afade=t=in:d=2,tremolo=f=0.2:d=0.5", "-t", f"{short.duracion + 1:.2f}", mus], check=True)
    from story import sfx
    fx = os.path.join(SALIDA, "sfx.wav")
    sfx.componer(short.duracion, short.eventos(), fx)
    return voz, mus, fx


if __name__ == "__main__":
    modo, calidad = sys.argv[1], sys.argv[2]
    spec, v, short = armar(calidad)
    print("caja", short.plan["caja"], "res", short.plan["res"], "duración", short.duracion, "escenas", len(short.escenas))
    if modo == "cuadros":
        t0 = time.time()
        print("\n".join(short.fotos([float(x) for x in sys.argv[3:]], os.path.join(SALIDA, "cuadros"), calidad)))
        print(f"{time.time() - t0:.1f} s")
    elif modo == "video":
        voz, mus, fx = audio(short, v)
        t0 = time.time()
        salida = os.path.join(SALIDA, "prueba.mp4")
        short.render(salida, voz_mp3=voz, musica_wav=mus, sfx_wav=fx,
                     progreso=lambda f: print(f"  {f * 100:.0f} % ({time.time() - t0:.0f} s)", flush=True))
        print("listo", salida, f"{time.time() - t0:.1f} s")
    elif modo == "medir":
        # segundos por cuadro de UN proceso con N hilos de llvmpipe (por omisión 2: lo que tiene una máquina de 2 vCPU,
        # y también lo que hace cada trabajador cuando el render reparte 4 núcleos en 2 procesos de 2 hilos)
        from story.diorama import render as R
        n = int(sys.argv[3]) if len(sys.argv) > 3 else 6
        hilos = os.environ.get("HILOS", "2")
        trabajo = R.preparar_trabajo(short.plan, short._poligonos, SALIDA, R.perfil(calidad)["nombre"])
        env = R.entorno_gl()
        env["LP_NUM_THREADS"] = hilos
        env["PYTHONPATH"] = RAIZ
        ts = [round(short.duracion * (i + 0.5) / (n + 1), 2) for i in range(n)]  # repartidos, sin la tarjeta final
        t0 = time.time()
        r = subprocess.run([sys.executable, "-m", "story.diorama.render", "cuadros", trabajo, calidad, os.path.join(SALIDA, "medir")]
                           + [str(t) for t in ts], cwd=RAIZ, env=env, capture_output=True, text=True)
        R.cerrar_xvfb()
        if r.returncode:
            sys.exit(r.stderr[-3000:])
        seg = [float(l.split()[1]) for l in r.stdout.splitlines() if l.strip()]
        media = sum(seg[1:]) / max(1, len(seg) - 1)  # el primero carga texturas
        print(f"{calidad} hilos={hilos} cuadros={seg} media={media:.2f} s/cuadro total={time.time() - t0:.1f} s")
