"""monitor.py: limpieza de secretos, registro de errores y servidor web (solo en 127.0.0.1)."""
from pruebas import _entorno
from pruebas._entorno import Base
import http.client, json, logging, os, threading, unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from story import monitor


class Limpiar(Base):
    def test_quita_tokens_conocidos(self):
        texto = ("url?access_token=EAAabc123&x=1 sk-ant-api03-zzz GOCSPX-abc_def bot123456789:AAAbbbCCC "
                 "Authorization: Bearer ya29.qwerty EAA" + "Z" * 30)
        t = monitor.limpiar(texto)
        for secreto in ("EAAabc123", "sk-ant-api03-zzz", "GOCSPX-abc_def", "AAAbbbCCC", "ya29.qwerty", "Z" * 30):
            self.assertNotIn(secreto, t)

    def test_quita_valores_de_variables_de_entorno(self):
        with mock.patch.dict(os.environ, {"LLAVE_RARA": "valor-secreto-muy-largo-123"}):
            self.assertNotIn("valor-secreto-muy-largo-123", monitor.limpiar("error con valor-secreto-muy-largo-123"))

    @unittest.expectedFailure  # error #21
    def test_quita_tokens_que_solo_viven_en_archivos(self):
        # el refresh de YouTube y el token de TikTok se guardan en archivos, no en variables: limpiar no los conoce
        t = monitor.limpiar('{"refresh_token": "1//0gAbCdEf", "access_token": "act.1234567890abcdef"}')
        self.assertNotIn("1//0gAbCdEf", t)
        self.assertNotIn("act.1234567890abcdef", t)


class Filtro(Base):
    def test_el_filtro_limpia_mensaje_y_rastro_antes_de_imprimir(self):  # error #4
        import io
        salida = io.StringIO()
        log = logging.getLogger("prueba_filtro")
        log.propagate = False
        h = logging.StreamHandler(salida)
        log.addHandler(h)
        self.addCleanup(log.removeHandler, h)
        monitor.instalar_filtro(log)
        try:
            raise RuntimeError("url?fields=x&access_token=EAAsecreto123456789012345")
        except RuntimeError:
            log.exception("publicar %s", "fb EAAotro123456789012345678")
        self.assertNotIn("EAAsecreto", salida.getvalue())
        self.assertNotIn("EAAotro", salida.getvalue())
        self.assertIn("publicar fb", salida.getvalue())


class Registro(Base):
    def test_guarda_los_ultimos_200_limpios(self):
        for i in range(205):
            monitor.registrar("prueba", f"error {i} sk-ant-secreto")
        lista = json.load(open(monitor.ARCHIVO))
        self.assertEqual(len(lista), 200)
        self.assertEqual(lista[-1]["mensaje"], "error 204 sk-ant-***")

    def test_captura_logging_exception(self):
        log = logging.getLogger("prueba_monitor")
        log.addHandler(monitor._Captura())
        log.propagate = False
        try:
            raise ValueError("token=abc123")
        except ValueError:
            log.exception("falló algo")
        d = json.load(open(monitor.ARCHIVO))[-1]
        self.assertIn("ValueError", d["mensaje"])
        self.assertNotIn("abc123", d["mensaje"] + d["detalle"])


class Web(Base):
    def setUp(self):
        super().setUp()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), monitor._Web)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.video = os.path.join(self.tmp, "v.mp4")
        open(self.video, "wb").write(bytes(range(100)))
        with mock.patch.dict(os.environ, {"STORY_DOMINIO": "bot.example"}):
            url = monitor.compartir_video(self.video)
        self.ruta = url.split("bot.example", 1)[1]

    def pedir(self, ruta, headers=None, metodo="GET"):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        c.request(metodo, ruta, headers=headers or {})
        r = c.getresponse()
        cuerpo = r.read()
        c.close()
        return r.status, dict(r.getheaders()), cuerpo

    def test_salud(self):
        s, _, cuerpo = self.pedir("/salud")
        self.assertEqual(s, 200)
        self.assertTrue(json.loads(cuerpo)["vivo"])

    def test_video_publico_completo_y_por_rango(self):
        s, h, cuerpo = self.pedir(self.ruta)
        self.assertEqual((s, cuerpo), (200, bytes(range(100))))
        s, h, cuerpo = self.pedir(self.ruta, {"Range": "bytes=10-19"})
        self.assertEqual((s, cuerpo, h["Content-Range"]), (206, bytes(range(10, 20)), "bytes 10-19/100"))
        self.assertEqual(self.pedir("/v/otro.mp4")[0], 404)

    @unittest.expectedFailure  # error #21
    def test_rango_final_da_los_ultimos_bytes(self):
        s, h, cuerpo = self.pedir(self.ruta, {"Range": "bytes=-10"})
        self.assertEqual(cuerpo, bytes(range(90, 100)))

    @unittest.expectedFailure  # error #21
    def test_rango_fuera_del_archivo_da_416(self):
        s, h, cuerpo = self.pedir(self.ruta, {"Range": "bytes=500-"})
        self.assertEqual(s, 416)

    @unittest.expectedFailure  # error #21
    def test_errores_no_son_publicos(self):
        monitor.registrar("bot", "tema secreto del próximo video")
        s, _, _ = self.pedir("/errores")
        self.assertIn(s, (401, 403, 404))
