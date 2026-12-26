"""Los dos auditores de contenido (story/cerebros.py): sin gastar créditos."""
from pruebas import _entorno  # noqa: F401
from pruebas._entorno import Base
import json, os
from unittest import mock

from story import amor, cerebros

TEXTO = "Durante un año le revisé el celular a mi novio. Yo quería encontrar algo. No le presté el mío. Se fue esa noche. El mensaje era para mí."
CITAS = {"quiere": "Yo quería encontrar algo", "hace_mal": "le revisé el celular a mi novio", "le_cuesta": "Se fue esa noche", "se_descubre": "El mensaje era para mí"}


def notas(n):
    return {k: n for k in cerebros.NOTAS}


def historia(nombre, n):
    return {"confesion": nombre, "hace_mal": "b", "le_cuesta": "c", "notas": notas(n)}


class Preparar(Base):
    def test_escoge_la_mejor(self):
        llamar = mock.Mock(return_value={"historias": [historia("a", 3), historia("b", 5), historia("c", 4)]})
        self.assertEqual(cerebros.preparar("idea", "amor", None, llamar)["confesion"], "b")
        self.assertEqual(llamar.call_count, 1)

    def test_si_todas_son_flojas_pide_otras_una_sola_vez(self):
        llamar = mock.Mock(return_value={"historias": [historia("a", 3)]})
        self.assertEqual(cerebros.preparar("idea", "terror", None, llamar)["confesion"], "a")
        self.assertEqual(llamar.call_count, 2)
        self.assertIn("poco en juego", llamar.call_args.args[2])

    def test_basura_o_sin_red_no_tumban_el_video(self):
        for r in ({}, [], {"historias": "x"}, {"historias": ["x", {"confesion": "a"}]}):
            self.assertIsNone(cerebros.preparar("i", "amor", None, mock.Mock(return_value=r)))
        self.assertIsNone(cerebros.preparar("i", "amor", None, mock.Mock(side_effect=ValueError("sin red"))))
        self.assertEqual(cerebros.ficha(None), "")


class Auditar(Base):
    def con(self, **d):
        return cerebros.auditar(TEXTO, None, mock.Mock(return_value=dict({"pruebas": CITAS, "notas": notas(4), "ordenes": []}, **d)))

    def test_aprueba_lo_bueno(self):
        r = self.con()
        self.assertEqual((r["aprobado"], r["total"], r["ordenes"]), (True, 20, []))

    def test_una_cita_inventada_no_pasa(self):
        """La IA suele decir que sí está: si la frase no sale del guion, cuenta como que falta."""
        r = self.con(pruebas=dict(CITAS, le_cuesta="Perdió su casa y a toda su familia"))
        self.assertFalse(r["aprobado"])
        self.assertIn("lo que perdió", r["ordenes"][0])

    def test_poco_en_juego_no_pasa_y_dice_que_subir(self):
        r = self.con(notas=dict(notas(4), apuesta=1, te_toca=1))
        self.assertFalse(r["aprobado"])
        self.assertIn("apuesta", r["ordenes"][0])

    def test_notas_raras(self):
        self.assertEqual(cerebros.total({"personaje": 99, "apuesta": "4", "sorpresa": None, "te_toca": "x", "se_ve": -3}), 5 + 4 + 1 + 1 + 1)
        self.assertEqual(cerebros.total(None), 5)
        self.assertEqual(cerebros.total({"personaje": float("inf")}), 5)

    def test_si_no_contestan_no_estorban(self):
        for ll in (mock.Mock(side_effect=ValueError("x")), mock.Mock(return_value={}), mock.Mock(return_value=[])):
            r = cerebros.auditar(TEXTO, None, ll)
            self.assertEqual((r["aprobado"], r["ordenes"]), (True, []))


class Contenido(Base):
    def test_las_muestras_no_son_la_misma_historia(self):
        d = json.load(open(os.path.join(os.path.dirname(__file__), "amor_muestras.json"), encoding="utf-8"))
        self.assertEqual(len({m["objeto"] for m in d.values()}), 4)

    def test_las_instrucciones_ya_no_piden_el_secreto_lindo(self):
        for viejo in ("culpa chiquita", "Nadie es el malo"):
            self.assertNotIn(viejo, amor.SISTEMA)
