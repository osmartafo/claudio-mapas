"""Todo lo que va encima del relieve, a la resolución final (1080x1920), con PIL:
texto grande que sube desde su máscara, etiquetas y pines amarrados al mapa, subtítulos, barras de cine,
marca de agua y la tarjeta final de STORY (misma composición que identidad.tarjeta_final, sin depender de skia)."""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import traductor as T
from .camara import proyectar, factor_exag

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.environ.get("REPO", RAIZ)
FUENTES = os.path.join(REPO, "assets", "fuentes")
MARCA = os.path.join(REPO, "assets", "marca")

NEGRO = (10, 10, 12)
ORO_ID = (201, 162, 74)
ORO_CLARO_ID = (230, 199, 122)
HUMO = (141, 135, 150)
ACENTO_MAPAS = (111, 184, 156)
TINTE_MAPAS = (11, 34, 25)
SOMBRA = (6, 6, 8)
BARRA = 150

_f = {}


def fnt(nombre, tam):
    k = (nombre, int(round(tam)))
    if k not in _f:
        _f[k] = ImageFont.truetype(os.path.join(FUENTES, f"{nombre}.ttf"), int(round(tam)))
    return _f[k]


def _sale(x):  # ease out quart
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 4


def _entra(x):  # ease in cubic
    x = min(max(x, 0.0), 1.0)
    return x ** 3


def _rampa(t, t0, d):
    x = min(max((t - t0) / d, 0.0), 1.0)
    return x * x * (3 - 2 * x)


class Capa:
    def __init__(self, plan, marco, camara, W=1080, H=1920, subtitulos=True):
        self.plan, self.marco, self.cam = plan, marco, camara
        self.W, self.H = W, H
        self.k = W / 1080
        self.subtitulos = subtitulos
        self._cache = {}
        self._grupos = self._agrupar(plan.get("palabras") or [])
        self._altura = None
        self._fondo_final = None
        self._marca = self._img("story_marca_de_agua", int(100 * self.k))

    # ---------- utilidades ----------
    def _img(self, nombre, lado=None, ancho=None):
        ruta = os.path.join(MARCA, nombre + ".png")
        if not os.path.exists(ruta):
            return None
        im = Image.open(ruta).convert("RGBA")
        if lado:
            im = im.resize((lado, lado), Image.LANCZOS)
        elif ancho:
            im = im.resize((ancho, int(ancho * im.height / im.width)), Image.LANCZOS)
        return im

    def linea(self, s, peso, tam, track):
        """Máscara de una línea con tracking, y su sombra suave ya desenfocada (con margen)."""
        k = (s, peso, int(tam), track)
        if k in self._cache:
            return self._cache[k]
        f = fnt(peso if peso.startswith(("Helvetica", "DM", "IBM")) else f"HelveticaNowDisplay-{peso}", tam)
        asc, desc = f.getmetrics()
        w = int(sum(f.getlength(ch) for ch in s) + track * tam * max(0, len(s) - 1) + tam * 0.25)
        h = asc + desc
        m = Image.new("L", (max(1, w), h), 0)
        d = ImageDraw.Draw(m)
        x = 0.0
        for ch in s:
            d.text((x, 0), ch, font=f, fill=255)
            x += f.getlength(ch) + track * tam
        r = max(6, int(tam * 0.22))
        sh = Image.new("L", (w + 4 * r, h + 4 * r), 0)
        sh.paste(m, (2 * r, 2 * r))
        sh = sh.resize((max(1, sh.width // 4), max(1, sh.height // 4)), Image.BILINEAR).filter(ImageFilter.GaussianBlur(r / 4))
        sh = sh.resize((w + 4 * r, h + 4 * r), Image.BILINEAR)
        self._cache[k] = (m, sh, r, asc)
        if len(self._cache) > 400:
            self._cache.pop(next(iter(self._cache)))
        return self._cache[k]

    def sube(self, base, s, peso, tam, color, x, y, entra, sale, t, track=T.TRACK, alfa_sombra=0.62, retraso=0.0):
        """Una línea que entra subiendo desde su máscara y sale subiendo. (x, y) es la esquina de su ventana."""
        if t < entra + retraso - 0.01 or t > sale + 0.1:
            return
        m, sh, r, asc = self.linea(s, peso, tam, track)
        hh = m.height
        e = _sale((t - entra - retraso) / 0.55)
        dy = (1 - e) * hh * 1.04
        if t > sale - 0.34:  # sale subiendo y termina justo en el corte, antes de que entre lo siguiente
            dy -= _entra((t - (sale - 0.34) - retraso * 0.4) / 0.3) * hh * 1.06
        oy = int(round(dy))
        if abs(oy) >= hh:
            return
        x, y = int(round(x)), int(round(y))
        # parte visible de la línea dentro de su ventana [y, y + hh)
        src0, src1 = max(0, -oy), min(hh, hh - oy)
        if src1 <= src0:
            return
        pieza = m.crop((0, src0, m.width, src1))
        dst_y = y + src0 + oy
        vis = (src1 - src0) / hh
        if alfa_sombra > 0:
            a = alfa_sombra * min(1.0, e * 1.2) * (vis ** 0.5)
            sp = sh.crop((0, src0, sh.width, src1 + 4 * r)).point(lambda v: int(v * a))
            base.paste(SOMBRA, (x - 2 * r, dst_y - 2 * r + int(tam * 0.04)), sp)
        base.paste(tuple(color), (x, dst_y), pieza)

    # ---------- textos grandes ----------
    def _textos(self, base, t):
        for it in self.plan.get("textos") or []:
            if t < it["entra"] - 0.05 or t > it["sale"] + 0.6:
                continue
            lineas = it["lineas"]
            if it.get("cuenta_desde") and t < it["entra"] + 0.9:
                a0, a1 = int(it["cuenta_desde"][:4]), int(lineas[0][:4])
                x = min(max((t - it["entra"]) / 0.9, 0), 1)
                k = 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2
                lineas = [str(round(a0 + (a1 - a0) * k))]
            tam = it["tam"] * self.k
            lh = int(tam * (0.98 if it["tipo"] != "año" else 0.92))
            for i, s in enumerate(lineas):
                self.sube(base, s, it["peso"], tam, it["color"], it["x"] * self.k, it["y"] * self.k + i * lh, it["entra"], it["sale"], t,
                          retraso=0.07 * i)

    # ---------- etiquetas y pines amarrados al relieve ----------
    def altura(self, lon, lat):
        if self._altura is None:
            return 0.0
        hgt, caja = self._altura
        lon0, lon1, lat0, lat1 = caja
        H, W = hgt.shape
        x = int(min(max((lon - lon0) / (lon1 - lon0) * W, 0), W - 1))
        y = int(min(max((lat1 - lat) / (lat1 - lat0) * H, 0), H - 1))
        return max(float(hgt[y, x]), 0.0)

    def _punto(self, t, lon, lat):
        e = self.cam.en(t)
        h = self.altura(lon, lat) * factor_exag(self.plan.get("exag", 22), e[2])
        p = proyectar(self.marco, e, self.W, self.H, lon, lat, h)
        if p is None:
            return None
        x, y = p
        if not (-self.W * 0.2 < x < self.W * 1.2 and 0 < y < self.H):
            return None
        return x, y

    def _marcas(self, base, t):
        k = self.k
        capa = None
        for tipo, lista in (("etiqueta", self.plan.get("etiquetas") or []), ("pin", self.plan.get("pines") or [])):
            for it in lista:
                if t < it["entra"] - 0.05 or t > it["sale"] + 0.6:
                    continue
                p = self._punto(t, *it["lugar"])
                if p is None:
                    continue
                x, y = p
                a = _rampa(t, it["entra"], 0.25) * (1 - _rampa(t, it["sale"], 0.4))
                if a <= 0.01:
                    continue
                if capa is None:
                    capa = Image.new("RGBA", base.size, (0, 0, 0, 0))
                d = ImageDraw.Draw(capa)
                if tipo == "pin":
                    pul = ((t - it["entra"]) % 1.8) / 1.8
                    R = (14 + 60 * pul) * k
                    d.ellipse([x - R, y - R, x + R, y + R], outline=T.ORO + (int(200 * (1 - pul) * a),), width=max(2, int(3 * k)))
                    r = 13 * k
                    d.ellipse([x - r - 4 * k, y - r - 4 * k, x + r + 4 * k, y + r + 4 * k], fill=(8, 8, 10, int(150 * a)))
                    d.ellipse([x - r, y - r, x + r, y + r], fill=T.ORO_CLARO + (int(255 * a),))
                else:
                    r = 9 * k
                    d.polygon([(x, y - r), (x + r, y), (x, y + r), (x - r, y)], fill=T.ORO_CLARO + (int(255 * a),))
                if it.get("texto"):
                    s = it["texto"].upper()
                    tam = 50 * k
                    m, _, _, _ = self.linea(s, "Bold", tam, 0.06)
                    w = m.width
                    xl = min(max(x - w / 2, 70 * k), self.W - 70 * k - w)
                    yl = min(max(y - (34 * k if tipo == "etiqueta" else 40 * k) - m.height, 260 * k), self.H - 480 * k)
                    self.sube(base, s, "Bold", tam, T.CREMA, xl, yl, it["entra"], it["sale"], t, track=0.06, alfa_sombra=0.8)
        if capa is not None:
            base.paste(capa, (0, 0), capa)

    # ---------- subtítulos ----------
    @staticmethod
    def _agrupar(pal):
        grupos, act = [], []
        for w in pal:
            act.append(w)
            if len(act) >= 4 or len(" ".join(x["p"] for x in act)) > 20 or w["p"][-1:] in ",.:?!;":
                grupos.append(act)
                act = []
        if act:
            grupos.append(act)
        return grupos

    def _subs(self, base, t):
        if not self.subtitulos or t >= self.plan["t_fin"]:
            return
        for i, g in enumerate(self._grupos):
            fin = self._grupos[i + 1][0]["t0"] if i + 1 < len(self._grupos) else g[-1]["t1"] + 0.6
            if not (g[0]["t0"] - 0.05 <= t < fin):
                continue
            ps = [w["p"].strip("¿?¡!,.:;…").replace("...", "") for w in g]
            tam = 80 * self.k  # en teléfono el subtítulo tiene que leerse sin esfuerzo
            while True:
                f = fnt("HelveticaNowDisplay-Bold", tam)
                esp = tam * 0.27
                anchos = [sum(f.getlength(c) for c in p) - 0.02 * tam * max(0, len(p) - 1) for p in ps]
                total = sum(anchos) + esp * (len(ps) - 1)
                if total <= 960 * self.k or tam <= 52 * self.k:
                    break
                tam -= 2
            x = self.W / 2 - total / 2
            y = 1520 * self.k
            a = _rampa(t, g[0]["t0"] - 0.05, 0.12)
            for w, p, an in zip(g, ps, anchos):
                ahora = w["t0"] - 0.03 <= t < w["t1"] + 0.1
                dicha = t >= w["t0"] - 0.03
                color = T.ORO_CLARO if ahora else T.CREMA
                m, sh, r, _ = self.linea(p, "Bold", tam, -0.02)
                al = a * (1.0 if dicha else 0.5)
                base.paste(SOMBRA, (int(x) - 2 * r, int(y) - 2 * r + 3), sh.point(lambda v: int(v * 0.75 * a)))
                base.paste(color, (int(x), int(y)), m.point(lambda v: int(v * al)))
                x += an + esp
            return

    # ---------- identidad ----------
    def _barras(self, base, t):
        b = int(BARRA * self.H / 1920)
        d = ImageDraw.Draw(base)
        d.rectangle([0, 0, self.W, b], fill=NEGRO)
        d.rectangle([0, self.H - b, self.W, self.H], fill=NEGRO)
        lin = tuple(int(NEGRO[i] * 0.65 + ORO_ID[i] * 0.35) for i in range(3))
        d.rectangle([0, b - 2, self.W, b - 1], fill=lin)
        d.rectangle([0, self.H - b, self.W, self.H - b + 1], fill=lin)
        a = 1 - _rampa(t, self.plan["t_fin"], 0.4)
        if self._marca is not None and a > 0:
            m = self._marca
            al = m.getchannel("A").point(lambda v: int(v * 0.8 * a))
            base.paste(m.convert("RGB"), (int(self.W - 68 * self.k - m.width), int(180 * self.k)), al)

    def _final(self, base, t):
        t_fin, dur = self.plan["t_fin"], self.plan["duracion"]
        a = _rampa(t, t_fin, 0.8)
        if a <= 0:
            return base
        k = self.k
        W, H = self.W, self.H
        if self._fondo_final is None:
            yy, xx = np.mgrid[0:H, 0:W]
            r = np.hypot(xx - W / 2, yy - H * 0.45) / (max(W, H) * 0.75)
            r = np.clip(r, 0, 1)[..., None]
            img = np.array(TINTE_MAPAS) * (1 - r) + np.array(NEGRO) * r
            self._fondo_final = Image.fromarray(img.astype(np.uint8))
            self._mono = self._img("story_monograma", int(230 * k))
            self._wordmark = self._img("story_wordmark", ancho=int(560 * k))
        # el mapa sigue moviéndose debajo, apenas visible
        base = Image.blend(base, self._fondo_final, min(1.0, a * 0.9))
        d = ImageDraw.Draw(base)

        def txt(s, x, y, f, color, al, esp=0, anchor="ms"):
            if al <= 0.01:
                return
            m = Image.new("L", base.size, 0)
            dm = ImageDraw.Draw(m)
            if esp:
                w = sum(f.getlength(c) for c in s) + esp * (len(s) - 1)
                xx = x - w / 2
                for c in s:
                    dm.text((xx, y), c, font=f, fill=255, anchor="ls")
                    xx += f.getlength(c) + esp
            else:
                dm.text((x, y), s, font=f, fill=255, anchor=anchor)
            base.paste(color, (0, 0), m.point(lambda v: int(v * al)))

        txt("UNA HISTORIA DE", W / 2, 520 * k, fnt("IBMPlexMono-Medium", 24 * k), ORO_ID, a, esp=10 * k)
        am = _rampa(t, t_fin + 0.2, 0.7)
        zoom = 1 + 0.025 * _rampa(t, t_fin, dur - t_fin)  # empuje lento: la tarjeta nunca se congela
        if self._mono is not None and am > 0:
            m = self._mono.resize((int(self._mono.width * zoom), int(self._mono.height * zoom)), Image.BILINEAR)
            base.paste(m.convert("RGB"), (int(W / 2 - m.width / 2), int(550 * k - (m.height - self._mono.height) / 2)),
                       m.getchannel("A").point(lambda v: int(v * am)))
        if self._wordmark is not None and am > 0:
            m = self._wordmark.resize((int(self._wordmark.width * zoom), int(self._wordmark.height * zoom)), Image.BILINEAR)
            base.paste(m.convert("RGB"), (int(W / 2 - m.width / 2), int(905 * k - m.height * 0.72)), m.getchannel("A").point(lambda v: int(v * am)))
        largo = 420 * k * _sale((t - t_fin - 0.3) / 0.8)
        cx, y = W / 2, 960 * k
        if am > 0:
            col = tuple(int(c * am * 0.9) for c in ORO_ID)
            d.line([(cx - largo / 2, y), (cx - 9, y)], fill=col, width=2)
            d.line([(cx + 9, y), (cx + largo / 2, y)], fill=col, width=2)
            d.polygon([(cx, y - 6), (cx + 6, y), (cx, y + 6), (cx - 6, y)], fill=tuple(int(c * am) for c in ORO_ID))
        try:
            from .. import marca
            lema = marca.LEMA
        except Exception:
            lema = "Detrás de todo hay una historia"
        txt(lema, W / 2, 1040 * k, fnt("DMSerifDisplay-Italic", 46 * k), T.CREMA, _rampa(t, t_fin + 0.6, 0.7))
        af = _rampa(t, t_fin + 1.0, 0.7)
        if af > 0:
            f, fi = fnt("DMSerifDisplay-Regular", 70 * k), fnt("DMSerifDisplay-Italic", 70 * k)
            partes = [("Mañana, ", f, T.CREMA), ("otro mapa", fi, ACENTO_MAPAS), (".", f, T.CREMA)]
            w = sum(ff.getlength(s) for s, ff, _ in partes)
            x = W / 2 - w / 2
            for s, ff, c in partes:
                txt(s, x, 1300 * k, ff, c, af, anchor="ls")
                x += ff.getlength(s)
        txt("UNA PRODUCCIÓN STORY · MMXXVI", W / 2, 1640 * k, fnt("IBMPlexMono-Medium", 20 * k), HUMO, _rampa(t, t_fin + 1.6, 0.6), esp=6 * k)
        return base

    # ---------- todo junto ----------
    def componer(self, frame, t):
        """frame: arreglo HxWx3 uint8 a la resolución final, ya con grano. Regresa imagen PIL RGB."""
        base = Image.fromarray(frame)
        self._marcas(base, t)
        self._textos(base, t)
        self._subs(base, t)
        base = self._final(base, t)
        if os.environ.get("STORY_BARRAS") == "1":  # sin franjas negras por omisión, como el prototipo aprobado
            self._barras(base, t)
        return base
