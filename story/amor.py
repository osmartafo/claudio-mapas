"""Cortos de amor de STORY: letra grande con cámara continua, sin muñecos.

Por qué existe: los cortos de amor se apagaron el 16 de noviembre porque se veían mal. Los personajes 3D de líneas
facetadas no parecían 3D de verdad y un diálogo de amor vive en las caras, justo donde ese motor era más débil.
Este motor quita los personajes. La historia la cargan las frases, que son la parte que duele.

Cómo se ve
- Un solo lienzo oscuro y una sola cámara que viaja de frase en frase con un resorte casi crítico, sin cortes.
- Cada voz tiene su lado y su color. Quien empieza habla a la izquierda en marfil, la otra persona a la derecha en
  azul pálido y la voz en off va al centro. Así se entiende quién habla sin poner nombres.
- Las palabras entran subiendo desde su propia máscara justo cuando la voz las dice. Las frases anteriores se quedan
  en el mundo, apagadas, mientras la cámara sigue.
- Dos manchas de luz suaves (cálida y fría) respiran detrás según quién habla, con grano fino y viñeta.
- Al final la cámara baja a la reflexión, que entra palabra por palabra y se queda a leerse.

Solo usa numpy, Pillow y ffmpeg, así que corre igual en Railway sin tarjeta de video y tarda unos minutos.
"""
import math, os, re, subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FPS = 30
W, H = 1080, 1920
_FUENTES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fuentes")

FONDO = np.array([13, 12, 13], np.float32)
MARFIL = (244, 241, 234)
AZUL_PALIDO = (184, 205, 255)
CARMIN = (226, 84, 92)
CALIDA = np.array([255, 150, 77], np.float32)
FRIA = np.array([77, 139, 255], np.float32)

ANCHO_TEXTO = 860          # ancho máximo de un bloque de frase, en el mundo
MARGEN = 100               # distancia del borde para las voces de los lados
SEPARACION = 170           # espacio vertical entre frases
ANTICIPO = 0.13            # la cámara sale antes de cada frase para llegar cuando suena
RIGIDEZ, AMORTIGUA = 190.0, 25.0
ENTRADA = 0.5              # segundos que tarda una palabra en subir desde su máscara


def _fuente(nombre, tam):
    return ImageFont.truetype(os.path.join(_FUENTES, nombre), int(tam))


def _suave(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 4


def _tam_de(n_palabras):
    """Las frases cortas pegan más grandes. Un "Ya." llena la pantalla."""
    if n_palabras <= 2:
        return 270
    if n_palabras <= 4:
        return 210
    if n_palabras <= 7:
        return 172
    return 144


def _norm(p):
    return re.sub(r"[^\wáéíóúüñ]", "", str(p).lower())


class AmorLetra:
    """Misma forma que los otros motores: duracion, escenas, eventos(), render(), T_FIN y creditos."""

    def __init__(self, spec, voz):
        self.spec, self.voz = spec, voz
        self.genero = "amor"
        self.W, self.H = W, H
        self.escenas = []          # no hay escenas 3D que preparar
        self.creditos = []
        self.resaltar = {_norm(x) for r in spec.get("resaltar") or [] for x in str(r).split()} - {""}
        self._voces_lado()
        self._armar_lineas()
        self._armar_cierre()
        self._simular_camara()
        self._preparar_fondo()

    # ---------------- quién habla y de qué lado ----------------
    def _voces_lado(self):
        orden = []
        for ln in self.spec.get("lineas") or []:
            q = ln.get("quien", "narrador")
            if q != "narrador" and q not in orden:
                orden.append(q)
        self.lado = {"narrador": "centro"}
        self.color = {"narrador": MARFIL}
        self.luz = {"narrador": 0.5}
        for i, q in enumerate(orden):
            self.lado[q] = "izq" if i % 2 == 0 else "der"
            self.color[q] = MARFIL if i % 2 == 0 else AZUL_PALIDO
            self.luz[q] = 0.0 if i % 2 == 0 else 1.0   # 0 cálida, 1 fría

    # ---------------- frases en el mundo ----------------
    def _tiempos_por_linea(self, lineas):
        """Reparte las palabras de la voz entre las líneas del guion, en orden."""
        pal = list(self.voz.palabras)
        cuentas = [len(str(ln.get("texto", "")).split()) for ln in lineas]
        total = sum(cuentas)
        tiempos, i = [], 0
        for k, n in enumerate(cuentas):
            if total and len(pal) != total:  # la voz partió distinto: se reparte en proporción
                ini = round(sum(cuentas[:k]) * len(pal) / total)
                fin = round(sum(cuentas[:k + 1]) * len(pal) / total)
            else:
                ini, fin = i, i + n
            i = fin
            trozo = pal[ini:fin] or pal[max(0, ini - 1):ini] or [{"t0": 0.0, "t1": 0.3}]
            t0s = [w["t0"] for w in trozo]
            t1s = [w["t1"] for w in trozo]
            # cada palabra del texto toma el tiempo de la palabra de la voz que le toca
            tiempos.append([(t0s[min(len(t0s) - 1, j * len(t0s) // max(1, n))],
                             t1s[min(len(t1s) - 1, j * len(t1s) // max(1, n))]) for j in range(n)])
        return tiempos

    def _bloque(self, texto, tam, color, x_ancla, lado, y, tiempos, peso="ExtraBold"):
        f = _fuente(f"HelveticaNowDisplay-{peso}.ttf", tam)
        espacio = f.getlength(" ")
        palabras = str(texto).split()
        renglones, actual, ancho = [], [], 0.0
        for p in palabras:
            w = f.getlength(p)
            if actual and ancho + espacio + w > ANCHO_TEXTO:
                renglones.append((actual, ancho))
                actual, ancho = [], 0.0
            ancho = w if not actual else ancho + espacio + w
            actual.append(p)
        if actual:
            renglones.append((actual, ancho))
        alto_renglon = int(tam * 1.06)
        items, k = [], 0
        for r, (ps, ancho) in enumerate(renglones):
            if lado == "izq":
                x = x_ancla
            elif lado == "der":
                x = x_ancla - ancho
            else:
                x = x_ancla - ancho / 2
            for p in ps:
                col = CARMIN if _norm(p) in self.resaltar else color
                items.append({"img": self._sprite(p, f, col), "x": int(round(x)), "y": int(round(y + r * alto_renglon)),
                              "t0": tiempos[k][0] if k < len(tiempos) else tiempos[-1][0]})
                x += f.getlength(p) + espacio
                k += 1
        alto = alto_renglon * len(renglones)
        xs = [it["x"] for it in items] + [it["x"] + it["img"]["width"] for it in items]
        return items, (min(xs), y, max(xs), y + alto)

    @staticmethod
    def _sprite(p, f, color):
        caja = f.getbbox(p)
        asc, desc = f.getmetrics()
        img = Image.new("L", (int(caja[2]) + 8, asc + desc + 6), 0)
        ImageDraw.Draw(img).text((2, 2), p, font=f, fill=255)
        return {"a": img, "color": color, "width": img.width, "height": img.height}

    def _armar_lineas(self):
        lineas = [ln for ln in self.spec.get("lineas") or [] if str(ln.get("texto", "")).strip()]
        tiempos = self._tiempos_por_linea(lineas)
        self.bloques, y = [], 0
        for ln, tt in zip(lineas, tiempos):
            q = ln.get("quien", "narrador")
            lado = self.lado.get(q, "centro")
            n = len(str(ln["texto"]).split())
            tam = _tam_de(n)
            ancla = MARGEN if lado == "izq" else (W - MARGEN if lado == "der" else W / 2)
            items, caja = self._bloque(ln["texto"], tam, self.color.get(q, MARFIL), ancla, lado, y, tt)
            t0 = min(t for t, _ in tt) if tt else 0.0
            t1 = max(t for _, t in tt) if tt else t0 + 1
            self.bloques.append({"items": items, "caja": caja, "t0": t0, "t1": t1, "quien": q, "lado": lado})
            y = caja[3] + SEPARACION
        self.y_fin = y
        self.T_FIN = round((self.voz.duracion if self.bloques else 0.0) + 0.6, 3)

    def _armar_cierre(self):
        cz = self.spec.get("cierre") or {}
        texto = str(cz.get("texto") or "").strip()
        self.cierre = None
        if not texto:
            self.duracion = self.T_FIN + 2.5
            return
        palabras = texto.split()
        t, tt = self.T_FIN + 0.9, []
        for p in palabras:  # ritmo de lectura, con respiro al final de cada frase
            tt.append((t, t + 0.3))
            t += 0.42 if re.search(r"[.!?…]$", p) else 0.24
        items, caja = self._bloque(texto, 124, MARFIL, W / 2, "centro", self.y_fin + 220, tt, peso="Bold")
        # la cámara sale al terminar la voz, pero lo anterior se apaga hasta que entra la primera palabra de la reflexión
        self.cierre = {"items": items, "caja": caja, "t0": tt[0][0] if tt else self.T_FIN, "t1": t, "quien": "narrador",
                       "lado": "centro", "salida": self.T_FIN}
        self.duracion = round(t + 3.8, 3)

    # ---------------- cámara ----------------
    def _objetivos(self):
        """(segundo, x, y, zoom) a donde va la cámara. Cada frase centrada, un poco cargada hacia su lado."""
        objs = []
        todos = self.bloques + ([self.cierre] if self.cierre else [])
        for i, b in enumerate(todos):
            x0, y0, x1, y1 = b["caja"]
            cx = W / 2 + {"izq": -40, "der": 40}.get(b["lado"], 0)
            alto = y1 - y0
            z = 1.0 if alto < H * 0.45 else max(0.7, H * 0.45 / alto)
            if b is not self.cierre and len(b["items"]) <= 2:
                z *= 1.08   # los silencios cortos se ven de más cerca
            salida = b.get("salida", max(0.0, b["t0"] - ANTICIPO - (0.0 if i else b["t0"])))
            objs.append((salida, cx, (y0 + y1) / 2, z))
        return objs or [(0.0, W / 2, H / 2, 1.0)]

    def _simular_camara(self):
        objs = self._objetivos()
        sub = 8
        dt = 1.0 / (FPS * sub)
        n = int(self.duracion * FPS) + 2
        x, y, lz = objs[0][1], objs[0][2], math.log(objs[0][3])
        vx = vy = vz = 0.0
        k = 0
        self.cam = np.zeros((n * sub + 1, 3), np.float64)
        for i in range(n * sub + 1):
            t = i * dt
            while k + 1 < len(objs) and t >= objs[k + 1][0]:
                k += 1
            _, tx, ty, tz = objs[k]
            ax = RIGIDEZ * (tx - x) - AMORTIGUA * vx
            ay = RIGIDEZ * (ty - y) - AMORTIGUA * vy
            az = RIGIDEZ * (math.log(tz) - lz) - AMORTIGUA * vz
            vx += ax * dt; vy += ay * dt; vz += az * dt
            x += vx * dt; y += vy * dt; lz += vz * dt
            self.cam[i] = (x, y, lz)
        self._sub = sub

    def camara(self, t):
        """Cámara en el segundo t, con deriva lenta para que nada se congele en las pausas."""
        i = min(len(self.cam) - 1, max(0, int(round(t * FPS * self._sub))))
        x, y, lz = self.cam[i]
        z = math.exp(lz) * (1.0 + 0.035 * math.sin(t * 0.37) + 0.02 * math.sin(t * 0.91 + 1.3))
        y += 14 * math.sin(t * 0.53)
        x += 9 * math.sin(t * 0.41 + 0.7)
        return x, y, z

    def _velocidad(self, t):
        a = self.camara(t - 0.5 / FPS)
        b = self.camara(t + 0.5 / FPS)
        return math.hypot(b[0] - a[0], b[1] - a[1]) * b[2] + abs(b[2] - a[2]) * 900

    # ---------------- fondo ----------------
    def _preparar_fondo(self):
        rng = np.random.default_rng(int(abs(hash(self.spec.get("titulo", "amor")))) % 10000)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2)
        self.vineta = np.clip(1.0 - 0.55 * d ** 2.2, 0.25, 1.0)[..., None]
        self.granos = [rng.normal(0, 5.5, (H, W, 1)).astype(np.float32) for _ in range(6)]
        ly, lx = np.mgrid[0:H // 8, 0:W // 8].astype(np.float32)
        self._lx, self._ly = lx * 8, ly * 8
        # luz de quién habla en cada segundo, suavizada para que el cambio respire
        self._tluz = [(b["t0"], self.luz.get(b["quien"], 0.5)) for b in self.bloques]

    def _mezcla_luz(self, t):
        # suavizado simple: promedio en una ventana de 1.2 s
        m, n = 0.0, 0
        for dtt in (-0.6, -0.3, 0.0):
            w = 0.5
            for t0, l in self._tluz:
                if t + dtt >= t0 - 0.4:
                    w = l
            m += w; n += 1
        return m / n

    def _fondo(self, t, cx, cy, z):
        mix = self._mezcla_luz(t)
        color = CALIDA * (1 - mix) + FRIA * mix
        # dos manchas grandes que se mueven despacio, con paralaje contra la cámara
        a1x = W * 0.3 + 160 * math.sin(t * 0.21) - (cx - W / 2) * 0.08
        a1y = H * 0.35 + 220 * math.sin(t * 0.17 + 1) - (cy % 4000) * 0.02
        a2x = W * 0.75 + 140 * math.sin(t * 0.19 + 2)
        a2y = H * 0.72 + 180 * math.sin(t * 0.23 + 0.4)
        g1 = np.exp(-(((self._lx - a1x) / 520) ** 2 + ((self._ly - a1y) / 640) ** 2))
        g2 = np.exp(-(((self._lx - a2x) / 460) ** 2 + ((self._ly - a2y) / 560) ** 2))
        pequeno = (g1[..., None] * color * 0.20 + g2[..., None] * (CALIDA + FRIA - color) * 0.10)
        img = Image.fromarray(np.clip(pequeno, 0, 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)
        return FONDO + np.asarray(img, np.float32)

    # ---------------- letra ----------------
    def _capa_texto(self, t, cx, cy, z):
        """Arma la región visible del mundo a escala 1 y la lleva a pantalla con una sola transformación,
        así el movimiento es suave al subpíxel."""
        ancho, alto = int(W / z) + 4, int(H / z) + 4
        ox, oy = int(cx - ancho / 2), int(cy - alto / 2)
        alfa = Image.new("L", (ancho, alto), 0)
        color = np.zeros((alto, ancho, 3), np.float32)
        todos = self.bloques + ([self.cierre] if self.cierre else [])
        actual = None
        for b in todos:
            if t >= b["t0"] - 0.06:
                actual = b
        for b in todos:
            x0, y0, x1, y1 = b["caja"]
            if y1 < oy - 50 or y0 > oy + alto + 50 or x1 < ox - 50 or x0 > ox + ancho + 50:
                continue
            fuera = 0.26 if b is not actual else 1.0
            if b is self.cierre:
                fuera = 1.0
            if self.cierre is not None and actual is self.cierre and b is not self.cierre:
                fuera = 0.10 * max(0.0, 1 - (t - self.cierre["t0"]) / 1.2)
            for it in b["items"]:
                e = _suave((t - it["t0"] + 0.06) / ENTRADA)
                if e <= 0 or fuera <= 0:
                    continue
                s = it["img"]
                h = s["height"]
                off = int(round((1 - e) * h))
                if off >= h:
                    continue
                trozo = s["a"].crop((0, 0, s["width"], h - off))
                if fuera < 1:
                    trozo = trozo.point(lambda v, f=fuera: int(v * f))
                px, py = it["x"] - ox, it["y"] + off - oy
                alfa.paste(trozo, (px, py), trozo)
                # color del trozo
                yA, yB = max(0, py), min(alto, py + trozo.height)
                xA, xB = max(0, px), min(ancho, px + trozo.width)
                if yB > yA and xB > xA:
                    m = np.asarray(trozo, np.float32)[yA - py:yB - py, xA - px:xB - px, None] / 255.0
                    reg = color[yA:yB, xA:xB]
                    color[yA:yB, xA:xB] = reg * (1 - m) + np.array(s["color"], np.float32) * m
        # a pantalla: x_pantalla = (x_mundo - cx) * z + W/2
        inv = 1.0 / z
        a = (inv, 0, cx - W / 2 * inv - ox, 0, inv, cy - H / 2 * inv - oy)
        alfa_p = alfa.transform((W, H), Image.AFFINE, a, resample=Image.BILINEAR)
        color_img = Image.fromarray(np.clip(color, 0, 255).astype(np.uint8))
        color_p = color_img.transform((W, H), Image.AFFINE, a, resample=Image.BILINEAR)
        return np.asarray(alfa_p, np.float32)[..., None] / 255.0, np.asarray(color_p, np.float32)

    def _marca(self, t):
        """El nombre del canal solo al final, chico y sin adornos."""
        a = _suave((t - (self.duracion - 2.6)) / 0.8)
        if a <= 0:
            return None
        f = _fuente("HelveticaNowDisplay-ExtraBold.ttf", 64)
        from . import marca
        img = Image.new("L", (W, 120), 0)
        d = ImageDraw.Draw(img)
        txt = marca.NOMBRE
        d.text(((W - f.getlength(txt)) / 2, 20), txt, font=f, fill=int(255 * a * 0.85))
        return img

    def dibujar(self, t, n=0):
        """Un cuadro RGB como arreglo de numpy."""
        cx, cy, z = self.camara(t)
        fondo = self._fondo(t, cx, cy, z)
        vel = self._velocidad(t)
        muestras = 1 if vel < 4 else int(min(14, max(3, vel / 5)))
        if muestras == 1:
            m, c = self._capa_texto(t, cx, cy, z)
        else:  # desenfoque de movimiento real: varias posiciones de cámara dentro del mismo cuadro
            m = np.zeros((H, W, 1), np.float32)
            c = np.zeros((H, W, 3), np.float32)
            for k in range(muestras):
                tk = t + (k / (muestras - 1) - 0.5) * 0.35 / FPS
                mk, ck = self._capa_texto(tk, *self.camara(tk))
                m += mk
                c += ck * mk
            c = c / np.maximum(m, 1e-4)
            m /= muestras
        img = fondo * (1 - m) + c * m
        img = img * self.vineta + self.granos[n % len(self.granos)]
        marca_img = self._marca(t)
        if marca_img is not None:
            a = np.asarray(marca_img, np.float32)[..., None] / 255.0
            y0 = H - 260
            img[y0:y0 + 120] = img[y0:y0 + 120] * (1 - a) + np.array(MARFIL, np.float32) * a
        return np.clip(img, 0, 255).astype(np.uint8)

    def eventos(self):
        """Pocos sonidos: un roce suave cuando cambia quien habla y al bajar a la reflexión."""
        ev, antes, ultimo = [], None, -99.0
        for b in self.bloques:
            if antes is not None and b["quien"] != antes and b["t0"] - ultimo >= 6.0:
                ev.append((max(0.0, b["t0"] - 0.05), "whoosh"))
                ultimo = b["t0"]
            antes = b["quien"]
        if self.cierre:
            ev.append((self.cierre["salida"] + 0.2, "whoosh"))
        return ev

    def render(self, salida, voz_mp3=None, musica_wav=None, progreso=None, sfx_wav=None):
        tmp = salida[:-4] + ".tmp.mp4"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", str(FPS), "-i", "-"]
        entradas = [p for p in (voz_mp3, musica_wav, sfx_wav) if p]
        for p in entradas:
            cmd += ["-i", p]
        if voz_mp3 and musica_wav:
            filtro = "[1:a]volume=1.0,asplit=2[vz1][vz2];[2:a]volume=0.26[mu];[mu][vz1]sidechaincompress=threshold=0.05:ratio=4:attack=20:release=400[mud]"
            if sfx_wav:
                filtro += ";[3:a]volume=0.18[fx];[vz2][mud][fx]amix=inputs=3:duration=longest:normalize=0"
            else:
                filtro += ";[vz2][mud]amix=inputs=2:duration=longest:normalize=0"
            cmd += ["-filter_complex", filtro + ",loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100[aud]", "-map", "0:v", "-map", "[aud]"]
        elif entradas:
            cmd += ["-filter_complex", "[1:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100[aud]", "-map", "0:v", "-map", "[aud]"]
        if entradas:
            cmd += ["-c:a", "aac", "-b:a", "192k"]
        cmd += ["-t", f"{self.duracion:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "9M",
                "-bufsize", "16M", "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp]
        pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        total = int(self.duracion * FPS)
        try:
            for n in range(total):
                if progreso and n % 150 == 0:
                    progreso(n / total)
                pr.stdin.write(self.dibujar(n / FPS, n).tobytes())
        finally:
            pr.stdin.close()
        if pr.wait() != 0:
            raise RuntimeError("ffmpeg falló al renderizar el corto de amor")
        os.replace(tmp, salida)
        return salida
