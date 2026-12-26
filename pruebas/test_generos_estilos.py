"""generos.py y estilos.py."""
from pruebas import _entorno
from pruebas._entorno import Base
import json, os

from story import generos, estilos


class Generos(Base):
    def test_amor_prendido_por_defecto(self):
        self.assertFalse(generos.apagado("amor"))
        self.assertFalse(generos.apagado("terror"))
        self.assertFalse(generos.apagado(None))
        self.assertIn("amor", generos.aviso("amor"))
        self.assertTrue(generos.aviso("otro"))

    def test_se_apaga_con_la_variable(self):
        import importlib
        from unittest import mock
        with mock.patch.dict(os.environ, {"STORY_APAGADOS": "amor"}):
            g = importlib.reload(generos)
            self.assertTrue(g.apagado("amor"))
        importlib.reload(generos)


class Estilos(Base):
    def test_forzar_respeta_lo_pedido(self):
        e = estilos.elegir({"cerebro": "detective", "paleta": "neon", "look": "satelite"})
        self.assertEqual(e["cerebro"], "detective")
        self.assertEqual(e["paleta"], "neon")
        self.assertEqual(e["look"], "satelite")

    def test_forzar_con_valor_que_no_existe_se_ignora(self):
        e = estilos.elegir({"cerebro": "no-existe"})
        self.assertIn(e["cerebro"], estilos.CEREBROS)

    def test_la_voz_sale_de_la_lista(self):
        for _ in range(10):
            e = estilos.elegir()
            self.assertIn(e["voz"], [v["id"] for v in estilos._voces()])

    def test_no_repite_narrador_de_los_ultimos_tres(self):
        ultimos = list(estilos.CEREBROS)[:3]
        json.dump([{"cerebro": c} for c in ultimos], open(estilos.HISTORIAL, "w"))
        for _ in range(15):
            self.assertNotIn(estilos.elegir()["cerebro"], ultimos)
            json.dump([{"cerebro": c} for c in ultimos], open(estilos.HISTORIAL, "w"))

    def test_historial_queda_en_carpeta_de_datos_y_con_tope(self):
        for _ in range(45):
            estilos.elegir()
        self.assertEqual(len(json.load(open(estilos.HISTORIAL))), 40)

    def test_voces_extra_por_variable(self):
        os.environ["STORY_VOCES"] = "vozA, vozB"
        try:
            ids = [v["id"] for v in estilos._voces()]
        finally:
            os.environ.pop("STORY_VOCES")
        self.assertIn("vozA", ids)
        self.assertIn("vozB", ids)

    def test_describir_e_instrucciones(self):
        e = {"cerebro": "detective", "voz": estilos.VOCES[0]["id"], "look": "noche", "paleta": "neon", "grafico": "caja"}
        d = estilos.describir(e)
        self.assertIn(estilos.CEREBROS["detective"]["nombre"], d)
        self.assertIn("Neón", d)
        self.assertIn(estilos.CEREBROS["documentalista"]["nombre"], estilos.instrucciones_guion({}))
