"""Cámara del diorama: resortes críticamente amortiguados con objetivos que se mueven solos (deriva constante),
precalculados y deterministas. Todo en NumPy, sin OpenGL, para que el traductor, el dibujo de textos y el render
usen exactamente la misma cámara.

Un punto de cámara (key) es un dict con
  t          segundo en que la cámara SALE hacia ese punto
  lon, lat   lugar mirado
  dist       distancia en grados de latitud
  pitch      inclinación en grados (34 a 42 emoción, 56 a 64 tamaño)
  yaw        giro en grados (0 = cámara al sur mirando al norte)
  om_pos, om_dist, om_ang   rigidez de cada resorte (más bajo = más lento y solemne)
  empuje     acercamiento lento por segundo dentro de la toma (fracción de la distancia)
  giro       deriva de giro en grados por segundo dentro de la toma
"""
import math

import numpy as np

FOV = 38.0      # campo vertical en grados
DT = 1 / 240


def _objetivo(k, t):
    dt = max(0.0, t - k["t"])
    ld = math.log(k["dist"]) + math.log(max(0.55, 1 - k.get("empuje", 0.0) * dt))
    return np.array([k["lon"], k["lat"], ld, k["pitch"], k["yaw"] + k.get("giro", 0.0) * dt])


class Camara:
    def __init__(self, keys, duracion, inicio=None):
        self.keys = sorted(keys, key=lambda k: k["t"])
        self.duracion = duracion
        n = int((duracion + 1.0) / DT) + 2
        k0 = inicio or self.keys[0]
        st = np.array([k0["lon"], k0["lat"], math.log(k0["dist"]), k0["pitch"], k0["yaw"]], float)
        vel = np.zeros(5)
        out = np.zeros((n, 5))
        j = 0
        tiempos = [k["t"] for k in self.keys]
        for s in range(n):
            t = s * DT
            while j + 1 < len(self.keys) and tiempos[j + 1] <= t:
                j += 1
            k = self.keys[j] if tiempos[j] <= t else (inicio or self.keys[0])
            tgt = _objetivo(k, t)
            om = np.array([k.get("om_pos", 2.6)] * 2 + [k.get("om_dist", 2.6)] + [k.get("om_ang", 2.2)] * 2)
            acc = om * om * (tgt - st) - 2 * om * vel
            vel += acc * DT
            st = st + vel * DT
            out[s] = st
        self.tabla = out

    def en(self, t):
        """(lon, lat, dist, pitch_rad, yaw_rad) en el segundo t, con la respiración encima de los resortes."""
        x = t / DT
        i0 = int(min(max(x, 0), len(self.tabla) - 2))
        f = min(max(x - i0, 0.0), 1.0)
        c = self.tabla[i0] * (1 - f) + self.tabla[i0 + 1] * f
        lon, lat, ld, pitch, yaw = c
        dist = math.exp(ld)
        pitch += 0.7 * math.sin(t * 0.37) + 0.25 * math.sin(t * 1.13)       # respiración, nunca quieta
        lon += 0.0045 * dist * math.sin(t * 0.23)
        lat += 0.0035 * dist * math.cos(t * 0.19)
        return lon, lat, dist, math.radians(pitch), math.radians(yaw)


# ---------------- geometría compartida ----------------
class Marco:
    """Paso de lon/lat al mundo 3D del diorama (x este, y arriba, z sur), igual que el shader."""

    def __init__(self, caja, centro):
        self.lon0, self.lon1, self.lat0, self.lat1 = caja
        self.lonc, self.latc = centro
        self.cosm = math.cos(math.radians((self.lat0 + self.lat1) / 2))

    def mundo(self, lon, lat, h=0.0):
        return np.array([(lon - self.lonc) * self.cosm, h, -(lat - self.latc)])

    def lonlat(self, x, z):
        return x / self.cosm + self.lonc, -z + self.latc


def ojo(marco, lon, lat, dist, pitch, yaw):
    tgt = marco.mundo(lon, lat)
    eye = tgt + dist * np.array([-math.cos(pitch) * math.sin(yaw), math.sin(pitch), math.cos(pitch) * math.cos(yaw)])
    return eye, tgt


def look(eye, tgt, up=(0, 1, 0)):
    f = tgt - eye
    f = f / np.linalg.norm(f)
    r = np.cross(f, up)
    r = r / np.linalg.norm(r)
    u = np.cross(r, f)
    m = np.eye(4)
    m[0, :3] = r
    m[1, :3] = u
    m[2, :3] = -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m, r, u


def persp(fovy, asp, n, f, jx=0.0, jy=0.0):
    t = 1 / math.tan(fovy / 2)
    m = np.zeros((4, 4))
    m[0, 0] = t / asp
    m[1, 1] = t
    m[2, 2] = (f + n) / (n - f)
    m[2, 3] = 2 * f * n / (n - f)
    m[3, 2] = -1
    m[0, 2] = jx
    m[1, 2] = jy
    return m


def matriz(marco, estado, W, H):
    lon, lat, dist, pitch, yaw = estado
    eye, tgt = ojo(marco, lon, lat, dist, pitch, yaw)
    V, _, _ = look(eye, tgt)
    P = persp(math.radians(FOV), W / H, dist * 0.05, dist * 12)
    return P @ V, eye


def proyectar(marco, estado, W, H, lon, lat, h=0.0):
    """Pixel (x, y) de un punto del mapa, o None si queda detrás de la cámara."""
    M, _ = matriz(marco, estado, W, H)
    p = M @ np.append(marco.mundo(lon, lat, h), 1.0)
    if p[3] <= 1e-6:
        return None
    x, y = p[0] / p[3], p[1] / p[3]
    return (x * 0.5 + 0.5) * W, (1 - (y * 0.5 + 0.5)) * H


def huella(marco, estado, asp=9 / 16, lejos=3.2):
    """Puntos del suelo (lon, lat) que ve la cámara: las esquinas y bordes de la pantalla proyectados al plano del mar.
    Los rayos que miran al horizonte se cortan a `lejos` veces la distancia (la niebla ya los tapa ahí)."""
    lon, lat, dist, pitch, yaw = estado
    eye, tgt = ojo(marco, lon, lat, dist, pitch, yaw)
    _, r, u = look(eye, tgt)
    f = (tgt - eye) / np.linalg.norm(tgt - eye)
    th = math.tan(math.radians(FOV) / 2)
    tw = th * asp
    pts = []
    for sx in (-1, 0, 1):
        for sy in (-1, -0.5, 0, 0.5, 1):
            d = f + r * sx * tw + u * sy * th
            d = d / np.linalg.norm(d)
            if d[1] < -1e-4:
                s = -eye[1] / d[1]
            else:
                s = 1e9
            # nunca más lejos que `lejos` distancias medidas sobre el suelo
            horiz = math.hypot(d[0], d[2]) or 1e-9
            s = min(s, lejos * dist / horiz)
            p = eye + d * s
            pts.append(marco.lonlat(p[0], p[2]))
    return pts


def factor_exag(exag, dist):
    """De cerca el relieve exagerado 22 veces se vuelve agujas: la altura baja suave con la distancia.
    Lo usan el shader (uniform exk) y los pines/etiquetas, para que queden pegados al mismo suelo."""
    return min(1.0, max(0.40, dist / 36.0)) if exag > 15 else 1.0
