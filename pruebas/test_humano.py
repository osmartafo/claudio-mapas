"""El revisor de "suena a persona" (story/humano.py). Todo en código, sin créditos."""
from pruebas import _entorno  # noqa: F401
from pruebas._entorno import Base
import json, os

from story import amor, guionista, humano

HUMANO = ("Durante un año le revisé el celular a mi novio todas las noches, mientras dormía. Nunca le encontré nada, y eso me ponía peor. "
          "Le armé un pleito por una compañera del trabajo. No se lo di. Le dije que la verdad. Pero yo seguía buscando, porque algo tenía que haber. "
          "Hasta me dio su contraseña. Se fue un jueves.")


class Huellas(Base):
    def test_una_persona_pasa(self):
        self.assertEqual(humano.huellas(HUMANO, "Él todavía cree que me dejó por celosa."), [])

    def test_formulas(self):
        malo = humano.huellas("Entonces me di cuenta de que lo quería. En conclusión, es crucial hablar.")
        self.assertIn("en conclusion", malo[0])
        self.assertIn("me di cuenta de que", malo[0])

    def test_espejos(self):
        self.assertEqual(len(humano.espejos("No te salva llena. Te salva vacía. Si manejas pegado, no te recibe. Te golpea.")), 2)
        self.assertTrue(humano.huellas("Hola.", "Uno puso el dinero. El otro puso todo lo demás."))
        self.assertEqual(humano.espejos("No se lo di. Se quedó un rato con la mano estirada."), [])

    def test_una_sola_vez_se_permite_en_el_texto(self):
        self.assertEqual(humano.huellas("No es una almohada. Es una bolsa con agujeros."), [])

    def test_ritmo_parejo(self):
        self.assertIn("miden casi lo mismo", " ".join(humano.huellas("La casa era muy grande y fría. " * 1 + " ".join(
            f"Mi {x} llegaba tarde todos los días." for x in ("tío", "papá", "jefe", "primo", "perro", "vecino", "hermano", "abuelo")))))

    def test_vacio_y_raro(self):
        for t in ("", None, "...", 5):
            self.assertEqual(humano.huellas(t), [])

    def test_las_seis_muestras_suenan_a_persona(self):
        def lee(n):
            with open(os.path.join(os.path.dirname(__file__), n), encoding="utf-8") as f:
                return json.load(f)
        for p, m in lee("amor_muestras.json").items():
            self.assertEqual(humano.huellas("\n".join(l["texto"] for l in amor.normalizar(m)), m["reflexion"]), [], p)
        self.assertEqual(humano.huellas("\n".join(l["texto"] for l in lee("corto_terror.json")["lineas"])), [])
        self.assertEqual(humano.huellas(lee("curiosidad_muestra.json")["guion"]), [])

    def test_los_guionistas_lo_saben_desde_el_principio(self):
        self.assertIn("frases en espejo", guionista.PROMPT_GUION)
        self.assertIn("frases en espejo", guionista.PROMPT_GUION_CURIOSIDAD)
