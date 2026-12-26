"""Los tres motores de animación (story/motores.py) y el dibujo que no se cae por una sola escena."""
from pruebas import _entorno  # noqa: F401
from pruebas._entorno import Base
import os, re
from unittest import mock

from story import guion_ficcion, guionista, motores, revisor, tres

RAIZ = _entorno.RAIZ


class Lista(Base):
    def test_cada_pagina_y_cada_toma_existen(self):
        for p in motores.PAGINAS.values():
            archivo = os.path.join(RAIZ, "assets", "motores", re.split(r"[?#]", p)[0])
            self.assertTrue(os.path.exists(archivo), archivo)
        for nombre, (pagina, toma, _) in motores.MUNDOS.items():
            with open(os.path.join(RAIZ, "assets", "motores", pagina + ".html"), encoding="utf-8") as f:
                self.assertRegex(f.read(), rf"\b{toma}\b", nombre)

    def test_nada_se_baja_de_internet(self):
        for f in os.listdir(os.path.join(RAIZ, "assets", "motores")):
            if f.endswith(".html"):
                with open(os.path.join(RAIZ, "assets", "motores", f), encoding="utf-8") as h:
                    self.assertFalse(re.findall(r'<(?:script|link)[^>]+(?:src|href)="https?://', h.read()), f)

    def test_lo_que_no_existe_no_es_un_motor(self):
        for e in ({}, None, {"mundo": "marte"}, {"mundo": ["faro"]}, {"mensaje": "  "}, {"blando": "queso"}, {"modelo": {"objetos": [1]}}):
            self.assertIsNone(motores.modelo(e))

    def test_textos_limpios_y_cortos(self):
        m = motores.modelo({"mensaje": "<b>hola</b> " + "x" * 200})
        self.assertLessEqual(len(m["texto"]), 60)
        self.assertNotIn("<", m["texto"])
        b = motores.modelo({"blando": "Gelatina", "palabra": "demasiado larga", "sabor": "nada", "molde": "x"})
        self.assertEqual((b["motor"], b["sabor"], b["molde"]), ("gelatina", "fresa", "flor"))

    def test_tope_por_video(self):
        es = [{"desde": str(i), "mundo": m} for i, m in enumerate(("faro", "calle", "cerezo", "faro"))] + [{"set": "s", "mundo": "velero", "modelo": {"objetos": [1]}}]
        salida = motores.aplicar(es)
        self.assertEqual(sum(1 for e in salida if (e.get("modelo") or {}).get("motor")), 2)
        self.assertEqual(len(salida), 3, "las de más se quitan; la que traía su set se queda con él")
        self.assertEqual(salida[-1]["modelo"], {"objetos": [1]})
        with mock.patch.dict(os.environ, {"STORY_MUNDOS_MAX": "0"}):
            self.assertEqual(motores.aplicar([{"mundo": "faro"}])[0]["tipo"], "ilustracion")

    def test_el_mensaje_termina_de_escribirse(self):
        for seg in (1.5, 3.0, 6.0):
            d = motores.para_dibujar(motores.modelo({"mensaje": "x" * 60}), seg, 15)
            self.assertLess(0.25 + 60 / d["guion"]["texto"][1][2], seg)

    def test_los_prompts_los_ofrecen(self):
        self.assertIn("faro (", guionista.PASO_DIRECCION)
        self.assertIn("faro (", guion_ficcion._plantilla(guion_ficcion.PASO_DIRECCION, "terror"))

    def test_el_revisor_los_acepta(self):
        guion = "uno dos tres cuatro cinco seis siete ocho nueve diez"
        es, _, _ = revisor.revisar_escenas([{"tipo": "3d", "modelo": {"objetos": [{"id": "a", "catalogo": "cup"}]}},
                                            {"desde": "cuatro cinco", "mundo": "faro"}], guion, "curiosidades")
        self.assertEqual((es[1]["tipo"], es[1]["modelo"]["motor"]), ("3d", "bahia"))


class Tolerancia(Base):
    def corto(self):
        from story.motor import Short
        s = Short.__new__(Short)
        s.escenas = [{"tipo": "3d", "modelo": {"objetos": [{"id": "x"}]}, "_t0": i, "_t1": i + 1} for i in range(3)]
        s._resolver_catalogo = lambda: None
        return s

    def test_una_escena_rota_no_tumba_a_las_demas(self):
        vueltas = []

        def pinta(trabajos, fps=15, **_):
            vueltas.append(len(trabajos))
            for _, seg, c in trabajos:
                if c.endswith("01"):
                    continue
                os.makedirs(c, exist_ok=True)
                for i in range(tres.cuadros_de(seg, fps)):
                    open(f"{c}/c{i:05d}.jpg", "w").close()
        s = self.corto()
        with mock.patch.object(tres, "render_paralelo", side_effect=pinta):
            s.preparar_3d(self.tmp)
        self.assertEqual(vueltas, [3, 1], "solo se repite la que faltó, una vez")
        self.assertEqual([e["tipo"] for e in s.escenas], ["3d", "ilustracion", "3d"])

    def test_en_un_corto_toma_prestada_la_mas_cercana(self):
        from story.ficcion import Corto
        c = Corto.__new__(Corto)
        rota, buena = {"_t0": 5.0}, {"_t0": 4.0, "_cuadros": "x", "_n": 30}
        c._sin_cuadros([rota], [buena, {"_t0": 0.0, "_cuadros": "y", "_n": 30}])
        self.assertEqual((rota["_cuadros"], rota["_n"]), ("x", 30))
        self.assertTrue(rota["_vaiven"])

    def test_la_luz_se_corrige_con_tres_cuadros(self):
        from PIL import Image
        import io, base64
        pedidos = []

        def jpg(v):
            b = io.BytesIO()
            Image.new("RGB", (20, 36), (v, v, v)).save(b, "JPEG")
            return "x," + base64.b64encode(b.getvalue()).decode()

        class Pag:
            exp = None

            def evaluate(self, codigo, dato=None):
                if "preparar" in codigo:
                    Pag.exp = dato[0].get("exposicion")
                else:
                    pedidos.append((Pag.exp, dato))
                    return jpg(255 if Pag.exp is None else 90)

            def __getattr__(self, n):
                return lambda *a, **k: None
        nav = mock.Mock()
        nav.new_page.return_value = Pag()
        tres._dibujar(nav, {"objetos": []}, 2.0, self.tmp, 608, 1080, 15, lambda: None)
        self.assertEqual(len([p for p in pedidos if p[0] is None]), 3)
        self.assertEqual(len([p for p in pedidos if p[0]]), 30)
