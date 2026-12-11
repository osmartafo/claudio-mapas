"""Prepara los datos del diorama (generaliza prep.py de la skill mapas-diorama).

Dos niveles de caché:
  relieve   elevación, satélite templado, fronteras actuales y luz horneada. Depende solo de la caja, la resolución
            y la exageración, así que se guarda en STORY_DIORAMA_CACHE y lo reusan todos los videos con la misma caja
            (la caja se redondea a 2 grados para que esto pase seguido).
  video     máscaras de zonas y flechas, propias de cada spec, en la carpeta de trabajo del video.
"""
import hashlib
import io
import json
import math
import os
import shutil
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import geo

Image.MAX_IMAGE_PIXELS = None
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATOS = os.path.join(os.environ.get("REPO", RAIZ), "assets", "datos")


def dir_cache():
    d = os.environ.get("STORY_DIORAMA_CACHE")
    if not d:
        d = "/data/cache/diorama" if os.path.isdir("/data") else os.path.expanduser("~/.cache/story-diorama")
    return d


def dir_teselas():
    """Teselas de relieve (terrarium). En el servidor van al volumen /data para no bajarlas en cada arranque."""
    d = os.environ.get("STORY_TESELAS") or os.environ.get("CACHE")
    if d:
        return d
    local = os.path.expanduser("~/.cache/mapas-diorama/teselas")
    if os.path.isdir("/data") and not os.path.isdir(local):
        return "/data/cache/teselas"
    return local


def _tx(lon, z):
    return (lon + 180) / 360 * 2 ** z


def _ty(lat, z):
    r = math.radians(lat)
    return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z


def _tesela(t):
    z, x, y = t
    cache = dir_teselas()
    p = f"{cache}/{z}_{x}_{y}.png"
    if not os.path.exists(p):
        os.makedirs(cache, exist_ok=True)
        url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
        d = None
        for intento in range(3):
            try:
                d = urllib.request.urlopen(url, timeout=30).read()
                break
            except Exception:
                if intento == 2:
                    raise
        tmp = p + f".{os.getpid()}.tmp"
        open(tmp, "wb").write(d)
        os.replace(tmp, p)
    a = np.asarray(Image.open(p).convert("RGB")).astype(np.float32)
    return t, a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768


def medidas(plan):
    lon0, lon1, lat0, lat1 = plan["caja"]
    res = plan["res"]
    W = int(round((lon1 - lon0) / res / 2)) * 2
    H = int(round((lat1 - lat0) / res / 2)) * 2
    return W, H


def clave_relieve(plan):
    d = dict(caja=plan["caja"], res=plan["res"], exag=plan["exag"], v=2)
    return hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]


def preparar_relieve(plan, aviso=print):
    """Carpeta con height.npy, albedo.jpg, light.png y lines.png para la caja del plan (de la caché si ya existe)."""
    destino = os.path.join(dir_cache(), "relieve", clave_relieve(plan))
    if os.path.exists(os.path.join(destino, "listo.json")):
        return destino
    tmp = destino + f".tmp{os.getpid()}"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    LON0, LON1, LAT0, LAT1 = plan["caja"]
    RES = plan["res"]
    W, H = medidas(plan)
    Z = max(4, min(10, math.ceil(math.log2(360 / 256 / RES))))
    EXAG, EXAG_MAR = plan["exag"], 4.0
    lat_t0, lat_t1 = max(LAT0, -84.9), min(LAT1, 84.9)
    x0, x1 = int(_tx(LON0, Z)), int(_tx(LON1 - 1e-9, Z))
    y0, y1 = int(_ty(lat_t1, Z)), int(_ty(lat_t0, Z))
    ts = [(Z, x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
    aviso(f"relieve: {len(ts)} teselas z{Z}, {W}x{H}")
    mos = np.zeros(((y1 - y0 + 1) * 256, (x1 - x0 + 1) * 256), np.float32)
    with ThreadPoolExecutor(16) as ex:
        for (z, x, y), e in ex.map(_tesela, ts):
            mos[(y - y0) * 256:(y - y0 + 1) * 256, (x - x0) * 256:(x - x0 + 1) * 256] = e
    lons = LON0 + (np.arange(W) + .5) / W * (LON1 - LON0)
    lats = np.clip(LAT1 - (np.arange(H) + .5) / H * (LAT1 - LAT0), -84.9, 84.9)
    px = (np.array([_tx(l, Z) for l in lons]) - x0) * 256
    py = (np.array([_ty(l, Z) for l in lats]) - y0) * 256

    def bil(img, X, Y):
        X0 = np.clip(np.floor(X).astype(int), 0, img.shape[1] - 2)
        Y0 = np.clip(np.floor(Y).astype(int), 0, img.shape[0] - 2)
        fx, fy = np.clip(X - X0, 0, 1), np.clip(Y - Y0, 0, 1)
        return (img[Y0, X0] * (1 - fx) * (1 - fy) + img[Y0, X0 + 1] * fx * (1 - fy) + img[Y0 + 1, X0] * (1 - fx) * fy +
                img[Y0 + 1, X0 + 1] * fx * fy)

    PX, PY = np.meshgrid(px, py)
    elev = bil(mos, PX, PY).astype(np.float32)
    del mos, PX, PY

    sat = Image.open(os.path.join(DATOS, "base_satelite.jpg"))
    sw, sh = sat.size
    kx, ky = sw / 360, sh / 180
    box = ((LON0 + 180) * kx, (90 - LAT1) * ky, (LON1 + 180) * kx, (90 - LAT0) * ky)
    sat.crop(tuple(int(round(b)) for b in box)).resize((W, H), Image.LANCZOS).save(f"{tmp}/albedo.jpg", quality=93)

    def toPix(lon, lat, s=1):
        return ((lon - LON0) / (LON1 - LON0) * W * s, (LAT1 - lat) / (LAT1 - LAT0) * H * s)

    gj = json.load(open(os.path.join(DATOS, "ne_50m_admin_0_countries.geojson")))
    S = 2
    ln = Image.new("L", (W * S, H * S), 0)
    d = ImageDraw.Draw(ln)
    for f in gj["features"]:
        g = f["geometry"]
        if not g:
            continue
        for poly in geo.poligonos(g):
            for ring in poly:
                pts = [toPix(*p[:2], S) for p in ring]
                if len(pts) > 1:
                    d.line(pts, fill=255, width=3)
    ln.filter(ImageFilter.GaussianBlur(1.0)).save(f"{tmp}/lines.png")

    cosm = math.cos(math.radians((LAT0 + LAT1) / 2))
    dx = (LON1 - LON0) / W * cosm
    hw = np.where(elev > 0, elev * EXAG, elev * EXAG_MAR) / 111000.0
    np.save(f"{tmp}/height.npy", hw.astype(np.float32))
    f = 2
    hb = hw[:H // f * f, :W // f * f].reshape(H // f, f, W // f, f).mean((1, 3))
    step = dx * f
    SUN_AZ, SUN_EL = math.radians(245), math.radians(26)
    sdx, sdy = math.sin(SUN_AZ), -math.cos(SUN_AZ)

    def shift(a, ox, oy):
        h, w = a.shape
        yi = np.clip(np.arange(h)[:, None] + oy, 0, h - 1)
        xi = np.clip(np.arange(w)[None, :] + ox, 0, w - 1)
        return a[yi, xi]

    hor = np.full(hb.shape, -1e9, np.float32)
    for s in range(1, 120):
        dd = s * 1.15
        sh_ = shift(hb, int(round(sdx * dd)), int(round(sdy * dd)))
        hor = np.maximum(hor, (sh_ - hb) / (dd * step))
    shadow = np.clip(0.5 + (math.tan(SUN_EL) - hor) / 0.10, 0, 1)
    ao = np.zeros(hb.shape, np.float32)
    for k in range(12):
        a = k / 12 * 2 * math.pi
        ex_, ey_ = math.cos(a), math.sin(a)
        mh = np.zeros(hb.shape, np.float32)
        for s in [1, 2, 3, 5, 8, 12, 18, 26, 36, 50]:
            sh_ = shift(hb, int(round(ex_ * s)), int(round(ey_ * s)))
            mh = np.maximum(mh, np.arctan(np.maximum(sh_ - hb, 0) / (s * step)))
        ao += 1 - np.sin(mh)
    ao /= 12
    light = np.stack([shadow, ao, np.zeros_like(ao)], -1)
    Image.fromarray((np.clip(light, 0, 1) * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR).save(f"{tmp}/light.png")
    json.dump(dict(caja=plan["caja"], res=RES, exag=EXAG, W=W, H=H, zoom=Z), open(f"{tmp}/listo.json", "w"))
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    try:
        os.replace(tmp, destino)
    except OSError:  # otro proceso ganó la carrera: se usa el suyo
        shutil.rmtree(tmp, ignore_errors=True)
    return destino


# ---------------- máscaras y flechas del video ----------------
def _curva(pts, n=480):
    """Curva suave que pasa por los puntos (Catmull-Rom); con dos puntos, un arco ligero."""
    P = np.array(pts, float)
    if len(P) == 2:
        a, b = P
        m = (a + b) / 2
        nrm = np.array([-(b - a)[1], (b - a)[0]]) * 0.16
        u = np.linspace(0, 1, n)[:, None]
        return (1 - u) ** 2 * a + 2 * (1 - u) * u * (m + nrm) + u ** 2 * b
    P = np.vstack([P[0] * 2 - P[1], P, P[-1] * 2 - P[-2]])
    out = []
    seg = len(P) - 3
    for i in range(seg):
        p0, p1, p2, p3 = P[i:i + 4]
        u = np.linspace(0, 1, max(2, n // seg), endpoint=(i == seg - 1))[:, None]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u ** 2 + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3))
    return np.vstack(out)


def preparar_video(plan, poligonos, relieve, destino):
    """Máscaras (4 RGBA = 16 canales) y flechas: 4 capas con (cobertura, avance 0-1) y el número de flecha de cada capa."""
    os.makedirs(destino, exist_ok=True)
    LON0, LON1, LAT0, LAT1 = plan["caja"]
    W, H = medidas(plan)
    tierra = np.load(os.path.join(relieve, "height.npy")) > 0

    def toPix(lon, lat):
        return ((lon - LON0) / (LON1 - LON0) * W, (LAT1 - lat) / (LAT1 - LAT0) * H)

    canales = []
    for polys in poligonos:
        m = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(m)
        for poly in polys:
            for i, ring in enumerate(poly):
                pts = [toPix(*p[:2]) for p in ring]
                if len(pts) >= 3:
                    d.polygon(pts, fill=255 if i == 0 else 0)
        a = np.asarray(m.filter(ImageFilter.GaussianBlur(1.2))).astype(np.float32) * tierra  # el mar no se pinta
        canales.append(Image.fromarray(a.astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.2)))
    vacio = Image.new("L", (W, H), 0)
    canales += [vacio] * (16 - len(canales))
    for k in range(4):
        Image.merge("RGBA", canales[k * 4:k * 4 + 4]).save(os.path.join(destino, f"masks{k}.png"))

    # flechas en hasta 4 capas: dos flechas que se pisan (misma ruta contada dos veces) van en capas distintas
    capas = [dict(cob=Image.new("L", (W, H), 0), avz=Image.new("I", (W, H), 0), ids=Image.new("L", (W, H), 0), ocupado=None)
             for _ in range(4)]
    for fl in plan.get("flechas") or []:
        c = _curva(fl["puntos"])
        px = np.array([toPix(*p) for p in c])
        w = max(3.0, fl["ancho"] / plan["res"])
        seg = np.hypot(*np.diff(px, axis=0).T)
        L = seg.sum()
        if L < 4 * w:
            continue
        cab = min(w * 3.0, L * 0.25)
        cum = np.concatenate([[0], np.cumsum(seg)])
        keep = cum <= L - cab * 0.55
        cuerpo, arco = px[keep], cum[keep] / L
        tip = px[-1]
        dirv = px[-1] - px[max(0, len(px) - 12)]
        dirv = dirv / (np.hypot(*dirv) or 1)
        nrm = np.array([-dirv[1], dirv[0]])
        base = tip - dirv * cab
        tri = [tuple(tip + dirv * 2), tuple(base + nrm * cab * 0.62), tuple(base - nrm * cab * 0.62)]
        tri_g = [tuple(tip + dirv * 6), tuple(base + nrm * (cab * 0.62 + 5) - dirv * 4), tuple(base - nrm * (cab * 0.62 + 5) - dirv * 4)]
        huella = Image.new("1", (W, H), 0)
        dh = ImageDraw.Draw(huella)
        dh.line([tuple(p) for p in cuerpo], fill=1, width=int(w + 10))
        dh.polygon(tri_g, fill=1)
        hu = np.asarray(huella)
        capa = next((cp for cp in capas if cp["ocupado"] is None or not (cp["ocupado"] & hu).any()), None)
        if capa is None:
            continue
        capa["ocupado"] = hu if capa["ocupado"] is None else (capa["ocupado"] | hu)
        dc, da, di = ImageDraw.Draw(capa["cob"]), ImageDraw.Draw(capa["avz"]), ImageDraw.Draw(capa["ids"])
        for (x0, y0), (x1, y1), g in zip(cuerpo[:-1], cuerpo[1:], arco[:-1]):
            da.line([(x0, y0), (x1, y1)], fill=int(g * 65535), width=int(w + 8))
            di.line([(x0, y0), (x1, y1)], fill=fl["id"], width=int(w + 8))
        dc.line([tuple(p) for p in cuerpo], fill=255, width=int(w), joint="curve")
        for (x, y) in (cuerpo[0], cuerpo[-1]):
            dc.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=255)
        da.polygon(tri_g, fill=int(0.985 * 65535))
        di.polygon(tri_g, fill=fl["id"])
        dc.polygon(tri, fill=255)
    planos = []
    for cp in capas:
        planos.append(np.asarray(cp["cob"].filter(ImageFilter.GaussianBlur(0.8))).astype(np.float32) / 255)
        planos.append(np.asarray(cp["avz"]).astype(np.float32) / 65535)
    ids = np.dstack([np.asarray(cp["ids"]).astype(np.float32) for cp in capas])
    np.save(os.path.join(destino, "flechas0.npy"), np.dstack(planos[0:4]).astype(np.float32))
    np.save(os.path.join(destino, "flechas1.npy"), np.dstack(planos[4:8]).astype(np.float32))
    np.save(os.path.join(destino, "flechas_id.npy"), ids.astype(np.float32))
    return destino
