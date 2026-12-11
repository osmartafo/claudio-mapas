"""Disco permanente, limpieza de videos viejos y arranque sin volumen (errores #1 y #3 de la auditoría)."""
from pruebas import _entorno  # noqa: F401
from pruebas._entorno import correr
from pruebas.test_bot import BaseBot
import os, time, unittest
from unittest import mock

from story import bot, ajustes, datos


class Volumen(unittest.TestCase):
    def test_railway_sin_data_falta_volumen(self):
        with mock.patch.dict(os.environ, {"RAILWAY_ENVIRONMENT": "production"}, clear=False), \
                mock.patch("os.path.isdir", return_value=False), mock.patch.dict(os.environ, {"STORY_DATOS": ""}):
            self.assertTrue(datos.falta_volumen())

    def test_en_la_computadora_no_se_queja(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("RAILWAY_")}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertFalse(datos.falta_volumen())


class Limpieza(BaseBot):
    def test_borra_lo_pesado_y_deja_el_guion(self):
        carpeta = os.path.join(self.tmp, "videos", "tema")
        os.makedirs(carpeta)
        viejo = time.time() - 30 * 86400
        for n in ("video_noche.mp4", "voz.mp3", "spec.json", "palabras.json"):
            ruta = os.path.join(carpeta, n)
            open(ruta, "w").write("x")
            os.utime(ruta, (viejo, viejo))
        open(os.path.join(carpeta, "nuevo.mp4"), "w").write("x")
        self.assertEqual(datos.limpiar_videos(os.path.dirname(carpeta)), 2)
        self.assertEqual(sorted(os.listdir(carpeta)), ["nuevo.mp4", "palabras.json", "spec.json"])


    def test_borra_cuadros_3d_viejos_y_copias_de_ayer(self):  # error #5
        carpeta = os.path.join(self.tmp, "videos", "tema")
        cuadros = os.path.join(carpeta, "escena3d_00")
        os.makedirs(cuadros)
        open(os.path.join(cuadros, "c00000.jpg"), "w").write("x")
        viejo, ayer = time.time() - 30 * 86400, time.time() - 2 * 86400
        os.utime(cuadros, (viejo, viejo))
        for n in ("video_noche_ig0.mp4", "video_noche_tg.mp4", "video_noche.mp4"):
            ruta = os.path.join(carpeta, n)
            open(ruta, "w").write("x")
            os.utime(ruta, (ayer, ayer))
        datos.limpiar_videos(os.path.dirname(carpeta))
        self.assertEqual(sorted(os.listdir(carpeta)), ["video_noche.mp4"])

    def test_sin_disco_falla_antes_de_pagar(self):  # error #5
        from story import fabrica, guionista
        lleno = mock.Mock(free=100 * 1024 ** 2)
        with mock.patch.object(datos.shutil, "disk_usage", return_value=lleno), \
                mock.patch.object(guionista, "escribir_curiosidad") as cur, mock.patch.object(guionista, "escribir") as esc:
            with self.assertRaises(RuntimeError) as ctx:
                fabrica.hacer_video("¿Por qué bostezamos?", aviso=lambda *a: None)
        self.assertIn("poco disco", str(ctx.exception))
        cur.assert_not_called()
        esc.assert_not_called()


class Arranque(BaseBot):
    class _App:
        def __init__(self):
            self.mensajes = []
            app = self

            class _Bot:
                async def send_message(self, chat, texto, **k):
                    app.mensajes.append((chat, texto))
            self.bot = _Bot()

    def test_sin_volumen_no_enciende_el_piloto_y_avisa(self):
        app = self._App()
        with mock.patch.object(datos, "falta_volumen", return_value=True), mock.patch.object(ajustes, "_leer", return_value={}), \
                mock.patch.object(ajustes, "fijar_piloto") as fijar, mock.patch.object(ajustes, "_escribir"), \
                mock.patch.object(ajustes, "piloto", return_value={"activo": False, "por_dia": 1}):
            correr(bot.avisar_actualizacion(app))
        fijar.assert_not_called()
        self.assertTrue(any("disco permanente" in t for _, t in app.mensajes))

    def test_con_volumen_la_primera_vez_si_lo_enciende(self):
        app = self._App()
        with mock.patch.object(datos, "falta_volumen", return_value=False), mock.patch.object(ajustes, "_leer", return_value={}), \
                mock.patch.object(ajustes, "fijar_piloto") as fijar, mock.patch.object(ajustes, "_escribir"), \
                mock.patch.object(ajustes, "piloto", return_value={"activo": True, "por_dia": 1}):
            correr(bot.avisar_actualizacion(app))
        fijar.assert_called_once()


class Permisos(unittest.TestCase):
    def test_un_valor_que_no_es_numero_no_tumba_el_arranque(self):
        self.assertEqual(bot._permitidos("123, @osmar,456"), {123, 456})
        self.assertEqual(bot._permitidos(""), set())


if __name__ == "__main__":
    unittest.main()
