#!/usr/bin/env python3
"""Taller de STORY en la Mac: pregunta a Railway si hay trabajo. Las tomas de objetos las dibuja en Blender y los guiones los
escribe con la sesión de Claude Code de esta Mac.

  python3 mac/taller_mac.py --conectar   guarda la dirección y la clave (la clave queda en el Llavero de macOS)
  python3 mac/taller_mac.py              se queda trabajando; se detiene con Control C
  python3 mac/taller_mac.py --probar     revisa que Blender, ffmpeg y la conexión estén bien

Solo usa lo que ya trae Python. La Mac siempre es la que llama; nadie puede entrar a ella por aquí. De Railway solo recibe datos
(medidas, colores, modelos 3D y el texto de lo que hay que escribir). Claude corre sin herramientas: solo puede contestar texto, no
puede abrir archivos, correr programas ni navegar.
"""
import getpass, json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
CASA = os.path.expanduser("~/Library/Application Support/STORY Taller")
CONFIG, MODELOS = os.path.join(CASA, "config.json"), os.path.join(CASA, "modelos")
LLAVERO = "story-taller"
# acabado de cine: resplandor en las luces y viñeta, sin grano. Se mezcla en RGB: en YUV la mezcla pinta todo de morado
ACABADO = ("format=gbrp,split[a][b];[b]curves=all='0/0 0.62/0 1/1',gblur=sigma=16[g];[a][g]blend=all_mode=screen:all_opacity=0.35,"
           "vignette=PI/5.2,format=yuv420p")
# El estudio corre programas de animación que manda el bot con la clave. Van encerrados: sin internet, solo escriben en su carpeta
# temporal y no pueden leer documentos, llaves ni sesiones de esta Mac.
JAULA = ('(version 1)(allow default)(deny network*)(allow network* (local unix-socket))(deny file-write*)(allow file-write* (subpath (param "TMP")) (subpath "/dev") (subpath (param "CACHE")))'
         '(deny file-read* (subpath (param "H1")) (subpath (param "H2")) (subpath (param "H3")) (subpath (param "H4")) (subpath (param "H5")) (subpath (param "H6")) (subpath (param "H7")))')
PRIVADO = ("Documents", "Desktop", "Downloads", ".ssh", ".claude", "Library/Keychains", "Library/Mobile Documents")



class SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # la clave no se manda a ningún otro sitio
        return None


_abrir = urllib.request.build_opener(SinRedireccion).open


def revisar_direccion(url):
    p = urllib.parse.urlparse(url if "://" in url else "https://" + url)
    if p.scheme != "https" and p.hostname not in ("127.0.0.1", "localhost"):
        raise ValueError("La dirección tiene que empezar con https")
    if not p.hostname or p.username:
        raise ValueError("Esa dirección no se entiende")
    return f"{p.scheme}://{p.netloc}"


def clave():
    if os.environ.get("STORY_TALLER_CLAVE"):
        return os.environ["STORY_TALLER_CLAVE"]
    r = subprocess.run(["security", "find-generic-password", "-s", LLAVERO, "-w"], capture_output=True, text=True)
    return r.stdout.strip()


def direccion():
    if os.environ.get("STORY_TALLER_URL"):
        return revisar_direccion(os.environ["STORY_TALLER_URL"])
    with open(CONFIG, encoding="utf-8") as f:
        return revisar_direccion(json.load(f)["url"])


def blender():
    for r in (os.environ.get("STORY_BLENDER"), "/Applications/Blender.app/Contents/MacOS/Blender", os.path.expanduser("~/Applications/Blender.app/Contents/MacOS/Blender"), shutil.which("blender")):
        if r and os.path.exists(r):
            return r


def ffmpeg():
    for r in (shutil.which("ffmpeg"), "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", os.path.expanduser("~/.local/bin/ffmpeg")):
        if r and os.path.exists(r):
            return r


def claude():
    for r in (os.environ.get("STORY_CLAUDE"), shutil.which("claude"), os.path.expanduser("~/.local/bin/claude"), "/opt/homebrew/bin/claude", "/usr/local/bin/claude"):
        if r and os.path.exists(r):
            return r


def redactar(sistema, pedido, limite=280):
    """Le pide un texto a Claude Code con la sesión del dueño. Sin herramientas, sin sus ajustes ni conectores y sin guardar la charla."""
    if not claude():
        raise RuntimeError("falta Claude Code")
    # con una llave de API en el ambiente cobraría de ahí en vez de usar la sesión
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "STORY_", "CLAUDE"))}
    with tempfile.TemporaryDirectory(prefix="story-") as d:
        ruta = os.path.join(d, "sistema.txt")
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(sistema)
        r = subprocess.run([claude(), "-p", "--model", os.environ.get("STORY_CLAUDE_MODELO", "sonnet"), "--tools", "", "--strict-mcp-config", "--setting-sources", "",
                            "--no-session-persistence", "--output-format", "json", "--system-prompt-file", ruta], input=pedido, cwd=d, env=ambiente, capture_output=True, text=True, timeout=limite)
    try:
        s = json.loads(r.stdout)
    except ValueError:
        raise RuntimeError("Claude no contestó: " + (r.stderr or r.stdout)[-200:]) from None
    if s.get("is_error") or not str(s.get("result") or "").strip():
        raise RuntimeError("Claude: " + str(s.get("result") or s.get("subtype"))[:200])
    return s["result"]


class Taller:
    def __init__(self, url, llave):
        self.url, self.llave = url, llave

    def pedir(self, metodo, ruta, datos=None, archivo=None, limite=60, tipo="video/mp4"):
        cab = {"X-Taller": self.llave, "X-Equipo": "Mac", "X-Puede": "estudio" if blender() and ffmpeg() else "texto"}
        if archivo:
            datos = open(archivo, "rb")
            cab["Content-Length"], cab["Content-Type"] = str(os.path.getsize(archivo)), tipo
        elif datos is not None:
            datos = json.dumps(datos).encode()
        try:
            return _abrir(urllib.request.Request(self.url + "/taller/" + ruta, data=datos, headers=cab, method=metodo), timeout=limite)
        finally:
            if archivo:
                datos.close()

    def json(self, *a, **k):
        with self.pedir(*a, **k) as r:
            return json.load(r)

    def modelo(self, nombre):
        if not re.fullmatch(r"[0-9a-f]{32}\.glb", nombre):
            raise ValueError("nombre de modelo raro")
        ruta = os.path.join(MODELOS, nombre)
        if not os.path.exists(ruta):
            os.makedirs(MODELOS, exist_ok=True)
            with self.pedir("GET", "modelo/" + nombre, limite=180) as r, open(ruta + ".tmp", "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            with open(ruta + ".tmp", "rb") as f:
                if f.read(4) != b"glTF":
                    raise ValueError("el modelo llegó dañado")
            os.replace(ruta + ".tmp", ruta)

    def hacer(self, t):
        ident = t["id"]
        if not re.fullmatch(r"[0-9a-f]{24}", ident) or not 1 <= int(t["cuadros"]) <= 1200 or not 1 <= int(t["fps"]) <= 60 or not (64 <= int(t["ancho"]) <= 2160 and 64 <= int(t["alto"]) <= 3840):
            raise ValueError("el trabajo trae números raros")
        tmp, proc, sigue = tempfile.mkdtemp(prefix="story-"), None, threading.Event()
        hechos = {"n": 0}

        def latido():
            while not sigue.wait(10):
                try:
                    if not self.json("POST", "avance/" + ident, {"hechos": hechos["n"]}, limite=20).get("sigue"):
                        hechos["cancelado"] = True
                        if proc:
                            proc.kill()
                        return
                except (OSError, ValueError):
                    pass  # un corte breve de internet no tira la escena
        threading.Thread(target=latido, daemon=True).start()
        try:
            for o in t["escena"].get("objetos") or []:
                if o.get("archivo"):
                    self.modelo(os.path.basename(o["archivo"]))
            receta = os.path.join(tmp, "trabajo.json")
            with open(receta, "w", encoding="utf-8") as f:
                json.dump(dict(t, modelos=MODELOS, muestras=int(os.environ.get("STORY_TALLER_MUESTRAS", "16"))), f)
            proc = subprocess.Popen([blender(), "-b", "--factory-startup", "--disable-autoexec", "--offline-mode", "--python-exit-code", "1", "--python",
                                     os.path.join(AQUI, "escena_blender.py"), "--", receta, os.path.join(tmp, "c")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            cola = []
            for linea in proc.stdout:
                m = re.match(r"CUADRO (\d+)/", linea)
                if m:
                    hechos["n"] = int(m.group(1))
                elif linea.strip():
                    cola = (cola + [linea.strip()])[-12:]
            if proc.wait() != 0:
                if hechos.get("cancelado"):
                    return "cancelada"
                raise RuntimeError("Blender: " + " | ".join(cola)[-400:])
            video = os.path.join(tmp, "v.mp4")
            subprocess.run([ffmpeg(), "-y", "-v", "error", "-nostdin", "-framerate", str(t["fps"]), "-start_number", "0", "-i", os.path.join(tmp, "c", "c%05d.jpg"), "-vf", ACABADO,
                            "-c:v", "libx264", "-preset", "medium", "-crf", "15", video], check=True, capture_output=True)
            sigue.set()  # la subida cuenta como avance: aquí ya no se late para no competir con ella
            self.json("PUT", "resultado/" + ident, archivo=video, limite=600)
            return "lista"
        finally:
            sigue.set()
            if proc and proc.poll() is None:
                proc.kill()
            shutil.rmtree(tmp, ignore_errors=True)

    def estudio(self, t):
        """Dibuja una escena completa del estudio y sube la imagen o el video."""
        if not re.fullmatch(r"[0-9a-f]{24}", t["id"]) or not all(re.fullmatch(r"[a-z][a-z0-9_]{0,40}\.py", n) for n in t["archivos"]) or t["principal"] not in t["archivos"]:
            raise ValueError("la escena trae nombres raros")
        cuadros, tmp, proc, sigue, hechos = [int(q) for q in t["cuadros"]], os.path.realpath(tempfile.mkdtemp(prefix="story-")), None, threading.Event(), {"n": 0}

        def latido():
            while not sigue.wait(10):
                try:
                    if not self.json("POST", "avance/" + t["id"], {"hechos": hechos["n"]}, limite=20).get("sigue") and proc:
                        hechos["cancelado"] = True
                        return proc.kill()
                except (OSError, ValueError):
                    pass
        threading.Thread(target=latido, daemon=True).start()
        try:
            for n, texto in t["archivos"].items():
                with open(os.path.join(tmp, n), "w", encoding="utf-8") as f:
                    f.write(texto)
            c = os.path.join(tmp, "c")
            os.makedirs(c)
            cache = os.path.realpath(subprocess.run(["getconf", "DARWIN_USER_CACHE_DIR"], capture_output=True, text=True).stdout.strip() or tmp)
            jaula = ["sandbox-exec", "-D", "TMP=" + tmp, "-D", "CACHE=" + cache]
            for i, p in enumerate(PRIVADO, 1):
                jaula += ["-D", f"H{i}=" + os.path.realpath(os.path.expanduser("~/" + p))]
            ambiente = {k: v for k, v in os.environ.items() if not k.startswith(("STORY_", "ANTHROPIC_", "CLAUDE"))}
            with open(os.path.join(tmp, "pedido.json"), "w", encoding="utf-8") as f:
                json.dump({"salida": c, "ancho": int(t["ancho"]), "alto": int(t["alto"]), "fps": int(t["fps"]), "cuadros": cuadros}, f)
            proc = subprocess.Popen(jaula + ["-p", JAULA, blender(), "-b", "--factory-startup", "--offline-mode", "--python-exit-code", "1", "--python", os.path.join(tmp, t["principal"]), "--",
                                             os.path.join(tmp, "pedido.json")], cwd=tmp, env=dict(ambiente, TMPDIR=tmp), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            cola = []
            for linea in proc.stdout:
                m = re.match(r"CUADRO (\d+)", linea)
                if m:
                    hechos["n"] = int(m.group(1))
                elif linea.strip():
                    cola = (cola + [linea.rstrip()[:300]])[-24:]
            if proc.wait() != 0:
                if hechos.get("cancelado"):
                    return "cancelada"
                raise RuntimeError("Blender:\n" + "\n".join(cola)[-3000:])
            fotos = sorted(os.listdir(c))
            if len(fotos) != len(cuadros):
                raise RuntimeError(f"salieron {len(fotos)} cuadros de {len(cuadros)}\n" + "\n".join(cola)[-2500:])
            sale, tipo = os.path.join(c, fotos[0]), "image/png"
            if len(fotos) > 1:
                sale, tipo = os.path.join(tmp, "v.mp4"), "video/mp4"
                for i, n in enumerate(fotos):
                    os.rename(os.path.join(c, n), os.path.join(c, f"x{i:05d}.png"))
                subprocess.run([ffmpeg(), "-y", "-v", "error", "-nostdin", "-framerate", str(int(t["fps"])), "-i", os.path.join(c, "x%05d.png"), "-c:v", "libx264", "-preset", "medium",
                                "-crf", "14", "-pix_fmt", "yuv420p", "-movflags", "+faststart", sale], check=True, capture_output=True)
            sigue.set()
            self.json("PUT", "estudio/" + t["id"], archivo=sale, limite=600, tipo=tipo)
            return "lista"
        finally:
            sigue.set()
            if proc and proc.poll() is None:
                proc.kill()
            shutil.rmtree(tmp, ignore_errors=True)

    def escribir(self, t):
        if not re.fullmatch(r"[0-9a-f]{24}", t["id"]):
            raise ValueError("el trabajo trae números raros")
        ini, texto = time.time(), ""
        try:
            texto = redactar(str(t["sistema"]), str(t["pedido"]))
            print(time.strftime("%H:%M"), f"guion escrito con Claude en {time.time() - ini:.0f} s", flush=True)
        except (OSError, RuntimeError, subprocess.SubprocessError) as err:  # vacío: Railway lo escribe con la API
            print(time.strftime("%H:%M"), "Claude no pudo:", str(err)[:200], flush=True)
        self.json("POST", "texto/" + t["id"], {"texto": texto}, limite=60)

    def trabajar(self, una_vez=False):
        espera = 3
        while True:
            t = None
            try:
                t = self.json("GET", "trabajo", limite=60)
                espera = 3
                if t and t.get("que") == "texto":
                    self.escribir(t)
                elif t and t.get("que") == "estudio":
                    ini = time.time()
                    print(time.strftime("%H:%M"), f"estudio: {len(t['cuadros'])} cuadros", flush=True)
                    print(time.strftime("%H:%M"), "estudio:", self.estudio(t), f"en {time.time() - ini:.0f} s", flush=True)
                elif t:
                    ini = time.time()
                    print(time.strftime("%H:%M"), f"dibujando una escena de {t['cuadros']} cuadros", flush=True)
                    print(time.strftime("%H:%M"), "escena", self.hacer(t), f"en {time.time() - ini:.0f} s", flush=True)
            except urllib.error.HTTPError as err:
                if err.code == 404 and not t:
                    print("Railway no reconoce la clave o el taller no está activado allá. Vuelvo a intentar en un minuto.", flush=True)
                    espera = 60
                else:
                    print("Railway contestó", err.code, flush=True)
                    self.avisar(t, f"respuesta {err.code}")
            except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError) as err:
                if t:
                    print("La escena falló:", str(err)[:300], flush=True)
                    self.avisar(t, str(err))
                else:
                    print("Sin conexión; vuelvo a intentar", flush=True)
                    espera = min(60, espera * 2)
            if una_vez and t:
                return
            time.sleep(0.2 if t else espera if espera > 3 else 1)

    def avisar(self, t, por):
        if t and t.get("id"):
            try:
                self.json("POST", "falla/" + str(t["id"]), {"por": por[:3000]}, limite=20)
            except (OSError, ValueError):
                pass


def de_la_carpeta():
    """La dirección del bot, si la carpeta ya la trae. No es secreta; la clave nunca viaja en la carpeta."""
    try:
        with open(os.path.join(AQUI, "direccion.txt"), encoding="utf-8") as f:
            return revisar_direccion(f.read().strip())
    except (OSError, ValueError):
        return ""


def conectar():
    url = de_la_carpeta() or revisar_direccion(input("Dirección del bot en Railway: ").strip())
    llave = getpass.getpass("Pega la clave y presiona Enter (no se ve al pegarla): ").strip()
    if len(llave) < 24:
        sys.exit("Esa clave está incompleta. Cópiala otra vez y vuelve a abrir el taller.")
    try:  # se prueba antes de guardarla
        Taller(url, llave).json("POST", "avance/" + "0" * 24, {"hechos": 0}, limite=30)
    except urllib.error.HTTPError as err:
        sys.exit("Railway no reconoce esa clave. Cópiala otra vez y vuelve a abrir el taller." if err.code == 404 else f"Railway contestó {err.code}. Intenta en unos minutos.")
    except (OSError, ValueError):
        sys.exit("No pude llegar al bot. Revisa el internet y vuelve a abrir el taller.")
    os.makedirs(CASA, exist_ok=True)
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump({"url": url}, f)
    # por la entrada estándar: así la clave no aparece en la lista de procesos
    orden = f'add-generic-password -U -a story -s {LLAVERO} -w "{llave}"\n' if re.fullmatch(r"[\w-]+", llave) else sys.exit("La clave trae caracteres que no van.")
    subprocess.run(["security", "-i"], input=orden, text=True, check=True, capture_output=True)
    print("Listo, quedó guardada.")


def revisar():
    """Qué tiene esta Mac, en palabras simples. False si no puede ayudar en nada."""
    escribe = False
    print("Revisando esta Mac", flush=True)
    if claude():
        try:
            escribe = bool(redactar("Contesta solo la palabra: listo", "¿Listo?", 90))
            print("  ✓ Claude contesta con tu sesión")
        except (OSError, RuntimeError, subprocess.SubprocessError) as err:
            print("  ✗ Claude está instalado pero no contesta. Abre Terminal, escribe claude e inicia sesión.\n   ", str(err)[:150])
    else:
        print("  ✗ Falta Claude Code. Se instala desde https://claude.com/claude-code")
    print("  ✓ Blender" if blender() else "  ✗ Falta Blender. Se baja de https://www.blender.org/download y se arrastra a Aplicaciones")
    print("  ✓ ffmpeg" if ffmpeg() else "  ✗ Falta ffmpeg. Con Homebrew se instala así: brew install ffmpeg", flush=True)
    dibuja = bool(blender() and ffmpeg())
    if escribe != dibuja:
        print("  Esta Mac solo va a", "escribir guiones." if escribe else "dibujar en Blender.", "Lo demás lo hace Railway.", flush=True)
    return escribe or dibuja


def main():
    if "--conectar" in sys.argv:
        return conectar()
    if "--probar" not in sys.argv and not revisar():
        sys.exit("Instala lo que falta y vuelve a abrir el taller.")
    if "--probar" not in sys.argv and not os.environ.get("STORY_TALLER_URL") and not (os.path.exists(CONFIG) and clave()):
        conectar()
    try:
        t = Taller(direccion(), clave())
    except (OSError, KeyError, ValueError) as err:
        sys.exit(f"Todavía no está conectado ({err}). Corre primero: python3 mac/taller_mac.py --conectar")
    if "--probar" in sys.argv:
        with _abrir(t.url + "/salud", timeout=30) as r:
            print("Railway contesta" if json.load(r).get("vivo") else "Railway contesta raro")
        return print("Blender:", blender(), "\nffmpeg:", ffmpeg(), "\nClaude:", claude() or "no está; los guiones se escriben con la API", "\nClave guardada:", "sí" if t.llave else "no")
    # mientras el taller esté abierto la Mac no se duerme sola (la pantalla sí se puede apagar)
    subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    print("Taller abierto. Déjalo así; se cierra con Control C.", flush=True)
    try:
        t.trabajar()
    except KeyboardInterrupt:
        print("\nTaller cerrado.")


if __name__ == "__main__":
    main()
