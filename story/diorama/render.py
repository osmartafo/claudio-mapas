"""Render del diorama en paralelo y reanudable.

El video se parte en bloques de cuadros (1 s cada uno). Varios procesos (uno por cada par de núcleos, o
STORY_PROCESOS) toman bloques libres con un archivo de candado, dibujan sus cuadros y los guardan como un pedacito
de video. Un bloque terminado es un archivo .mp4 que ya no se vuelve a dibujar, así que si el render se corta
(reinicio de Railway, error, falta de memoria) la siguiente llamada sigue desde el último bloque completo.
Al final los pedacitos se pegan sin recomprimir y se mezcla el audio igual que el motor clásico.

Perfiles (STORY_CALIDAD):
  rapida   720x1280 interno, 4 subcuadros, celdas de 6 px, reescalado lanczos a 1080x1920 y grano encima
  normal   864x1536 interno, 8 subcuadros, celdas de 4 px
  maxima   1080x1920 interno, 14 subcuadros, celdas de 3 px (lo de la skill)
"""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W_FINAL, H_FINAL = 1080, 1920
BLOQUE = 30

PERFILES = {
    "rapida": dict(W=720, H=1280, samples=4, malla=1600, detalle=6.0),
    "normal": dict(W=864, H=1536, samples=8, malla=2000, detalle=4.0),
    "maxima": dict(W=1080, H=1920, samples=14, malla=2400, detalle=3.0),
}


def perfil(nombre=None):
    n = (nombre or os.environ.get("STORY_CALIDAD") or "rapida").lower()
    p = dict(PERFILES.get(n, PERFILES["rapida"]))
    p["nombre"] = n if n in PERFILES else "rapida"
    if os.environ.get("SAMPLES"):
        p["samples"] = int(os.environ["SAMPLES"])
    return p


def nucleos():
    try:
        return len(os.sched_getaffinity(0))
    except Exception:
        return os.cpu_count() or 2


def reparto():
    """(procesos, hilos de llvmpipe por proceso). Por defecto un proceso por cada 2 núcleos."""
    n = nucleos()
    p = int(os.environ.get("STORY_PROCESOS") or max(1, n // 2))
    return max(1, p), max(1, n // max(1, p))


# ---------------- contexto gráfico para los procesos ----------------
_xvfb = None


def _probar_egl():
    codigo = "import moderngl; c = moderngl.create_standalone_context(require=330, backend='egl'); print(c.info['GL_RENDERER'])"
    try:
        r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=60)
        return r.returncode == 0
    except Exception:
        return False


def entorno_gl():
    """Variables de entorno para que los procesos tengan OpenGL: el DISPLAY que ya hay, EGL sin pantalla
    (Mesa llvmpipe) o un Xvfb propio de 64x64 que se cierra al terminar."""
    global _xvfb
    env = dict(os.environ)
    if sys.platform == "darwin":  # en Mac OpenGL funciona sin pantalla virtual (sirve para probar fuera de Railway)
        return env
    if os.environ.get("STORY_GL") == "egl" or (not os.environ.get("DISPLAY") and _probar_egl()):
        env["STORY_GL"] = "egl"
        env.pop("DISPLAY", None)
        return env
    if os.environ.get("DISPLAY"):
        return env
    if _xvfb is None or _xvfb[0].poll() is not None:
        if not shutil.which("Xvfb"):
            raise RuntimeError("no hay EGL ni Xvfb para dibujar el diorama")
        n = 90 + os.getpid() % 200
        while os.path.exists(f"/tmp/.X{n}-lock"):
            n += 1
        pr = subprocess.Popen(["Xvfb", f":{n}", "-screen", "0", "64x64x24", "-nolisten", "tcp"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)
        _xvfb = (pr, f":{n}")
    env["DISPLAY"] = _xvfb[1]
    env["STORY_GL"] = "glx"
    return env


def cerrar_xvfb():
    global _xvfb
    if _xvfb is not None:
        try:
            _xvfb[0].terminate()
            _xvfb[0].wait(timeout=5)
        except Exception:
            pass
        _xvfb = None


# ---------------- grano a la resolución final ----------------
def granos(n=6, amp=2.6, semilla=11):
    rng = np.random.default_rng(semilla)
    return [rng.normal(0, amp, (H_FINAL, W_FINAL, 1)).astype(np.int16) for _ in range(n)]


# ---------------- trabajador ----------------
class Dibujante:
    """Arma un cuadro final (relieve + reescalado + grano + textos). Vive dentro de un proceso de render."""

    def __init__(self, trabajo, prf):
        from PIL import Image
        from .escena import Escena
        from .texto import Capa
        self.Image = Image
        plan = json.load(open(os.path.join(trabajo, "plan.json")))
        rutas = json.load(open(os.path.join(trabajo, "rutas.json")))
        self.plan, self.prf = plan, prf
        self.escena = Escena(plan, rutas["relieve"], rutas["video"], prf["W"], prf["H"], prf["samples"], prf["malla"], detalle=prf["detalle"])
        self.capa = Capa(plan, self.escena.marco, self.escena.cam, W_FINAL, H_FINAL)
        self.capa._altura = (np.load(os.path.join(rutas["relieve"], "height.npy")), plan["caja"])
        self.granos = granos()

    def cuadro(self, n):
        t = n / self.plan["fps"]
        img = self.escena.render(t)
        if img.shape[1] != W_FINAL:
            img = np.asarray(self.Image.fromarray(img).resize((W_FINAL, H_FINAL), self.Image.LANCZOS))
        g = self.granos[n % len(self.granos)]
        img = np.clip(img.astype(np.int16) + g, 0, 255).astype(np.uint8)
        return self.capa.componer(img, t)


def _tomar(trabajo, k):
    try:
        fd = os.open(os.path.join(trabajo, "bloques", f"b{k:05d}.lock"), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
        return True
    except FileExistsError:
        return False


def trabajar(trabajo, nombre_perfil):
    prf = perfil(nombre_perfil)
    plan = json.load(open(os.path.join(trabajo, "plan.json")))
    total = int(round(plan["duracion"] * plan["fps"]))
    bloques = (total + BLOQUE - 1) // BLOQUE
    d = None
    for k in range(bloques):
        destino = os.path.join(trabajo, "bloques", f"b{k:05d}.mp4")
        if os.path.exists(destino) or not _tomar(trabajo, k):
            continue
        if d is None:
            d = Dibujante(trabajo, prf)
        tmp = destino[:-4] + f".{os.getpid()}.tmp.mp4"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W_FINAL}x{H_FINAL}",
               "-r", str(plan["fps"]), "-i", "-", "-c:v", "libx264", "-preset", "fast", "-crf", "21",
               "-maxrate", "8M", "-bufsize", "16M", "-threads", "2",  # mismo techo que motor.Short: el video cabe en Telegram
               "-pix_fmt", "yuv420p", "-g", str(BLOQUE), tmp]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        t0 = time.time()
        try:
            for n in range(k * BLOQUE, min(total, (k + 1) * BLOQUE)):
                ff.stdin.write(d.cuadro(n).tobytes())
            ff.stdin.close()
            if ff.wait() != 0:
                raise RuntimeError(f"ffmpeg falló en el bloque {k}")
            os.replace(tmp, destino)
        finally:  # si un cuadro truena, ffmpeg no se queda vivo ni deja el pedazo a medias
            if ff.poll() is None:
                ff.kill()
            try:
                ff.stdin.close()
            except OSError:
                pass
            ff.wait()
            if os.path.exists(tmp):
                os.remove(tmp)
        n_cuadros = min(total, (k + 1) * BLOQUE) - k * BLOQUE
        with open(os.path.join(trabajo, "tiempos.log"), "a") as f:
            f.write(f"{k} {n_cuadros} {time.time() - t0:.2f} {os.getpid()}\n")


def cuadros_fijos(trabajo, nombre_perfil, tiempos, carpeta):
    """Cuadros sueltos en JPG (para revisar), dentro del proceso actual."""
    d = Dibujante(trabajo, perfil(nombre_perfil))
    os.makedirs(carpeta, exist_ok=True)
    rutas = []
    for t in tiempos:
        t0 = time.time()
        n = int(round(float(t) * d.plan["fps"]))
        img = d.cuadro(n)
        r = os.path.join(carpeta, f"{d.prf['nombre']}_{float(t):06.2f}.jpg")
        img.save(r, quality=92)
        rutas.append((r, time.time() - t0))
    return rutas


# ---------------- coordinador ----------------
def preparar_trabajo(plan, poligonos, base, nombre_perfil, aviso=print):
    from . import preparar
    limpio = {k: v for k, v in plan.items() if not k.startswith("_") and k != "avisos"}
    clave = hashlib.sha1((json.dumps(limpio, sort_keys=True, ensure_ascii=False) + nombre_perfil + "v1").encode()).hexdigest()[:12]
    trabajo = os.path.join(base, f"diorama_{clave}")
    os.makedirs(os.path.join(trabajo, "bloques"), exist_ok=True)
    if not os.path.exists(os.path.join(trabajo, "rutas.json")):
        relieve = preparar.preparar_relieve(limpio, aviso=aviso)
        video = preparar.preparar_video(limpio, poligonos, relieve, os.path.join(trabajo, "datos"))
        json.dump(limpio, open(os.path.join(trabajo, "plan.json"), "w"), ensure_ascii=False)
        json.dump(dict(relieve=relieve, video=video), open(os.path.join(trabajo, "rutas.json"), "w"))
    return trabajo


def renderizar(trabajo, nombre_perfil, progreso=None, aviso=print):
    """Dibuja todos los bloques que falten con varios procesos. Regresa la lista de bloques en orden."""
    plan = json.load(open(os.path.join(trabajo, "plan.json")))
    total = int(round(plan["duracion"] * plan["fps"]))
    bloques = (total + BLOQUE - 1) // BLOQUE
    for f in glob.glob(os.path.join(trabajo, "bloques", "*.lock")) + glob.glob(os.path.join(trabajo, "bloques", "*.tmp.mp4")):
        os.remove(f)  # candados y pedazos de un render anterior que se cortó
    hechos = lambda: len(glob.glob(os.path.join(trabajo, "bloques", "b*[0-9].mp4")))
    if hechos() < bloques:
        aviso(f"diorama: {bloques - hechos()} de {bloques} bloques por dibujar")
    for intento in range(2):
        if hechos() >= bloques:
            break
        procesos, hilos = reparto()
        env = entorno_gl()
        env["LP_NUM_THREADS"] = str(hilos)
        env["PYTHONPATH"] = RAIZ + os.pathsep + env.get("PYTHONPATH", "")
        prs = [subprocess.Popen([sys.executable, "-m", "story.diorama.render", "trabajar", trabajo, nombre_perfil], cwd=RAIZ, env=env)
               for _ in range(min(procesos, bloques - hechos()))]
        try:
            while any(p.poll() is None for p in prs):
                if progreso:
                    progreso(hechos() / bloques)
                time.sleep(2)
        finally:
            for p in prs:
                if p.poll() is None:
                    p.terminate()
        for f in glob.glob(os.path.join(trabajo, "bloques", "*.lock")):
            if not os.path.exists(f[:-5] + ".mp4"):
                os.remove(f)
    cerrar_xvfb()
    if hechos() < bloques:
        raise RuntimeError(f"el diorama quedó incompleto ({hechos()} de {bloques} bloques)")
    if progreso:
        progreso(1.0)
    return [os.path.join(trabajo, "bloques", f"b{k:05d}.mp4") for k in range(bloques)]


def unir(bloques, salida, duracion, voz_mp3=None, musica_wav=None, sfx_wav=None):
    """Pega los bloques sin recomprimir y mezcla voz, música y efectos con la misma cadena que Short.render."""
    lista = salida[:-4] + ".bloques.txt"
    with open(lista, "w") as f:
        for b in bloques:
            f.write(f"file '{os.path.abspath(b)}'\n")
    tmp = salida[:-4] + ".tmp.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lista]
    if voz_mp3:
        cmd += ["-i", voz_mp3]
    if musica_wav:
        cmd += ["-i", musica_wav]
    if voz_mp3 and musica_wav and sfx_wav:
        cmd += ["-i", sfx_wav, "-filter_complex", "[1:a]volume=1.0,asplit=2[vz1][vz2];[2:a]volume=0.22[mu];[mu][vz1]sidechaincompress=threshold=0.05:ratio=4:attack=20:release=400[mud];[3:a]volume=0.32[fx];[vz2][mud][fx]amix=inputs=3:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100[aud]",
                "-map", "0:v", "-map", "[aud]"]
    elif voz_mp3 and musica_wav:
        cmd += ["-filter_complex", "[1:a]volume=1.0,asplit=2[vz1][vz2];[2:a]volume=0.22[mu];[mu][vz1]sidechaincompress=threshold=0.05:ratio=4:attack=20:release=400[mud];[vz2][mud]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100[aud]",
                "-map", "0:v", "-map", "[aud]"]
    elif voz_mp3 or musica_wav:
        cmd += ["-map", "0:v", "-map", "1:a"]
    if voz_mp3 or musica_wav:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    cmd += ["-t", f"{duracion:.2f}", "-c:v", "copy", "-movflags", "+faststart", tmp]
    r = subprocess.run(cmd)
    os.remove(lista)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg falló al unir el diorama")
    os.replace(tmp, salida)
    return salida


if __name__ == "__main__":
    if sys.argv[1] == "trabajar":
        trabajar(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "cuadros":  # python -m story.diorama.render cuadros TRABAJO PERFIL CARPETA t1 t2 ...
        for r, s in cuadros_fijos(sys.argv[2], sys.argv[3], sys.argv[5:], sys.argv[4]):
            print(r, f"{s:.2f} s", flush=True)
