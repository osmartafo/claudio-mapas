"""Dibuja una escena de STORY en Blender (EEVEE, con la tarjeta gráfica de la Mac).

Uso, sin abrir ventana:  Blender -b --factory-startup --python mac/escena_blender.py -- trabajo.json carpeta
Entiende la misma receta que assets/tres/escena.html: los mismos objetos, tomas y actos (assets/tres/vida.js), con sombras
suaves, luz que rebota, vapor de verdad y desenfoque de lente. La receta solo trae datos; aquí nunca se ejecuta texto recibido.
Las medidas de la receta usan y hacia arriba (three.js); Blender usa z hacia arriba. Todo se calcula en el espacio de la receta y
se convierte al final con C.
"""
import bpy, json, math, os, random, sys, time
from mathutils import Matrix, Quaternion, Vector
from mathutils.noise import noise as _ruido

R, TAU = math.radians, math.pi * 2
C = Matrix.Rotation(R(90), 4, "X")
CI = C.inverted()
CLAVE = [1]  # cuadro que se está guardando


def clave(que, campo, frame=None):
    que.keyframe_insert(campo, frame=frame or CLAVE[0])


LUZ = 26.0  # candelas de la receta a watts de Blender

AMBIENTES = {
    "recuerdo": {"mundo": ("#97877b", 0.36), "exp": 0.50, "niebla": 0.010},
    "ausencia": {"mundo": ("#73809c", 0.42), "exp": 0.95, "niebla": 0.012},
}


def color(h, k=1.0):
    h = str(h or "#888888").lstrip("#")
    v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple((x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) * k for x in v) + (1.0,)


def P(x, y, z):
    return C @ Vector((x, y, z))


def mat3(pos, rot=(0, 0, 0)):
    return Matrix.Translation(Vector(pos)) @ Matrix.Rotation(R(rot[0]), 4, "X") @ Matrix.Rotation(R(rot[1]), 4, "Y") @ Matrix.Rotation(R(rot[2]), 4, "Z")


lim = lambda x, a=0.0, b=1.0: min(b, max(a, x))
entre = lambda a, b, k: a + (b - a) * k


def suave(x):
    x = lim(x)
    return x * x * (3 - 2 * x)


def resorte(t, hz, calma):
    return 1.0 if t <= 0 else math.exp(-calma * t) * math.cos(TAU * hz * t)


def deriva(t, s):
    return math.sin(t * .83 + s * 5.1) * .5 + math.sin(t * 1.37 + s * 2.3) * .32 + math.sin(t * 2.41 + s * 7.7) * .18


def azar(n):
    x = math.sin(n * 127.1 + 311.7) * 43758.5453
    return x - math.floor(x)


def caida(t, alto, rebote=.32):
    g = 9.8
    t0 = math.sqrt(2 * alto / g)
    if t <= 0:
        return alto, 0
    if t < t0:
        return alto - .5 * g * t * t, 0
    v, r, n = g * t0 * rebote, t - t0, 1
    while v > .12 and n < 7:
        d = 2 * v / g
        if r < d:
            return v * r - .5 * g * r * r, n
        r -= d
        v *= rebote
        n += 1
    return 0.0, n


# ---------------------------------------------------------------- materiales
def nodo(nt, tipo, **v):
    n = nt.nodes.new(tipo)
    for k, x in v.items():
        setattr(n, k, x)
    return n


def principled(m):
    return next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def pon(bsdf, nombre, valor):
    if nombre in bsdf.inputs:
        bsdf.inputs[nombre].default_value = valor


def material(nombre, col, rug=.6, metal=0.0):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    b = principled(m)
    pon(b, "Base Color", col)
    pon(b, "Roughness", rug)
    pon(b, "Metallic", metal)
    return m


def emisor(nombre, col, fuerza):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    b = principled(m)
    pon(b, "Base Color", (0, 0, 0, 1))
    pon(b, "Emission Color", col)
    pon(b, "Emission Strength", fuerza)
    return m


def yeso(col):
    """Pared pintada a mano: manchas grandes de tono y relieve fino de rodillo."""
    m = material("yeso", col, .9)
    nt, b = m.node_tree, principled(m)
    co = nodo(nt, "ShaderNodeTexCoord")
    n1, n2 = nodo(nt, "ShaderNodeTexNoise"), nodo(nt, "ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value, n1.inputs["Detail"].default_value = 1.3, 6
    n2.inputs["Scale"].default_value, n2.inputs["Detail"].default_value = 90, 3
    r = nodo(nt, "ShaderNodeValToRGB")
    r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = .3, .72
    r.color_ramp.elements[0].color = tuple(c * .72 for c in col[:3]) + (1,)
    r.color_ramp.elements[1].color = tuple(min(1, c * 1.12) for c in col[:3]) + (1,)
    bu = nodo(nt, "ShaderNodeBump")
    bu.inputs["Strength"].default_value, bu.inputs["Distance"].default_value = .22, .004
    for n in (n1, n2):
        nt.links.new(co.outputs["Object"], n.inputs["Vector"])
    nt.links.new(n1.outputs[0], r.inputs[0])
    nt.links.new(r.outputs[0], b.inputs["Base Color"])
    nt.links.new(n2.outputs[0], bu.inputs["Height"])
    nt.links.new(bu.outputs[0], b.inputs["Normal"])
    return m


def duela(col):
    """Piso de tablas: cada una con su tono, veta a lo largo y junta hundida."""
    m = material("duela", col, .42)
    nt, b = m.node_tree, principled(m)
    co = nodo(nt, "ShaderNodeTexCoord")
    gi = nodo(nt, "ShaderNodeMapping")
    gi.inputs["Rotation"].default_value = (0, 0, R(90))
    ta = nodo(nt, "ShaderNodeTexBrick", offset=.37)
    for k, v in (("Scale", 1.0), ("Brick Width", 1.15), ("Row Height", .135), ("Mortar Size", .0022), ("Mortar Smooth", .4)):
        ta.inputs[k].default_value = v
    ta.inputs["Color1"].default_value = tuple(c * .62 for c in col[:3]) + (1,)
    ta.inputs["Color2"].default_value = tuple(min(1, c * 1.45) for c in col[:3]) + (1,)
    ta.inputs["Mortar"].default_value = tuple(c * .08 for c in col[:3]) + (1,)
    es = nodo(nt, "ShaderNodeMapping")
    es.inputs["Scale"].default_value = (2.2, 42, 1)
    ve = nodo(nt, "ShaderNodeTexNoise")
    ve.inputs["Scale"].default_value, ve.inputs["Detail"].default_value, ve.inputs["Distortion"].default_value = 2.0, 7, .7
    mx = nodo(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    mx.inputs[0].default_value = .75
    ra = nodo(nt, "ShaderNodeValToRGB")
    ra.color_ramp.elements[0].position, ra.color_ramp.elements[1].position = .32, .66
    ra.color_ramp.elements[0].color = (.42, .36, .32, 1)
    bu = nodo(nt, "ShaderNodeBump", invert=True)
    bu.inputs["Strength"].default_value, bu.inputs["Distance"].default_value = .5, .004
    L = nt.links.new
    L(co.outputs["Object"], gi.inputs[0]); L(gi.outputs[0], ta.inputs["Vector"]); L(gi.outputs[0], es.inputs[0]); L(es.outputs[0], ve.inputs["Vector"])
    L(ve.outputs[0], ra.inputs[0])
    col_in = [s for s in mx.inputs if s.type == "RGBA"]
    L(ta.outputs["Color"], col_in[0]); L(ra.outputs[0], col_in[1])
    L([s for s in mx.outputs if s.type == "RGBA"][0], b.inputs["Base Color"])
    L(ta.outputs["Fac"], bu.inputs["Height"]); L(bu.outputs[0], b.inputs["Normal"])
    return m


def mojado(col):
    """Piso de calle con charcos: donde hay agua es espejo."""
    m = material("mojado", col, .5)
    nt, b = m.node_tree, principled(m)
    co, n, r = nodo(nt, "ShaderNodeTexCoord"), nodo(nt, "ShaderNodeTexNoise"), nodo(nt, "ShaderNodeValToRGB")
    n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = .9, 5
    r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = .42, .6
    r.color_ramp.elements[0].color, r.color_ramp.elements[1].color = (.06, .06, .06, 1), (.62, .62, .62, 1)
    g, bu = nodo(nt, "ShaderNodeTexNoise"), nodo(nt, "ShaderNodeBump")
    g.inputs["Scale"].default_value = 120
    bu.inputs["Strength"].default_value, bu.inputs["Distance"].default_value = .35, .006
    nt.links.new(co.outputs["Object"], n.inputs["Vector"]); nt.links.new(co.outputs["Object"], g.inputs["Vector"])
    nt.links.new(n.outputs[0], r.inputs[0]); nt.links.new(r.outputs[0], b.inputs["Roughness"])
    nt.links.new(g.outputs[0], bu.inputs["Height"]); nt.links.new(bu.outputs[0], b.inputs["Normal"])
    return m


def redondo(w, h, r, z0, z1=None, y=0.0):
    """Rectángulo de esquinas redondas (vértices, caras) en el plano xy de la receta; con z1, un bloque."""
    b = [(sx * (w / 2 - r) + r * math.cos(R(a0 + a)), y + sy * (h / 2 - r) + r * math.sin(R(a0 + a)))
         for sx, sy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)) for a in range(0, 91, 15)]
    n = len(b)
    if z1 is None:
        return [P(u, v, z0) for u, v in b], [tuple(range(n))]
    return [P(u, v, z) for z in (z0, z1) for u, v in b], [tuple(reversed(range(n))), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]


# ---------------------------------------------------------------- objetos
class Escena:
    def __init__(self, receta, carpeta_modelos):
        self.d, self.modelos = receta, carpeta_modelos
        self.seg = float(receta.get("_dur") or 4)
        self.obj, self.base, self.luces, self.pantallas, self.brillos = {}, {}, {}, {}, {}
        self.luna, self.ocultos = [], {}
        self.col = bpy.context.scene.collection

    def poner(self, ident, raiz, m3, padre=None):
        """Registra un objeto por su matriz en el espacio de la receta."""
        if padre and padre in self.obj:
            m3 = self.base[padre] @ m3
        raiz.rotation_mode = "QUATERNION"
        raiz.matrix_world = C @ m3 @ CI
        self.obj[ident], self.base[ident] = raiz, m3
        bpy.context.view_layer.update()

    def vacio(self, nombre):
        e = bpy.data.objects.new(nombre, None)
        self.col.objects.link(e)
        return e

    def malla(self, nombre, verts, caras, mat=None, liso=False):
        me = bpy.data.meshes.new(nombre)
        me.from_pydata(verts, [], caras)
        me.update()
        o = bpy.data.objects.new(nombre, me)
        self.col.objects.link(o)
        if mat:
            me.materials.append(mat)
        if liso:
            me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        return o

    def caja3(self, nombre, centro, tam, mat, bisel=.0):
        """Caja en medidas de la receta, con canto redondeado para que agarre luz."""
        c, t = P(*centro), Vector((tam[0], tam[2], tam[1])) / 2
        v = [(c.x + sx * t.x, c.y + sy * t.y, c.z + sz * t.z) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
        o = self.malla(nombre, v, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], mat)
        if bisel:
            b = o.modifiers.new("canto", "BEVEL")
            b.width, b.segments = bisel, 2
        return o

    def mallas(self, ident):
        return [x for x in self.obj[ident].children_recursive if x.type == "MESH"]

    def limites(self, ident):
        """Caja del objeto en el espacio de la receta."""
        ps = [CI @ (x.matrix_world @ Vector(c)) for x in self.mallas(ident) for c in x.bound_box]
        return Vector(map(min, zip(*ps))), Vector(map(max, zip(*ps)))

    def altura(self, sobre, x, z):
        """Altura de la superficie de otro objeto justo debajo de x,z."""
        mejor = None
        dg = bpy.context.evaluated_depsgraph_get()
        for o in self.mallas(sobre):
            inv = o.matrix_world.inverted()
            a, b = inv @ P(x, 20, z), inv @ P(x, -1, z)
            ok, p, *_ = o.evaluated_get(dg).ray_cast(a, (b - a).normalized())
            if ok:
                y = (CI @ (o.matrix_world @ p)).y
                mejor = y if mejor is None else max(mejor, y)
        return mejor or 0.0

    # ---- modelos reales
    def modelo(self, o):
        antes = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(self.modelos, os.path.basename(o["archivo"])))
        nuevos = [x for x in bpy.data.objects if x not in antes]
        for x in [x for x in nuevos if x.type in ("LIGHT", "CAMERA")]:
            nuevos.remove(x)
            bpy.data.objects.remove(x)
        raices = [x for x in nuevos if x.parent not in nuevos]
        g = self.vacio("g_" + o["id"])
        for x in nuevos:
            x.animation_data_clear()
        bpy.context.view_layer.update()
        ms = [x for x in nuevos if x.type == "MESH"]
        ps = [CI @ (x.matrix_world @ Vector(c)) for x in ms for c in x.bound_box]
        a, b = Vector(map(min, zip(*ps))), Vector(map(max, zip(*ps)))
        k = o.get("tamano", 1) / max(*(b - a), 1e-6)
        aj = Matrix.Translation(P(-(a.x + b.x) / 2 * k, -a.y * k, -(a.z + b.z) / 2 * k)) @ Matrix.Scale(k, 4)
        for x in raices:
            w = aj @ x.matrix_world
            x.parent = g
            x.matrix_parent_inverse = Matrix()
            x.matrix_basis = w
        self.pintar(ms, o)
        pos = list(o.get("pos") or [0, 0, 0])
        if o.get("sobre") in self.obj:
            pos[1] += self.altura(o["sobre"], pos[0], pos[2])
        self.poner(o["id"], g, mat3(pos, o.get("rot") or (0, 0, 0)), o.get("padre"))
        if o.get("brilla"):
            self.encender(o, ms)

    def pintar(self, ms, o):
        """Tinte de la receta y, si el modelo trae brillo de fábrica, se baja para que no queme."""
        hechos = {}
        for x in ms:
            for s in x.material_slots:
                if not s.material:
                    continue
                if s.material not in hechos:
                    m = hechos[s.material] = s.material.copy()
                    b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                    if not b:
                        continue
                    e = b.inputs["Emission Strength"]
                    e.default_value = 0 if o.get("apagada") else min(e.default_value, .35)
                    if o.get("tinte") or o.get("apagada") or o.get("voltear_color"):
                        self.tenir(m, b, o)
                s.material = hechos[s.material]

    def tenir(self, m, b, o):
        nt, en = m.node_tree, b.inputs["Base Color"]
        t = color(o.get("tinte") or "#ffffff", .35 if o.get("apagada") else 1)
        viejo = en.links[0].from_socket if en.links else None
        if not viejo:
            c = list(en.default_value)
            if o.get("voltear_color"):
                c[0], c[2] = c[2], c[0]
            en.default_value = tuple(c[i] * t[i] for i in range(3)) + (1,)
            return
        if o.get("voltear_color"):
            s, u = nodo(nt, "ShaderNodeSeparateColor"), nodo(nt, "ShaderNodeCombineColor")
            nt.links.new(viejo, s.inputs[0])
            for i in range(3):
                nt.links.new(s.outputs[2 - i], u.inputs[i])
            viejo = u.outputs[0]
        mx = nodo(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        mx.inputs[0].default_value = 1
        a, c = [s for s in mx.inputs if s.type == "RGBA"][:2]
        nt.links.new(viejo, a)
        c.default_value = t
        nt.links.new([s for s in mx.outputs if s.type == "RGBA"][0], en)

    def encender(self, o, ms):
        """La pantalla de la lámpara deja pasar la luz: brilla solo de cierta altura para arriba."""
        a, b = self.limites(o["id"])
        y0 = a.y + (b.y - a.y) * o["brilla"].get("desde", .55)
        self.brillos[o["id"]] = []
        for x in ms:  # la tela de la pantalla deja pasar la luz del foco
            x.visible_shadow = False
        for m in {s.material for x in ms for s in x.material_slots if s.material}:
            bs = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not bs:
                continue
            nt = m.node_tree
            geo, sep, may, f = nodo(nt, "ShaderNodeNewGeometry"), nodo(nt, "ShaderNodeSeparateXYZ"), nodo(nt, "ShaderNodeMath", operation="GREATER_THAN"), nodo(nt, "ShaderNodeMath", operation="MULTIPLY")
            may.inputs[1].default_value = y0
            f.inputs[1].default_value = o["brilla"].get("fuerza", 1.2) * 1.6
            nt.links.new(geo.outputs["Position"], sep.inputs[0]); nt.links.new(sep.outputs[2], may.inputs[0])
            nt.links.new(may.outputs[0], f.inputs[0]); nt.links.new(f.outputs[0], bs.inputs["Emission Strength"])
            for l in list(bs.inputs["Emission Color"].links):
                nt.links.remove(l)
            bs.inputs["Emission Color"].default_value = color(o["brilla"].get("color", "#FFB060"))
            self.brillos[o["id"]].append((f.inputs[1], f.inputs[1].default_value))

    # ---- formas propias
    def cuarto(self, o):
        w, h, d = o.get("tam") or [4, 2.6, 4]
        g = self.vacio("cuarto")
        ya, du = yeso(color(o.get("color", "#6B6A8E"))), duela(color(o.get("piso", "#4A3A30")))
        zo = material("zoclo", color(o.get("zoclo", "#3A3029")), .45)
        cosas = [self.malla("piso", [P(-w / 2, .002, d / 2), P(w / 2, .002, d / 2), P(w / 2, .002, -d / 2), P(-w / 2, .002, -d / 2)], [(0, 1, 2, 3)], du),
                 self.malla("fondo", [P(-w / 2, 0, -d / 2), P(w / 2, 0, -d / 2), P(w / 2, h, -d / 2), P(-w / 2, h, -d / 2)], [(0, 1, 2, 3)], ya),
                 self.malla("der", [P(w / 2, 0, -d / 2), P(w / 2, 0, d / 2), P(w / 2, h, d / 2), P(w / 2, h, -d / 2)], [(0, 1, 2, 3)], ya),
                 self.caja3("zoclo_f", (0, .055, -d / 2 + .012), (w, .11, .024), zo, .004), self.caja3("zoclo_d", (w / 2 - .012, .055, 0), (.024, .11, d), zo, .004),
                 self.caja3("zoclo_i", (-w / 2 + .012, .055, 0), (.024, .11, d), zo, .004)]
        ve = o.get("ventana")
        if ve and ve.get("pared", "izq") == "izq":
            x, z0, z1, y0, y1 = -w / 2, ve.get("x", -.6) - .5, ve.get("x", -.6) + .5, 1.0, 2.2
            z = [-d / 2, z0, z1, d / 2]
            y = [0, y0, y1, h]
            v = [P(x, yy, zz) for zz in z for yy in y]
            cosas.append(self.malla("izq", v, [(i * 4 + j, i * 4 + j + 1, i * 4 + j + 5, i * 4 + j + 4) for i in range(3) for j in range(3) if (i, j) != (1, 1)], ya))
            ma = material("marco", color("#2A2830"), .5)
            for zz in (z0, (z0 + z1) / 2, z1):
                cosas.append(self.caja3("marco", (x, 1.6, zz), (.07, 1.25, .045), ma, .006))
            for yy in (y0, 1.6, y1):
                cosas.append(self.caja3("marco", (x, yy, (z0 + z1) / 2), (.07, .045, 1.05), ma, .006))
            self.ventana(x, (z0 + z1) / 2, ve)
        else:
            cosas.append(self.malla("izq", [P(-w / 2, 0, -d / 2), P(-w / 2, 0, d / 2), P(-w / 2, h, d / 2), P(-w / 2, h, -d / 2)], [(0, 1, 2, 3)], ya))
        for c in cosas:
            c.parent = g
        self.poner(o["id"], g, mat3(o.get("pos") or (0, 0, 0), o.get("rot") or (0, 0, 0)))

    def ventana(self, x, z, ve):
        """La luna está afuera de verdad: entra por el hueco y dibuja el marco en la cama y el piso."""
        col, fu = color(ve.get("color", "#9FB4FF")), ve.get("fuerza", 3.5)
        l = bpy.data.lights.new("luna", "SPOT")
        l.color, l.energy, l.spot_size, l.spot_blend, l.shadow_soft_size = tuple(entre(c, 1, .30) for c in col[:3]), fu * 80, R(62), .35, .10
        o = bpy.data.objects.new("luna", l)
        self.col.objects.link(o)
        de, a = P(x - 1.7, 2.75, z + .62), P(x + 1.9, .35, z - .70)
        o.location = de
        o.rotation_mode, o.rotation_quaternion = "QUATERNION", (a - de).to_track_quat("-Z", "Y")
        self.luna.append((l, l.energy))
        s = bpy.data.lights.new("cielo", "AREA")
        s.shape, s.size, s.size_y, s.color, s.energy = "RECTANGLE", 1.0, 1.2, col[:3], fu * .32
        q = bpy.data.objects.new("cielo", s)
        self.col.objects.link(q)
        q.location = P(x - .08, 1.6, z)
        q.rotation_mode, q.rotation_quaternion = "QUATERNION", Vector((1, 0, 0)).to_track_quat("-Z", "Y")
        self.luna.append((s, s.energy))
        self.malla("noche", [P(x - .9, .2, z - 2.5), P(x - .9, .2, z + 2.5), P(x - .9, 3.4, z + 2.5), P(x - .9, 3.4, z - 2.5)], [(0, 1, 2, 3)],
                   emisor("noche", col, .05 + .22 * ve.get("brillo", .9))).visible_shadow = False

    def foco(self, o):
        l = bpy.data.lights.new(o["id"], "POINT")
        l.color, l.energy, l.shadow_soft_size = tuple(entre(c, 1, .22) for c in color(o.get("color", "#FFD39A"))[:3]), o.get("intensidad", 2.5) * LUZ, .045
        q = bpy.data.objects.new(o["id"], l)
        self.col.objects.link(q)
        self.luces[o["id"]] = (l, l.energy)
        self.poner(o["id"], q, mat3(o.get("pos") or (0, 0, 0)), o.get("padre"))

    def bokeh(self, o):
        g, n = self.vacio("bokeh"), o.get("n", 40)
        for i in range(n):
            c = color((o.get("colores") or ["#FFC98A"])[i % len(o.get("colores") or [1])], 1)
            bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=.022 + .03 * azar(i), location=P((azar(i + .3) - .5) * 14, .5 + azar(i + .7) * 3.4, -9 - azar(i + .1) * 9))
            x = bpy.context.object
            x.data.materials.append(emisor("punto", c, 14 + 22 * azar(i + .9)))
            x.parent = g
        self.poner(o["id"], g, mat3(o.get("pos") or (0, 0, 0)))

    def forma(self, o):
        f, t = o.get("forma"), o.get("tam") or [1, 1, 1]
        r = o.get("radio", .5)
        if f == "cilindro":
            bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=r, depth=o.get("alto", 1))
        elif f == "cono":
            bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=r, depth=o.get("alto", 1))
        elif f == "esfera":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=r)
        elif f in ("toro", "anillo"):
            bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=o.get("grosor", .15), major_segments=64, minor_segments=18, rotation=(R(90), 0, 0))
        else:
            bpy.ops.mesh.primitive_cube_add(size=1)
            bpy.context.object.scale = (t[0], t[2] if f != "plano" else .002, t[1])
        x = bpy.context.object
        bpy.ops.object.transform_apply(location=False)
        if f in ("cilindro", "cono", "esfera", "toro", "anillo"):
            bpy.ops.object.shade_auto_smooth()
        else:
            b = x.modifiers.new("canto", "BEVEL")
            b.width, b.segments = min(t) * .04, 3
        x.data.materials.append(material("forma", color(o.get("color", "#dddddd")), {"metal": .3, "vidrio": .05}.get(o.get("material"), .6), 1.0 if o.get("material") == "metal" else 0))
        g = self.vacio("g_" + o["id"])
        x.parent = g
        self.poner(o["id"], g, mat3(o.get("pos") or (0, 0, 0), o.get("rot") or (0, 0, 0)), o.get("padre"))

    def celular(self, o):
        """Teléfono de cristal; la pantalla es una luz que pinta la sábana."""
        g, w, h = self.vacio("celular"), .074, .156
        cu = self.malla("cuerpo", *redondo(w, h, .010, -.0034, .004), material("cristal", color("#101116"), .12, .3))
        b = cu.modifiers.new("canto", "BEVEL")
        b.width, b.segments, b.limit_method = .0016, 4, "ANGLE"
        pa = self.malla("pantalla", *redondo(w * .93, h * .965, .008, .00425))
        m = emisor("pantalla", color("#16223E"), 0)
        pa.data.materials.append(m)
        cosas = [cu, pa]
        l = bpy.data.lights.new("luz_pantalla", "AREA")
        l.shape, l.size, l.size_y, l.color, l.energy = "RECTANGLE", w, h, color("#A9C4FF")[:3], 0
        q = bpy.data.objects.new("luz_pantalla", l)
        self.col.objects.link(q)
        q.matrix_world = Matrix.Translation(P(0, 0, .03)) @ Vector((0, -1, 0)).to_track_quat("-Z", "Y").to_matrix().to_4x4()
        cosas.append(q)
        for c in cosas:
            c.parent = g
        pos = list(o.get("pos") or (0, 0, 0))
        if o.get("sobre") in self.obj:
            pos[1] += self.altura(o["sobre"], pos[0], pos[2])
        self.pantallas[o["id"]] = {"mat": principled(m), "luz": l, "g": g, "textos": []}
        self.poner(o["id"], g, mat3(pos, o.get("rot") or (0, 0, 0)))

    def armar(self):
        for o in self.d.get("objetos") or []:
            o.setdefault("id", f"x{random.random()}")
            f = o.get("forma")
            if o.get("archivo"):
                self.modelo(o)
            elif f in ("cuarto", "foco", "bokeh", "celular"):
                getattr(self, f)(o)
            else:
                self.forma(o)
        if self.d.get("suelo_superficie"):
            self.malla("suelo", [P(-40, 0, 40), P(40, 0, 40), P(40, 0, -40), P(-40, 0, -40)], [(0, 1, 2, 3)], mojado(color(self.d["suelo_superficie"])))
        elif not any(o.get("forma") == "cuarto" for o in self.d.get("objetos") or []):
            self.malla("suelo", [P(-40, 0, 40), P(40, 0, 40), P(40, 0, -40), P(-40, 0, -40)], [(0, 1, 2, 3)], material("suelo", color("#1A1D24"), .8))


# ---------------------------------------------------------------- actos: las mismas fórmulas que assets/tres/vida.js
class Vida:
    """Cada acto devuelve una función f(t, M): M son las matrices de este cuadro (espacio de la receta) y se pueden mover."""

    def __init__(self, E):
        self.E, self.fs, self.exp = E, [], 1.0
        for a in E.d.get("actos") or []:
            f = getattr(self, "a_" + str(a.get("verbo")), None)
            if not f or a.get("id") and a["id"] not in E.obj and a["id"] not in E.luces:
                print("acto que no se puede:", a.get("verbo"), a.get("id"))
                continue
            self.fs.append(f(a))

    def cuando(self, a):
        return min(a.get("t", .4), self.E.seg * .45)

    @staticmethod
    def girar(M, k, piv, eje, ang):
        M[k] = Matrix.Translation(piv) @ Matrix.Rotation(ang, 4, eje) @ Matrix.Translation(-piv) @ M[k]

    def a_hunde(self, a):
        E, t0 = self.E, self.cuando(a)
        p = a.get("punto")
        if not p:
            u, v = E.limites(a["id"])
            p = [(u.x + v.x) / 2, (u.z + v.z) / 2]
        y, rad, hondo = E.altura(a["id"], *p), a.get("radio", .4), a.get("hondo", .09)
        llaves = []
        for x in E.mallas(a["id"]):
            if len(x.data.vertices) < 6000:  # pocos puntos: el hueco necesita tela para doblarse
                bpy.context.view_layer.objects.active = x
                s = x.modifiers.new("fina", "SUBSURF")
                s.subdivision_type, s.levels = "SIMPLE", 3 if len(x.data.vertices) < 2500 else 2
                with bpy.context.temp_override(object=x, active_object=x, selected_objects=[x]):
                    bpy.ops.object.modifier_apply(modifier="fina")
            x.shape_key_add(name="plano", from_mix=False)
            k = x.shape_key_add(name="hueco", from_mix=False)
            inv, w = x.matrix_world.inverted(), x.matrix_world
            for i, v in enumerate(x.data.vertices):
                q = CI @ (w @ v.co)
                dx, dz = q.x - p[0], q.z - p[1]
                r = math.hypot(dx, dz) / rad
                if r > 2.6 or q.y < y - .30:
                    continue
                an = math.atan2(dz, dx)
                lo, hi = suave((r - .25) / .55), math.exp(-r * r * .8)
                f = math.exp(-r * r * 2.2) + .09 * math.sin(an * 7 + r * 3) * lo * hi - .10 * math.exp(-(r - 1.25) ** 2 * 9)
                f *= suave((q.y - y + .30) / .28)
                arruga = .05 * hi * _ruido(Vector((q.x * 9, q.z * 9, .3)))
                k.data[i].co = inv @ (C @ Vector((q.x, q.y - hondo * (f + arruga), q.z)))
            k.value = 0
            llaves.append(k)

        def f(t, M):
            s = t - t0
            if a.get("sale"):
                v = 1 if s <= 0 else .5 * math.exp(-s * 5) + .5 * math.exp(-s * .75) + .05 * math.sin(s * 15) * math.exp(-s * 4)
            else:
                v = 0 if s <= 0 else 1 - resorte(s, 1.9, 4.2) * math.exp(-s * 2)
            for k in llaves:
                k.value = lim(v)
                clave(k, "value")
        return f

    def a_cae(self, a):
        k, t0, alto, gi = a["id"], self.cuando(a), a.get("alto", .8), a.get("giro") or [70, 110, 30]
        de = a.get("de") or [0, 0]

        def f(t, M):
            s = t - t0
            h, n = caida(s, alto, a.get("rebote", .3))
            q = math.exp(-max(0, s) * 5)
            g = 1 if n == 0 else q
            m = M[k]
            p = m.to_translation() + Vector((de[0] * q, h, de[1] * q))
            extra = mat3((0, 0, 0), (gi[0] * g * (math.cos(s * 21) if n else 1), gi[1] * q, gi[2] * g * (math.sin(s * 17) if n else 1)))
            M[k] = Matrix.Translation(p) @ m.to_quaternion().to_matrix().to_4x4() @ extra
            self.ver(k, s > -.02)
        return f

    def ver(self, k, si):
        for x in [self.E.obj[k]] + list(self.E.obj[k].children_recursive):
            if x.hide_render == si or x.animation_data is None or not getattr(x, "_v", False):
                x.hide_render = not si
                clave(x, "hide_render")

    def a_desliza(self, a):
        k, t0, v, d = a["id"], self.cuando(a), Vector(a["hacia"]), a.get("dura", .9)
        eje = Vector((v.z, 0, -v.x)).normalized()

        def f(t, M):
            s = (t - t0) / d
            q = 0 if s <= 0 else 1 if s >= 1 else 1 - (1 - s) ** 2.6
            M[k] = Matrix.Translation(v * (q - 1 if a.get("llega") else q)) @ M[k]
            if s > 0:
                self.girar(M, k, M[k].to_translation(), eje, R(a.get("cabeceo", 1.5)) * (-s * (1 - s) * 3 if s < 1 else resorte((s - 1) * d, 3.2, 7) * .6 * math.exp(-(s - 1) * d * 3) * min(1, (s - 1) * d * 12)))
        return f

    def a_mece(self, a):
        k, t0 = a["id"], self.cuando(a)
        u, v = self.E.limites(k)
        piv, eje, gr, hz = Vector(((u.x + v.x) / 2, v.y, (u.z + v.z) / 2)), Vector(a.get("eje") or (0, 0, 1)).normalized(), R(a.get("grados", 11)), a.get("hz", .75)

        def f(t, M):
            s = max(0, t - t0)
            self.girar(M, k, piv, eje, gr * math.sin(TAU * hz * s) * math.exp(-s * a.get("calma", .55)))
            self.girar(M, k, piv, Vector((0, 1, 0)), gr * .5 * math.sin(TAU * hz * .63 * s) * math.exp(-s * .5))
        return f

    def a_seva(self, a):
        m, k, v, t0 = self.a_mece(dict(a, grados=16, hz=1.1)), a["id"], Vector(a["hacia"]), self.cuando(a)

        def f(t, M):
            m(t, M)
            s = (t - t0) / a.get("dura", .7)
            M[k] = Matrix.Translation(v * (0 if s <= 0 else lim(s) ** 1.7)) @ M[k]
            self.ver(k, s < 1)
        return f

    def a_suena(self, a):
        k, t0, q = a["id"], self.cuando(a), a.get("fuerza", 1)

        def f(t, M):
            s = t - t0
            if s < 0:
                return
            r = 1 if s % 1.1 < .72 else 0
            giro = mat3((0, 0, 0), (0, 4 * q * r * math.sin(s * 91) + 3 * q * math.sin(int(s / 1.1) * 2.1), 3.2 * q * r * math.sin(s * 118)))
            M[k] = Matrix.Translation((.0025 * q * r * math.sin(s * 103), .004 * q * r * abs(math.sin(s * 64)), 0)) @ M[k] @ giro
        return f

    def a_gira(self, a):
        E, t0, w = self.E, self.cuando(a), TAU * a.get("vueltas", .55)
        parte = a.get("parte")
        x = next((o for o in E.obj[a["id"]].children_recursive if parte and o.name.startswith(parte)), None)
        ang = lambda t: w * t if not a.get("para") or t <= t0 else w * (t0 + (1 - math.exp(-(t - t0) * 1.3)) / 1.3)
        if not x:
            def f(t, M):
                M[a["id"]] = M[a["id"]] @ Matrix.Rotation(-ang(t), 4, "Y")
            return f
        ms = [q for q in [x] + list(x.children_recursive) if q.type == "MESH"]
        ps = [q.matrix_world @ Vector(c) for q in ms for c in q.bound_box]
        cen, m0 = sum(ps, Vector()) / len(ps), x.matrix_world.copy()
        x.rotation_mode = "QUATERNION"

        def f(t, M):
            x.matrix_world = Matrix.Translation(cen) @ Matrix.Rotation(-ang(t), 4, "Z") @ Matrix.Translation(-cen) @ m0
            clave(x, "rotation_quaternion")
            clave(x, "location")
        return f

    def a_abre(self, a):
        E, k, t0, gr = self.E, a["id"], self.cuando(a), R(a.get("grados", 48))
        u, v = E.limites(k)
        der = a.get("bisagra") == "der"
        piv = Vector((v.x if der else u.x, 0, (u.z + v.z) / 2))
        # pasillo de verdad detrás de la puerta: piso, paredes y un foco al fondo
        x0, x1, z, h = u.x + .02, v.x - .02, u.z - .02, v.y
        fo = next((o for o in bpy.data.objects if o.name.startswith("fondo")), None)
        if fo:  # se abre el hueco en la pared
            for d in ((x0, x1),):
                bpy.data.objects.remove(fo)
            c = next(o for o in E.d["objetos"] if o.get("forma") == "cuarto")
            w, H, d = c["tam"]
            ma = next(m for m in bpy.data.materials if m.name.startswith("yeso"))
            X, Y = [-w / 2, x0, x1, w / 2], [0, h, H]
            E.malla("fondo", [P(q, y, -d / 2) for q in X for y in Y], [(i * 3 + j, i * 3 + j + 1, i * 3 + j + 4, i * 3 + j + 3) for i in range(3) for j in range(2) if (i, j) != (1, 0)], ma)
            z = -d / 2
        pa, pi, L = material("pasillo", color("#8A7358"), .8), duela(color("#5A4030")), 3.2
        a0, b0 = x0 - .25, x1 + .25
        E.malla("p1", [P(a0, 0, z), P(b0, 0, z), P(b0, 0, z - L), P(a0, 0, z - L)], [(0, 1, 2, 3)], pi)
        E.malla("p2", [P(a0, 0, z), P(a0, 0, z - L), P(a0, 2.6, z - L), P(a0, 2.6, z)], [(0, 1, 2, 3)], pa)
        E.malla("p3", [P(b0, 0, z), P(b0, 0, z - L), P(b0, 2.6, z - L), P(b0, 2.6, z)], [(0, 1, 2, 3)], pa)
        E.malla("p4", [P(a0, 0, z - L), P(b0, 0, z - L), P(b0, 2.6, z - L), P(a0, 2.6, z - L)], [(0, 1, 2, 3)], pa)
        E.malla("p5", [P(a0, 2.6, z), P(b0, 2.6, z), P(b0, 2.6, z - L), P(a0, 2.6, z - L)], [(0, 1, 2, 3)], pa)
        l = bpy.data.lights.new("pasillo", "POINT")
        l.color, l.energy, l.shadow_soft_size = color(a.get("color", "#FFC98A"))[:3], 75, .12
        q = bpy.data.objects.new("pasillo", l)
        E.col.objects.link(q)
        q.location = P((x0 + x1) / 2 + .1, 2.2, z - 1.5)

        def f(t, M):
            s, d = t - t0, a.get("dura", .9 if a.get("cierra") else 1.8)
            q = 1 - lim(s / d) ** 2.2 if a.get("cierra") else suave(s / d) * (1 + .04 * math.sin(s * 2) * math.exp(-max(0, s)))
            if a.get("cierra") and s > d:
                q = .02 * abs(resorte(s - d, 7, 14))
            self.girar(M, k, piv, Vector((0, 1, 0)), -gr * q * (-1 if der else 1))
        return f

    # ---- luz
    def luz(self, k, v):
        l, b = self.E.luces.get(k, (None, 0))
        if l:
            l.energy = b * v
            clave(l, "energy")

    def brillo(self, k, v):
        for s, b in self.E.brillos.get(k, []):
            s.default_value = b * v
            clave(s, "default_value")

    def a_prende(self, a):
        t0 = self.cuando(a)

        def f(t, M):
            s = t - t0
            k = 0 if s <= 0 else .5 if s < .05 else .06 if s < .11 else 1 + .25 * math.exp(-s * 6)
            self.luz(a["id"], k); self.brillo(a.get("lampara"), k)
            self.exp *= 1 + .45 * math.exp(-s * 1.6) if s > 0 else 1.12
        return f

    def a_respira(self, a):
        return lambda t, M: self.luz(a["id"], 1 + .035 * deriva(t * 3, 4)) if not any(x.get("verbo") in ("se_acaba", "parpadea", "prende") for x in self.E.d["actos"]) else None

    def a_parpadea(self, a):
        t0 = self.cuando(a)

        def f(t, M):
            s = t - t0
            k = 1 if s < 0 else 0 if a.get("muere") and s > 1.1 else 1 if azar(int(s * 11) + 3) > .45 else .08
            self.luz(a["id"], k); self.brillo(a.get("lampara"), k)
        return f

    def a_se_acaba(self, a):
        t0, E = self.cuando(a), self.E
        w = bpy.context.scene.world.node_tree.nodes
        fondo = next(n for n in w if n.type == "BACKGROUND")
        A, B = AMBIENTES["recuerdo"], AMBIENTES["ausencia"]
        ca, cb = color(A["mundo"][0]), color(B["mundo"][0])

        def f(t, M):
            s = t - t0
            k, q = 1 if s < 0 else .35 if s < .07 else .8 if s < .13 else 0, suave((s - .25) / 1.1)
            self.luz(a["luz"], k); self.brillo(a.get("lampara"), k)
            for x in a.get("quita") or []:
                if x in E.obj: self.ver(x, s < .2)
            for x in a.get("pone") or []:
                if x in E.obj: self.ver(x, s >= .2)
            self.exp *= 2 ** entre(0, B["exp"] - A["exp"], q) * (1 - .7 * math.exp(-(s - .13) * 2.4) if s > .13 else 1)
            for l, b in E.luna:
                l.energy = b * entre(1, a.get("luna", 95) / 3.0, q)
                clave(l, "energy")
            fondo.inputs[0].default_value = tuple(entre(x, y, q) for x, y in zip(ca, cb))
            fondo.inputs[1].default_value = entre(A["mundo"][1], B["mundo"][1], q)
            clave(fondo.inputs[0], "default_value"); clave(fondo.inputs[1], "default_value")
        return f

    def a_faros(self, a):
        l = bpy.data.lights.new("faros", "SPOT")
        l.color, l.spot_size, l.spot_blend, l.shadow_soft_size = color(a.get("color", "#FFE0B0"))[:3], R(56), .4, .05
        o = bpy.data.objects.new("faros", l)
        self.E.col.objects.link(o)
        o.rotation_mode = "QUATERNION"
        t0, d = self.cuando(a), a.get("dura", 2.4)
        v = Vector(a["barre"])
        c = next((x for x in self.E.d["objetos"] if x.get("forma") == "cuarto"), None)
        z = (c.get("ventana") or {}).get("x", -.2) if c else 0
        x0 = -c["tam"][0] / 2 if c else -2.3

        def f(t, M):  # la luz viene de la calle y pasa por el hueco: las sombras del marco corren por la pared
            s = (t - t0) / d
            l.energy = 0 if not 0 < s < 1 else 2600 * math.sin(math.pi * s) ** 1.2
            h = Vector(a["hacia"])
            h.y *= .15  # un coche alumbra parejo: la luz cruza la pared, no el piso
            rumbo = (h + v * (lim(s) - .5)).normalized()
            hueco = Vector((x0, 1.62, z))
            o.location = P(*(hueco - rumbo * 2.2))
            o.rotation_quaternion = (P(*hueco) - o.location).to_track_quat("-Z", "Y")
            for q in ("location", "rotation_quaternion"):
                clave(o, q)
            clave(l, "energy")
        return f

    def a_avisa(self, a):
        p, t0, k = self.E.pantallas.get(a["id"]), self.cuando(a), a["id"]
        if not p:
            return lambda t, M: None
        ms, fuente = [], None
        for q in ("/System/Library/Fonts/HelveticaNeue.ttc", "/System/Library/Fonts/Helvetica.ttc"):
            if os.path.exists(q):
                try:
                    fuente = bpy.data.fonts.load(q)
                    break
                except RuntimeError:
                    pass

        def letra(tx, x, y, tam, z=.0047, al="LEFT", ancho=0):
            c = bpy.data.curves.new("letra", "FONT")
            c.body, c.size, c.align_x = str(tx), tam, al
            if fuente:
                c.font = fuente
            if ancho:
                c.text_boxes[0].width = ancho
            o = bpy.data.objects.new("letra", c)
            self.E.col.objects.link(o)
            m = emisor("letra", (.92, .95, 1, 1), 0)
            c.materials.append(m)
            o.parent = p["g"]
            o.matrix_parent_inverse = Matrix()
            o.matrix_basis = Matrix.Translation(P(x, y, z)) @ Matrix.Rotation(R(90), 4, "X")
            ms.append((principled(m), 1))
            return o
        w = .074
        letra(a.get("hora", "4:32"), 0, .036, .021, al="CENTER")
        ta = self.E.malla("tarjeta", *redondo(w * .84, .030, .0045, .0044, y=.006))
        mt = emisor("tarjeta", color("#3A4C78"), 0)
        ta.data.materials.append(mt)
        ta.parent = p["g"]
        ta.matrix_parent_inverse = Matrix()
        ms.append((principled(mt), .35))
        letra(a.get("nombre", "Mensaje"), -w * .37, .0145, .0058)
        letra(a.get("texto", ""), -w * .37, .0065, .0052, ancho=w * .76)

        def f(t, M):
            s = t - t0
            q = 0 if s <= 0 else 1 - math.exp(-s * 14)
            p["mat"].inputs["Emission Strength"].default_value = 1.6 * q
            clave(p["mat"].inputs["Emission Strength"], "default_value")
            for i, (m, b) in enumerate(ms):
                m.inputs["Emission Strength"].default_value = 1.5 * b * (q if i == 0 else suave((s - .12) / .3))
                clave(m.inputs["Emission Strength"], "default_value")
            p["luz"].energy = .55 * q * (1 + .04 * deriva(t * 4, 2))
            clave(p["luz"], "energy")
            if 0 < s < .5:
                M[k] = Matrix.Translation((.0016 * math.sin(s * 160), 0, 0)) @ M[k]
        return f

    # ---- aire
    def a_vapor(self, a):
        """Vapor de verdad: un volumen con ruido que sube, se abre y se deshace."""
        u, v = self.E.limites(a["id"])
        e, t0 = a.get("escala", 1), self.cuando(a)
        an, al = .10 * e, .30 * e
        c = ((u.x + v.x) / 2, v.y + al / 2 - .012, (u.z + v.z) / 2)
        o = self.E.caja3("vapor", (0, 0, 0), (an * 2, al, an * 2), None)
        o.location = P(*c)
        m = bpy.data.materials.new("vapor")
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        L = nt.links.new
        co, sep, sal = nodo(nt, "ShaderNodeTexCoord"), nodo(nt, "ShaderNodeSeparateXYZ"), nodo(nt, "ShaderNodeOutputMaterial")
        mp = nodo(nt, "ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (2.3, 2.3, 1.05)
        n = nodo(nt, "ShaderNodeTexNoise", noise_dimensions="4D")
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value, n.inputs["Distortion"].default_value = 1.9, 4, .9
        L(co.outputs["Generated"], mp.inputs[0]); L(mp.outputs[0], n.inputs["Vector"]); L(co.outputs["Generated"], sep.inputs[0])

        def mate(op, x, y=None, z=None):
            q = nodo(nt, "ShaderNodeMath", operation=op)
            for i, s in enumerate((x, y, z)):
                if s is None:
                    continue
                if isinstance(s, (int, float)):
                    q.inputs[i].default_value = s
                else:
                    L(s, q.inputs[i])
            return q.outputs[0]
        dx, dy, zz = mate("SUBTRACT", sep.outputs[0], .5), mate("SUBTRACT", sep.outputs[1], .5), sep.outputs[2]
        r = mate("SQRT", mate("ADD", mate("MULTIPLY", dx, dx), mate("MULTIPLY", dy, dy)))
        radio = mate("MULTIPLY_ADD", zz, .26, .14)
        cae = mate("MAXIMUM", mate("SUBTRACT", 1, mate("DIVIDE", r, radio)), 0)
        arriba = mate("MULTIPLY", mate("POWER", mate("SUBTRACT", 1, zz), 1.3), mate("MINIMUM", mate("MULTIPLY", zz, 12), 1))
        hebra = mate("MAXIMUM", mate("MULTIPLY", mate("SUBTRACT", n.outputs[0], .47), 5), 0)
        den = mate("MULTIPLY", mate("MULTIPLY", hebra, cae), arriba)
        fu = nodo(nt, "ShaderNodeMath", operation="MULTIPLY")
        L(den, fu.inputs[0])
        vol = nodo(nt, "ShaderNodeVolumePrincipled")
        vol.inputs["Color"].default_value = (.95, .95, .95, 1)
        vol.inputs["Anisotropy"].default_value = .35
        L(fu.outputs[0], vol.inputs["Density"]); L(vol.outputs[0], sal.inputs["Volume"])
        o.data.materials.append(m)
        total = 42 / e * (a.get("fuerza", .2) / .2)

        def f(t, M):
            k = 1 - suave((t - t0) / a["acaba"]) if a.get("acaba") else 1
            fu.inputs[1].default_value = total * k
            clave(fu.inputs[1], "default_value")
            mp.inputs["Location"].default_value = (.06 * deriva(t * .5, 1), .05 * deriva(t * .4, 5), -t * .33)
            clave(mp.inputs["Location"], "default_value")
            n.inputs["W"].default_value = t * .22
            clave(n.inputs["W"], "default_value")
            if a["id"] in M:
                o.location = P(*(Vector(c) + M[a["id"]].to_translation() - self.E.base[a["id"]].to_translation()))
                clave(o, "location")
        return f

    def a_polvo(self, a):
        me = bpy.data.meshes.new("mota")
        me.from_pydata([(0, 0, .0011), (.0011, 0, 0), (0, .0011, 0), (-.0011, 0, 0), (0, -.0011, 0), (0, 0, -.0011)], [], [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 1), (5, 2, 1), (5, 3, 2), (5, 4, 3), (5, 1, 4)])
        me.materials.append(material("mota", (.9, .88, .84, 1), .9))
        c, m = a.get("centro") or [0, 1.1, -.6], a.get("medida") or [2.6, 1.8, 2.2]
        for i in range(a.get("n", 90)):
            o = bpy.data.objects.new("mota", me)
            self.E.col.objects.link(o)
            o.visible_shadow = False
            p = [c[j] + (azar(i * 7.3 + j * 1.9) - .5) * m[j] for j in range(3)]
            for q in range(4):  # deriva lenta: con cuatro puntos y curva suave basta
                t = self.E.seg * q / 3
                o.location = P(*(p[j] + (.024, -.02, .018)[j] * (.5 + azar(i * 3 + j)) * t + .02 * deriva(t * .6, i + j) for j in range(3)))
                clave(o, "location", frame=1 + q * (bpy.context.scene.frame_end - 1) / 3)
        return lambda t, M: None

    def a_lluvia(self, a):
        E, v = self.E, 7.5
        alto = 5 + v * E.seg
        ver, car = [], []
        for i in range(int(150 * alto)):
            x, z, y, l = (azar(i) - .5) * 9, (azar(i + .4) - .55) * 9, azar(i + .7) * alto, .10 + .10 * azar(i + .2)
            b = len(ver)
            ver += [P(x + y * .05, y, z), P(x + y * .05 + .0022, y, z), P(x + (y + l) * .05 + .0011, y + l, z)]
            car.append((b, b + 1, b + 2))
        m = material("gota", (.75, .82, 1, 1), .15)
        pon(principled(m), "Emission Color", color("#8FA4C8"))
        pon(principled(m), "Emission Strength", .45)
        o = E.malla("lluvia", ver, car, m)
        o.visible_shadow = False
        aro = material("aro", (.8, .87, 1, 1), .08)
        an = []
        for i in range(70):
            bpy.ops.mesh.primitive_torus_add(major_radius=1, minor_radius=.05, major_segments=28, minor_segments=5)
            q = bpy.context.object
            q.data.materials.append(aro)
            q.visible_shadow = False
            an.append(q)

        def f(t, M):
            o.location = P(-v * t * .05, -v * t, 0)
            clave(o, "location")
            for i, q in enumerate(an):
                c = t * 1.7 + azar(i + 8)
                k, n = c % 1, int(c)
                q.location = P((azar(i * 3 + n) - .5) * 5, .004, (azar(i * 5 + n) - .6) * 6)
                q.scale = (.006 + .055 * k, .006 + .055 * k, .05 * (1 - k) + .001)
                clave(q, "location"); clave(q, "scale")
        return f

    def a_cortina(self, a):
        """Tela con caída: tres formas guardadas que se mezclan con el viento."""
        ve, hechas = a["ventana"], []
        me = material("tela", color(a.get("color", "#8D8378")), .95)
        pon(principled(me), "Transmission Weight", .0)
        for s in (-1, 1):
            w, h, nx, ny = .62, 1.5, 46, 40
            v = [(w * (i / nx - .5), h * (.5 - j / ny)) for j in range(ny + 1) for i in range(nx + 1)]
            car = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i) for j in range(ny) for i in range(nx)]
            B = mat3(ve["pos"]) @ Matrix.Rotation(ve["giro"], 4, "Y") @ Matrix.Translation((s * .47, .66, .11))
            pt = lambda x, y, z: C @ (B @ Vector((x, y, z)))
            plie = lambda x, q: .024 * math.sin(x * 46 + s) * (1 - q * .25) + .007 * math.sin(x * 113 + s * 2 + q * 2)
            Q = [(h / 2 - y) / h for _, y in v]
            o = self.E.malla("cortina", [pt(x, y, plie(x, q)) for (x, y), q in zip(v, Q)], car, me, True)
            o.shape_key_add(name="quieta", from_mix=False)
            V, ll = a.get("viento", .16), []
            for fn in (lambda x, q: V * q * q, lambda x, q: V * q * q * math.cos(q * 3 - x * 4 - s), lambda x, q: -V * q * q * math.sin(q * 3 - x * 4 - s)):
                k = o.shape_key_add(name="viento", from_mix=False)
                k.slider_min, k.slider_max = -2, 2
                for i, ((x, y), q) in enumerate(zip(v, Q)):
                    k.data[i].co = pt(x, y, plie(x, q) + fn(x, q))
                ll.append(k)
            hechas.append(ll)

        def f(t, M):
            v = .55 + .45 * deriva(t * .7, 3)
            for ll in hechas:
                for k, x in zip(ll, (.6 * v, .4 * v * math.sin(t * 1.9), .4 * v * math.cos(t * 1.9))):
                    k.value = x
                    clave(k, "value")
        return f


# ---------------------------------------------------------------- cámara y dibujo
def camara_en(ks, u):
    a, b = ks[0], ks[-1]
    for i in range(len(ks) - 1):
        if ks[i]["t"] <= u <= ks[i + 1]["t"]:
            a, b = ks[i], ks[i + 1]
            break
    k = 0 if b["t"] <= a["t"] or u < a["t"] else suave((u - a["t"]) / (b["t"] - a["t"]))
    m = a.get("mira") or [0, 0, 0]
    return Vector(a["pos"]).lerp(Vector(b["pos"]), k), Vector(m).lerp(Vector(b.get("mira") or m), k)


def ajustes(sc, t, amb):
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = t["ancho"], t["alto"], 100
    for motor in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            sc.render.engine = motor
            break
        except TypeError:
            continue
    e = sc.eevee
    for k, v in {"taa_render_samples": t.get("muestras", 32), "use_raytracing": True, "use_shadows": True, "shadow_ray_count": 2, "shadow_step_count": 6,
                 "volumetric_tile_size": "4", "volumetric_samples": 64, "use_volumetric_shadows": False, "volumetric_end": 14.0, "bokeh_max_size": 60}.items():
        try:
            setattr(e, k, v)
        except (AttributeError, TypeError):
            pass
    for k, v in (t.get("ajustes") or {}).items():  # solo para medir
        setattr(e, k, v)
    if t.get("rayos"):
        e.ray_tracing_options.resolution_scale = t["rayos"]
    sc.render.use_motion_blur = t.get("barrido", True)
    sc.render.motion_blur_shutter = .4
    try:
        e.motion_blur_steps = 1
    except AttributeError:
        pass
    sc.view_settings.view_transform = "AgX"
    looks = [x.identifier for x in sc.view_settings.bl_rna.properties["look"].enum_items]
    for l in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try:
            sc.view_settings.look = l
            break
        except TypeError:
            continue
    w = bpy.data.worlds.new("mundo")
    sc.world = w
    w.use_nodes = True
    f = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    f.inputs[0].default_value, f.inputs[1].default_value = color(amb["mundo"][0]), amb["mundo"][1]
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 96


def main():
    trabajo, carpeta = sys.argv[sys.argv.index("--") + 1:][:2]
    t = json.load(open(trabajo, encoding="utf-8"))
    d, fps = t["escena"], t["fps"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    sc = bpy.context.scene
    n = t["cuadros"]
    sc.render.fps, sc.frame_start, sc.frame_end = fps, 1, n
    amb = AMBIENTES.get(d.get("ambiente"), AMBIENTES["recuerdo"])
    ajustes(sc, t, amb)
    E = Escena(d, t["modelos"])
    E.armar()
    for l in bpy.data.lights:
        if hasattr(l, "shadow_maximum_resolution"):
            l.shadow_maximum_resolution = .0004
    if not any(o.get("forma") == "cuarto" for o in d.get("objetos") or []):  # de noche y afuera: cielo casi negro y una luna que recorta
        fo = next(x for x in sc.world.node_tree.nodes if x.type == "BACKGROUND")
        fo.inputs[1].default_value = .07
        l = bpy.data.lights.new("luna_afuera", "SUN")
        l.color, l.energy, l.angle = color("#A9BCE8")[:3], 2.6 if d.get("ambiente") == "ausencia" else .5, R(3)
        o = bpy.data.objects.new("luna_afuera", l)
        sc.collection.objects.link(o)
        o.rotation_mode, o.rotation_quaternion = "QUATERNION", (P(.6, -1.0, .75)).to_track_quat("-Z", "Y")
    # relleno: una luz grande y tenue cerca de lo que mira la cámara, para que nada importante quede en negro
    k = d["camara"][-1]
    m, q = P(*(k.get("mira") or (0, 0, 0))), P(*k["pos"])
    l = bpy.data.lights.new("relleno", "AREA")
    l.size, l.color = 1.4, color("#AFC0E6" if d.get("ambiente") == "ausencia" else "#FFC890")[:3]
    di = max(.7, min(2.2, (q - m).length))
    l.energy = 3.2 * di * di
    o = bpy.data.objects.new("relleno", l)
    sc.collection.objects.link(o)
    hacia = (q - m).normalized()
    o.location = m + (hacia + Vector((-hacia.y, hacia.x, 0)) * .9 + Vector((0, 0, .55))).normalized() * di
    o.rotation_mode, o.rotation_quaternion = "QUATERNION", (m - o.location).to_track_quat("-Z", "Y")
    vida = Vida(E)
    cam = bpy.data.cameras.new("camara")
    co = bpy.data.objects.new("camara", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    co.rotation_mode = "QUATERNION"
    cam.sensor_fit, cam.angle, cam.clip_start = "VERTICAL", R(d.get("lente") or 42), .02
    cam.dof.use_dof = bool(d.get("desenfoque"))
    cerca = (Vector(d["camara"][-1]["pos"]) - Vector(d["camara"][-1].get("mira") or (0, 0, 0))).length
    cam.dof.aperture_fstop = lim(1.9 * (1.9 / max(cerca, .2)) ** 1.15, 1.6, 16)
    actor = next((a["id"] for a in d.get("actos") or [] if a["verbo"] in ("avisa", "suena", "cae") and a.get("id") in E.obj), None)
    if actor:
        u, v = E.limites(actor)
        actor = (u + v) / 2
    ks = d["camara"]
    movidos = [k for k in E.obj if any(a.get("id") == k and a["verbo"] in ("cae", "desliza", "mece", "seva", "suena", "gira", "abre", "avisa") for a in d.get("actos") or [])]
    previo = None
    ini = time.time()
    for i in range(n):
        CLAVE[0] = i + 1
        s = i / fps
        M = {k: m.copy() for k, m in E.base.items()}
        vida.exp = 1.0
        for f in vida.fs:
            f(s, M)
        for k in movidos:
            o = E.obj[k]
            loc, rot, _ = (C @ M[k] @ CI).decompose()
            o.location, o.rotation_quaternion = loc, rot
            clave(o, "location"); clave(o, "rotation_quaternion")
        sc.view_settings.exposure = amb["exp"] + math.log2(max(.02, vida.exp))
        clave(sc.view_settings, "exposure")
        # cámara en mano, con peso
        p, m = camara_en(ks, i / max(1, n - 1))
        k = d.get("pulso", 1)
        q = p + Vector((.012 * k * deriva(s * .9, 1), .009 * k * deriva(s * .8, 6), 0))
        rot = (P(*m) - P(*p)).to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), R(.28) * k * deriva(s * .6, 9)) @ Quaternion((1, 0, 0), R(.16) * k * deriva(s * 1.1, 12))
        if previo and previo.dot(rot) < 0:
            rot.negate()
        previo = rot.copy()
        co.location, co.rotation_quaternion = P(*q), rot
        clave(co, "location"); clave(co, "rotation_quaternion")
        ve = (m - p).normalized()
        cam.dof.focus_distance = (actor - p).dot(ve) if actor else (m - p).length
        clave(cam.dof, "focus_distance")
    print(f"PREPARADO {time.time() - ini:.1f}", flush=True)
    solo = t.get("solo")
    os.makedirs(carpeta, exist_ok=True)
    for i in solo if solo is not None else range(n):
        sc.frame_set(i + 1)
        sc.render.filepath = os.path.join(carpeta, f"c{i:05d}.jpg")
        bpy.ops.render.render(write_still=True)
        print(f"CUADRO {i + 1}/{n} {time.time() - ini:.1f}", flush=True)
    print("LISTO", flush=True)


main()
