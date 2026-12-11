"""Render OpenGL del diorama (generaliza render.py de la skill mapas-diorama).

Cada cuadro es función pura del tiempo. Luz horneada + acumulación de subcuadros (antialias, desenfoque de movimiento
y de lente) + bloom + ACES + viñeta. El grano se pone después del reescalado, a la resolución final.

Novedades frente a la skill:
  - 16 canales de zona (4 texturas RGBA) con color, relleno, borde, altura y foco por canal.
  - flechas como trazo que avanza sobre el relieve (textura con el avance a lo largo del trazo).
  - la malla se parte en parches y solo se dibujan los que ve la cámara en cada subcuadro (llvmpipe gasta
    casi todo en los vértices, así que esto es lo que más acelera las tomas cerradas).
  - borde de la caja fundido a la niebla, para que nunca se vea el corte del mapa.
"""
import json
import math
import os

import numpy as np
from PIL import Image

from .camara import Camara, Marco, look, ojo, persp, FOV, factor_exag
from .preparar import medidas

Image.MAX_IMAGE_PIXELS = None

VS = '''#version 330
in ivec3 lv; in ivec2 org;
uniform sampler2D hgt; uniform sampler2D m0, m1, m2, m3;
uniform mat4 vp; uniform float zlift[16]; uniform float liftS, faldon, exk;
uniform ivec2 grid; uniform int nzl;
uniform float lon0, lon1, lat0, lat1, lonc, latc, cosm;
out vec2 v_uv; out vec3 v_pos; out float v_h;
void main(){
  ivec2 g = min(org + lv.xy, grid - 1);
  vec2 uv = (vec2(g) + 0.5) / vec2(grid);
  float h = texture(hgt, uv).r;
  vec4 a = vec4(0.0), b = vec4(0.0), c = vec4(0.0), d = vec4(0.0);
  if (nzl > 0) a = texture(m0, uv);
  if (nzl > 4) b = texture(m1, uv);
  if (nzl > 8) c = texture(m2, uv);
  if (nzl > 12) d = texture(m3, uv);
  float lf = dot(vec4(zlift[0], zlift[1], zlift[2], zlift[3]), a) + dot(vec4(zlift[4], zlift[5], zlift[6], zlift[7]), b)
           + dot(vec4(zlift[8], zlift[9], zlift[10], zlift[11]), c) + dot(vec4(zlift[12], zlift[13], zlift[14], zlift[15]), d);
  v_h = h;
  float y = max(h, 0.0) * exk + lf * liftS - float(lv.z) * faldon;   // faldón bajo el borde de cada parche: tapa grietas entre niveles de detalle
  vec3 p = vec3((lon0 + uv.x*(lon1-lon0) - lonc)*cosm, y, -((lat1 - uv.y*(lat1-lat0)) - latc));
  v_uv = uv; v_pos = p;
  gl_Position = vp * vec4(p, 1.0);
}'''

FS = '''#version 330
in vec2 v_uv; in vec3 v_pos; in float v_h;
uniform sampler2D hgt, alb, lig, lin, fl0, fl1, fid, m0, m1, m2, m3;
uniform float exk;
uniform vec3 eye, sun, sunCol, skyCol, fogCol;
uniform vec3 zcol[16], zcolE[16]; uniform float zfill[16], zedge[16], zfoco[16]; uniform int nz, nfl;
uniform float fprog[16], falfa[16];
uniform float texel, dxw, fogD, linesA;
out vec4 o;
const vec3 ORO = vec3(0.92, 0.66, 0.30);
const vec3 ORO_CLARO = vec3(1.0, 0.84, 0.55);
vec3 lin3(vec3 c){ return pow(c, vec3(2.2)); }
void main(){
  float hl = max(texture(hgt, v_uv - vec2(texel,0)).r, 0.0), hr = max(texture(hgt, v_uv + vec2(texel,0)).r, 0.0);
  float hd = max(texture(hgt, v_uv - vec2(0,texel)).r, 0.0), hu = max(texture(hgt, v_uv + vec2(0,texel)).r, 0.0);
  vec3 n = normalize(vec3((hl - hr) * exk, 2.0*dxw, (hu - hd) * exk));
  vec3 a = lin3(texture(alb, v_uv).rgb);
  float g = dot(a, vec3(0.299,0.587,0.114));
  a = mix(vec3(g), a, 0.62) * vec3(1.10, 0.98, 0.82);
  vec3 L = texture(lig, v_uv).rgb;
  // la sombra y el AO se hornearon con la exageración completa; de cerca el relieve baja (exk) y la sombra larga
  // ya no corresponde a ese cerro: se suaviza en proporción para que no queden manchas negras sueltas.
  float sf = 0.30 + 0.70 * clamp((exk - 0.40) / 0.60, 0.0, 1.0);
  float sh = mix(1.0, L.r, sf), ao = mix(1.0, L.g, 0.45 + 0.55 * sf);
  vec3 V = normalize(eye - v_pos);
  vec3 col;
  if (v_h < 0.0) {
    float depth = clamp(-v_h / 0.045, 0.0, 1.0);
    vec3 deep = vec3(0.006, 0.014, 0.022), shallow = vec3(0.03, 0.075, 0.085);
    col = mix(shallow, deep, sqrt(depth));
    col *= 0.6 + 0.8*ao;
    float fr = pow(1.0 - max(dot(V, vec3(0,1,0)), 0.0), 5.0);
    vec3 R = reflect(-V, vec3(0,1,0));
    float sp = pow(max(dot(R, sun), 0.0), 220.0);
    col += fr * skyCol * 0.35 + sp * sunCol * 1.6;
  } else {
    float dif = max(dot(n, sun), 0.0) * sh;
    float sky = ao * (0.55 + 0.45 * n.y);
    col = a * (sunCol * dif * 2.6 + skyCol * sky * 0.55 + sunCol * 0.04 * (1.0 - sh) * ao);
  }
  // zonas: relleno teñido, borde que brilla y foco que apaga lo demás
  vec4 M[4] = vec4[4](vec4(0.0), vec4(0.0), vec4(0.0), vec4(0.0));
  if (nz > 0) M[0] = texture(m0, v_uv);
  if (nz > 4) M[1] = texture(m1, v_uv);
  if (nz > 8) M[2] = texture(m2, v_uv);
  if (nz > 12) M[3] = texture(m3, v_uv);
  vec3 fc = vec3(0.0); float fsum = 0.0; vec3 ec = vec3(0.0); float dim = 0.0;
  for (int k = 0; k < nz; k++) {
    float m = M[k/4][k%4];
    float e = clamp(1.0 - abs(m - 0.5) * 2.0, 0.0, 1.0); e = e*e;
    fc += zcol[k] * zfill[k] * m; fsum += zfill[k] * m;
    ec += zcolE[k] * zedge[k] * e;
    dim = max(dim, zfoco[k] * (1.0 - smoothstep(0.25, 0.75, m)));
  }
  float lum = dot(col, vec3(0.33));
  vec3 tinte = fc / max(fsum, 1e-4);
  col = mix(col, col * 0.5 + tinte * (0.30 + 0.6*lum), clamp(fsum, 0.0, 1.0) * 0.85);
  col *= 1.0 - 0.66 * dim;
  col += ec * 1.35;
  // fronteras actuales
  float ln = texture(lin, v_uv).r;
  col = mix(col, vec3(0.86, 0.80, 0.68) * 0.9, ln * linesA * (1.0 - 0.6*dim));
  // flechas: el trazo se revela hasta el avance y su punta brilla
  if (nfl > 0) {
  vec4 fa = texture(fl0, v_uv), fi = texture(fid, v_uv);
  vec4 fb = nfl > 2 ? texture(fl1, v_uv) : vec4(0.0);
  vec2 capas[4] = vec2[4](fa.rg, fa.ba, fb.rg, fb.ba);
  for (int c = 0; c < nfl; c++) {
    int id = int(fi[c] + 0.5);
    vec2 f = capas[c];
    if (id > 0 && id <= 16 && f.x > 0.001) {
      float p = fprog[id-1], al = falfa[id-1];
      float rev = 1.0 - smoothstep(p - 0.002, p + 0.002, f.y);
      float punta = exp(-pow((p - f.y) / 0.02, 2.0)) * step(f.y, p + 0.004) * step(p, 0.999);
      col = mix(col, ORO * 0.78, f.x * rev * al * 0.92);
      col += ORO * f.x * al * (rev * 0.16 + punta * 2.2);
    }
  }
  }
  // atmósfera y borde de la caja fundido a la niebla
  float dist = length(eye - v_pos);
  float fg = 1.0 - exp(-dist * fogD);
  float bx = min(min(v_uv.x, 1.0 - v_uv.x), min(v_uv.y, 1.0 - v_uv.y));
  fg = max(fg, 1.0 - smoothstep(0.0, 0.045, bx));
  col = mix(col, fogCol, fg);
  o = vec4(col, 1.0);
}'''

QUAD_VS = '''#version 330
in vec2 p; out vec2 uv; void main(){ uv = p*0.5+0.5; gl_Position = vec4(p,0,1); }'''
ACC_FS = '''#version 330
in vec2 uv; uniform sampler2D src; uniform float w; out vec4 o;
void main(){ o = vec4(texture(src, uv).rgb * w, w); }'''
DOWN_FS = '''#version 330
in vec2 uv; uniform sampler2D src; uniform vec2 px; uniform float thr; out vec4 o;
void main(){
  vec3 c = texture(src, uv + px*vec2(-1,-1)).rgb + texture(src, uv + px*vec2(1,-1)).rgb + texture(src, uv + px*vec2(-1,1)).rgb + texture(src, uv + px*vec2(1,1)).rgb;
  c *= 0.25;
  if (thr > 0.0) c = max(c - thr, 0.0);
  o = vec4(c, 1.0);
}'''
UP_FS = '''#version 330
in vec2 uv; uniform sampler2D src; uniform vec2 px; out vec4 o;
void main(){
  vec3 c = texture(src, uv).rgb*4.0;
  c += texture(src, uv+px*vec2(1,0)).rgb*2.0 + texture(src, uv-px*vec2(1,0)).rgb*2.0 + texture(src, uv+px*vec2(0,1)).rgb*2.0 + texture(src, uv-px*vec2(0,1)).rgb*2.0;
  c += texture(src, uv+px).rgb + texture(src, uv-px).rgb + texture(src, uv+px*vec2(1,-1)).rgb + texture(src, uv+px*vec2(-1,1)).rgb;
  o = vec4(c/16.0, 1.0);
}'''
FIN_FS = '''#version 330
in vec2 uv; uniform sampler2D acc, bloom; uniform float exposure, bloomA; out vec4 o;
vec3 aces(vec3 x){ return clamp((x*(2.51*x+0.03))/(x*(2.43*x+0.59)+0.14), 0.0, 1.0); }
void main(){
  vec3 c = texture(acc, uv).rgb + texture(bloom, uv).rgb * bloomA;
  c = aces(c * exposure);
  vec2 q = uv - 0.5; q.x *= 0.5625;
  c *= mix(1.0, smoothstep(0.85, 0.18, length(q)), 0.55);
  c = pow(c, vec3(1.0/2.2));
  o = vec4(c, 1.0);
}'''

SUN_AZ, SUN_EL = math.radians(245), math.radians(26)


def crear_contexto():
    """Contexto OpenGL 3.3 sin ventana: EGL (Mesa sin pantalla) si se puede, si no GLX sobre el DISPLAY (Xvfb)."""
    import moderngl
    errores = []
    orden = ["egl", None] if not os.environ.get("DISPLAY") else [None, "egl"]
    if os.environ.get("STORY_GL") in ("egl", "glx"):
        orden = ["egl"] if os.environ["STORY_GL"] == "egl" else [None]
    for backend in orden:
        try:
            if backend:
                return moderngl.create_standalone_context(require=330, backend=backend)
            return moderngl.create_standalone_context(require=330)
        except Exception as err:
            errores.append(f"{backend or 'glx'}: {err}")
    raise RuntimeError("sin OpenGL: " + " | ".join(errores))


def _halton(i, b):
    f, r = 1, 0
    while i > 0:
        f /= b
        r += f * (i % b)
        i //= b
    return r


def _suave(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


class Escena:
    def __init__(self, plan, relieve, video, W, H, samples=8, malla=1600, parche=32, obturador=0.35, detalle=3.0):
        import moderngl
        self.mgl = moderngl
        self.plan = plan
        self.W, self.H, self.N = W, H, max(1, samples)
        self.obt = obturador
        self.marco = Marco(plan["caja"], plan["centro"])
        self.cam = Camara(plan["cam_keys"], plan["duracion"], plan.get("cam_inicio"))
        self.fps = plan["fps"]
        ctx = self.ctx = crear_contexto()
        height = np.load(os.path.join(relieve, "height.npy"))
        TH, TW = height.shape

        def tex(img, comps, dtype="f1", mip=True):
            t = ctx.texture(img.shape[1::-1], comps, np.ascontiguousarray(img).tobytes(), dtype=dtype)
            if mip:
                t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
                t.build_mipmaps()
                t.anisotropy = 8.0
            else:
                t.filter = (moderngl.LINEAR, moderngl.LINEAR)
            t.repeat_x = t.repeat_y = False
            return t

        self.texturas = [
            ("hgt", tex(height.astype("f4")[..., None], 1, "f4", mip=False)),
            ("alb", tex(np.asarray(Image.open(os.path.join(relieve, "albedo.jpg")).convert("RGB")), 3)),
            ("lig", tex(np.asarray(Image.open(os.path.join(relieve, "light.png")).convert("RGB")), 3)),
            ("lin", tex(np.asarray(Image.open(os.path.join(relieve, "lines.png")).convert("L"))[..., None], 1)),
            ("fl0", tex(np.load(os.path.join(video, "flechas0.npy")), 4, "f4", mip=False)),
            ("fl1", tex(np.load(os.path.join(video, "flechas1.npy")), 4, "f4", mip=False)),
            ("fid", tex(np.load(os.path.join(video, "flechas_id.npy")), 4, "f4", mip=False)),
        ]
        for k in range(4):
            self.texturas.append((f"m{k}", tex(np.asarray(Image.open(os.path.join(video, f"masks{k}.png")).convert("RGBA")), 4)))
        self.prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
        quad = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], "f4").tobytes())

        def qprog(fs):
            p = ctx.program(vertex_shader=QUAD_VS, fragment_shader=fs)
            return p, ctx.vertex_array(p, [(quad, "2f", "p")])

        self.acc_p, self.acc_v = qprog(ACC_FS)
        self.down_p, self.down_v = qprog(DOWN_FS)
        self.up_p, self.up_v = qprog(UP_FS)
        self.fin_p, self.fin_v = qprog(FIN_FS)

        # ---- malla en parches instanciados: cada parche es la misma plantilla de cuadrícula en 4 niveles de detalle
        # (paso 1, 2, 4 y 8). En cada subcuadro se recortan los parches que no ve la cámara y a cada uno se le da el
        # nivel según su tamaño en pantalla. Así una toma cerrada tiene todo el detalle del relieve y una abierta no
        # paga millones de vértices lejanos (llvmpipe gasta casi todo en los vértices).
        LON0, LON1, LAT0, LAT1 = plan["caja"]
        P = parche
        kx = max(2, int(round(min(malla, TW) / P)))
        ky = max(2, int(round(kx * TH / TW)))
        GX, GY = kx * P + 1, ky * P + 1
        self.P, self.GX, self.GY = P, GX, GY
        self.niveles = []
        for paso in (1, 2, 4, 8):
            n = P // paso
            lv = [(x * paso, y * paso, 0) for y in range(n + 1) for x in range(n + 1)]
            tri = []
            for y in range(n):
                for x in range(n):
                    a_, b_ = y * (n + 1) + x, y * (n + 1) + x + 1
                    c_, d_ = a_ + n + 1, b_ + n + 1
                    tri += [a_, c_, b_, b_, c_, d_]
            borde = [(x, 0) for x in range(n + 1)] + [(n, y) for y in range(1, n + 1)] + [(x, n) for x in range(n - 1, -1, -1)] + \
                    [(0, y) for y in range(n - 1, 0, -1)] + [(0, 0)]
            for (x0, y0), (x1, y1) in zip(borde[:-1], borde[1:]):
                i0, i1 = y0 * (n + 1) + x0, y1 * (n + 1) + x1
                j0 = len(lv)
                lv += [(x0 * paso, y0 * paso, 1), (x1 * paso, y1 * paso, 1)]
                tri += [i0, j0, i1, i1, j0, j0 + 1]
            vbo = ctx.buffer(np.array(lv, "i4").tobytes())
            ibo = ctx.buffer(np.array(tri, "i4").tobytes())
            inst = ctx.buffer(reserve=kx * ky * 8)
            vao = ctx.vertex_array(self.prog, [(vbo, "3i4", "lv"), (inst, "2i4/i", "org")], ibo)
            self.niveles.append((paso, vao, inst))
        org = np.array([(px * P, py * P) for py in range(ky) for px in range(kx)], "i4")
        self.origenes = org
        hmax = np.maximum(height, 0)
        cosm = self.marco.cosm
        u0 = (org[:, 0] + 0.5) / GX
        u1 = (np.minimum(org[:, 0] + P, GX - 1) + 0.5) / GX
        v0 = (org[:, 1] + 0.5) / GY
        v1 = (np.minimum(org[:, 1] + P, GY - 1) + 0.5) / GY
        ymax = np.array([float(hmax[int(a * TH):int(np.ceil(b * TH)) + 1, int(c * TW):int(np.ceil(d * TW)) + 1].max())
                         for a, b, c, d in zip(v0, v1, u0, u1)])
        x0 = (LON0 + u0 * (LON1 - LON0) - plan["centro"][0]) * cosm
        x1 = (LON0 + u1 * (LON1 - LON0) - plan["centro"][0]) * cosm
        z0 = -((LAT1 - v0 * (LAT1 - LAT0)) - plan["centro"][1])
        z1 = -((LAT1 - v1 * (LAT1 - LAT0)) - plan["centro"][1])
        self.cmin = np.stack([np.minimum(x0, x1), np.full_like(x0, -0.3), np.minimum(z0, z1)], -1)
        self.cmax = np.stack([np.maximum(x0, x1), ymax + 0.25, np.maximum(z0, z1)], -1)
        esq = []
        for xi in (self.cmin[:, 0], self.cmax[:, 0]):
            for yi in (self.cmin[:, 1], self.cmax[:, 1]):
                for zi in (self.cmin[:, 2], self.cmax[:, 2]):
                    esq.append(np.stack([xi, yi, zi, np.ones(len(org))], -1))
        self.esquinas = np.stack(esq, 1)  # (parches, 8, 4)
        self.lado_celda = (LON1 - LON0) * cosm / (GX - 1)
        self.detalle = detalle
        if "grid" in self.prog:
            self.prog["grid"].value = (GX, GY)
        for k, val in dict(lon0=LON0, lon1=LON1, lat0=LAT0, lat1=LAT1, lonc=plan["centro"][0], latc=plan["centro"][1], cosm=cosm,
                           texel=1.0 / TW, dxw=2.0 * (LON1 - LON0) / TW * cosm).items():
            if k in self.prog:
                self.prog[k].value = val
        for unidad, (nombre, _) in enumerate(self.texturas):
            if nombre in self.prog:
                self.prog[nombre].value = unidad

        self.scene_c = ctx.texture((W, H), 4, dtype="f2")
        self.scene = ctx.framebuffer([self.scene_c], ctx.depth_renderbuffer((W, H)))
        self.acc_t = ctx.texture((W, H), 4, dtype="f4")
        self.acc = ctx.framebuffer([self.acc_t])
        self.levels = []
        w, h = W, H
        for _ in range(6):
            w, h = max(1, w // 2), max(1, h // 2)
            t = ctx.texture((w, h), 4, dtype="f2")
            t.repeat_x = t.repeat_y = False
            self.levels.append((t, ctx.framebuffer([t])))
        self.out_t = ctx.texture((W, H), 4)
        self.out = ctx.framebuffer([self.out_t])
        s = np.array([math.sin(SUN_AZ) * math.cos(SUN_EL), math.sin(SUN_EL), -math.cos(SUN_AZ) * math.cos(SUN_EL)], "f4")
        self.sun = s / np.linalg.norm(s)
        self.zonas = plan.get("zonas") or []
        ids = np.load(os.path.join(video, "flechas_id.npy"))
        usadas = [c for c in range(4) if ids[..., c].max() > 0]
        self.capas_flecha = (max(usadas) + 1) if usadas else 0
        self.flechas = plan.get("flechas") or []

    # ---- estado animado de zonas y flechas
    def zonas_en(self, t):
        col = np.zeros((16, 3))
        peso = np.zeros(16)
        fill, edge, lift, foco = np.zeros(16), np.zeros(16), np.zeros(16), np.zeros(16)
        for z in self.zonas:
            j = z["canal"]
            k = _suave((t - z["entra"]) / 0.6) * _suave((z["sale"] - t) / 0.6)
            p = 0.0
            for tp in z.get("pulsos", []):
                d = t - tp
                if d > -0.15:
                    p += math.exp(-max(d, 0) / 0.5) * min((d + 0.15) / 0.15, 1)
            if k <= 0 and p <= 1e-3:
                continue
            p *= max(k, 0.0) if t > z["entra"] + 0.3 else 1.0
            w = k + 1e-3
            col[j] += np.array(z["color"]) * w
            peso[j] += w
            fill[j] = max(fill[j], k * z["fill"] + (0.45 * p if z["fill"] > 0 else 0))
            edge[j] = max(edge[j], k * z["edge"] + 0.9 * p)
            lift[j] = max(lift[j], k * z["lift"] + (0.6 * p if z["lift"] > 0 else 0.15 * p))
            foco[j] = max(foco[j], k * z["foco"])
        col = col / np.maximum(peso, 1e-6)[:, None]
        return col, fill, edge, lift, foco

    def flechas_en(self, t):
        prog, alfa = np.zeros(16), np.zeros(16)
        for f in self.flechas:
            j = f["id"] - 1
            x = min(max((t - f["entra"]) / f["dura"], 0.0), 1.0)
            prog[j] = 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2
            alfa[j] = _suave((t - f["entra"] + 0.05) / 0.2) * _suave((f["sale"] - t) / 0.4)
        return prog, alfa

    def exageracion(self, dist):
        """De cerca el relieve exagerado 22 veces se vuelve agujas: la altura baja suave con la distancia."""
        return factor_exag(self.plan.get("exag", 22), dist)

    def lente(self, dist):
        """Abertura relativa: de cerca el satélite (30 px por grado) ya se ve suave, así que el desenfoque baja."""
        return min(1.0, max(0.0, (dist - 12.0) / 24.0))  # de cerca casi sin desenfoque de lente: ya se ve suave

    def _visibles(self, M):
        clip = self.esquinas @ M.T  # (parches, 8, 4)
        x, y, z, w = clip[..., 0], clip[..., 1], clip[..., 2], clip[..., 3]
        fuera = ((x < -w).all(1) | (x > w).all(1) | (y < -w).all(1) | (y > w).all(1) | (z < -w).all(1) | (z > w).all(1))
        return ~fuera

    def render(self, t):
        mgl, ctx, prog = self.mgl, self.ctx, self.prog
        W, H, N = self.W, self.H, self.N
        col, fill, edge, lift, foco = self.zonas_en(t)
        fp, fa = self.flechas_en(t)
        prog["zcol"].write(col.astype("f4").tobytes())
        prog["zcolE"].write((np.maximum(col, 0) ** 1.35).astype("f4").tobytes())
        activos = [j for j in range(16) if fill[j] > 1e-3 or edge[j] > 1e-3 or foco[j] > 1e-3 or lift[j] > 1e-3]
        prog["nz"].value = (max(activos) + 1) if activos else 0
        prog["nzl"].value = (max([j for j in activos if lift[j] > 1e-3], default=-1) + 1)
        prog["nfl"].value = self.capas_flecha if (fa > 1e-3).any() else 0
        for nombre, arr in (("zfill", fill), ("zedge", edge), ("zlift", lift), ("zfoco", foco), ("fprog", fp), ("falfa", fa)):
            if nombre in prog:
                prog[nombre].write(arr.astype("f4").tobytes())
        prog["sun"].value = tuple(self.sun)
        prog["sunCol"].value = (1.0, 0.80, 0.58)
        prog["skyCol"].value = (0.30, 0.38, 0.52)
        prog["fogCol"].value = (0.020, 0.022, 0.028)
        prog["linesA"].value = 0.30
        for k_, (_, t_) in enumerate(self.texturas):
            t_.use(k_)
        ctx.enable(mgl.DEPTH_TEST)
        self.acc.use()
        self.acc.clear(0, 0, 0, 0)
        dibujados = 0
        for n in range(N):
            ts = t + ((n + 0.5) / N - 0.5) * (self.obt / self.fps)
            lon, lat, dist, pitch, yaw = self.cam.en(ts)
            eye, tgt = ojo(self.marco, lon, lat, dist, pitch, yaw)
            _, r, uu = look(eye, tgt)
            ang = 2 * math.pi * _halton(n + 1, 3)
            rad = math.sqrt(_halton(n + 1, 2)) * 0.010 * dist * (1 if N > 1 else 0) * self.lente(dist)
            eye2 = eye + r * math.cos(ang) * rad + uu * math.sin(ang) * rad
            V, _, _ = look(eye2, tgt)
            jx = (_halton(n + 7, 2) - 0.5) * 2 / W if N > 1 else 0.0
            jy = (_halton(n + 7, 3) - 0.5) * 2 / H if N > 1 else 0.0
            P = persp(math.radians(FOV), W / H, dist * 0.05, dist * 12, jx, jy)
            M = P @ V
            prog["vp"].write(M.T.astype("f4").tobytes())
            prog["eye"].value = tuple(eye2)
            prog["fogD"].value = 0.55 / dist
            prog["liftS"].value = 0.0036 * dist
            prog["faldon"].value = 0.35
            prog["exk"].value = self.exageracion(dist)
            for k_, (_, t_) in enumerate(self.texturas):  # el acumulado usa la unidad 0: se vuelven a amarrar
                t_.use(k_)
            self.scene.use()
            self.scene.clear(0.020, 0.022, 0.028, 1.0, depth=1.0)
            vis = self._visibles(M)
            # nivel de detalle por parche: tamaño de una celda en pantalla, en pixeles
            cerca = np.clip(eye2, self.cmin, self.cmax)
            dp = np.maximum(np.linalg.norm(cerca - eye2, axis=1), dist * 0.02)
            px_celda = self.lado_celda / dp * (H / 2) / math.tan(math.radians(FOV) / 2)
            nivel = np.clip(np.floor(np.log2(np.maximum(self.detalle / px_celda, 1.0))), 0, 3).astype(int)
            for L, (paso, vao, inst) in enumerate(self.niveles):
                m_ = vis & (nivel == L)
                sel = self.origenes[m_][np.argsort(dp[m_])]  # de cerca a lejos: la prueba de profundidad descarta más
                if len(sel):
                    inst.write(np.ascontiguousarray(sel).tobytes())
                    vao.render(mgl.TRIANGLES, instances=len(sel))
                    dibujados += len(sel) * (self.P // paso) ** 2 * 2
            ctx.disable(mgl.DEPTH_TEST)
            self.acc.use()
            ctx.enable(mgl.BLEND)
            ctx.blend_func = mgl.ONE, mgl.ONE
            self.scene_c.use(0)
            self.acc_p["src"].value = 0
            self.acc_p["w"].value = 1.0 / N
            self.acc_v.render(mgl.TRIANGLE_STRIP)
            ctx.disable(mgl.BLEND)
            ctx.enable(mgl.DEPTH_TEST)
        ctx.disable(mgl.DEPTH_TEST)
        self.ultimo_dibujado = dibujados / N
        src, sw, sh_ = self.acc_t, W, H
        for li, (lt, lf) in enumerate(self.levels):
            lf.use()
            src.use(0)
            self.down_p["src"].value = 0
            self.down_p["px"].value = (1 / sw, 1 / sh_)
            self.down_p["thr"].value = 0.9 if li == 0 else 0.0
            self.down_v.render(mgl.TRIANGLE_STRIP)
            src = lt
            sw, sh_ = lt.size
        ctx.enable(mgl.BLEND)
        ctx.blend_func = mgl.ONE, mgl.ONE
        for li in range(len(self.levels) - 1, 0, -1):
            lt, lf = self.levels[li - 1]
            s_t = self.levels[li][0]
            lf.use()
            s_t.use(0)
            self.up_p["src"].value = 0
            self.up_p["px"].value = (1 / s_t.size[0], 1 / s_t.size[1])
            self.up_v.render(mgl.TRIANGLE_STRIP)
        ctx.disable(mgl.BLEND)
        self.out.use()
        self.acc_t.use(0)
        self.levels[0][0].use(1)
        self.fin_p["acc"].value = 0
        self.fin_p["bloom"].value = 1
        self.fin_p["exposure"].value = 1.25
        self.fin_p["bloomA"].value = 0.22
        self.fin_v.render(mgl.TRIANGLE_STRIP)
        return np.frombuffer(self.out.read(components=3), np.uint8).reshape(H, W, 3)[::-1]
