"""Publicación con HTTP simulado: Facebook, Instagram, YouTube y TikTok (éxito, 401, 500, reintentos y duplicados)."""
from pruebas import _entorno
from pruebas._entorno import Base, HTTPFalso, Resp
import json, os, time, unittest
from unittest import mock

import requests
from story import facebook, youtube, tiktok

TOKEN = "EAA" + "x" * 90


class ConMeta(Base):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.dict(os.environ, {"FACEBOOK_PAGE_ID": "pag", "FACEBOOK_PAGE_TOKEN": TOKEN, "INSTAGRAM_ID": "ig1"}),
                  mock.patch.dict(facebook._cache, clear=True), mock.patch.dict(facebook._subidos, clear=True),
                  mock.patch.object(facebook.time, "sleep"), mock.patch.object(facebook, "_duracion", return_value=40.0),
                  mock.patch.object(facebook, "_copia_para_instagram", side_effect=lambda r, *a: r)):
            p.start()
            self.addCleanup(p.stop)
        self.video = os.path.join(self.tmp, "video.mp4")
        open(self.video, "wb").write(b"\x00" * 1000)


class Facebook(ConMeta):
    def test_reel_publicado(self):
        http = HTTPFalso([("get", "/v21.0/pag", Resp(200, {"access_token": "EAApagina"})),
                          ("post", "/pag/video_reels", [Resp(200, {"video_id": "v1"}), Resp(200, {"success": True})]),
                          ("post", "rupload.facebook.com/video-upload", Resp(200, {"success": True}))]).instalar(self)
        liga = facebook.publicar_reel(self.video, "Título\n" + "d" * 3000)
        self.assertEqual(liga, "https://www.facebook.com/reel/v1")
        fin = [k for m, u, k in http.llamadas if m == "post" and "video_reels" in u][-1]["data"]
        self.assertEqual(fin["upload_phase"], "finish")
        self.assertEqual(fin["access_token"], "EAApagina")
        self.assertEqual(len(fin["description"]), 2000)

    def test_token_rechazado_da_error_claro(self):
        HTTPFalso([("get", "/v21.0/pag", Resp(400, {"error": {"message": "bad"}})),
                   ("post", "/pag/video_reels", Resp(401, {"error": {"message": "Invalid OAuth access token"}}))]).instalar(self)
        with self.assertRaises(RuntimeError) as ctx:
            facebook.publicar_reel(self.video, "t")
        self.assertIn("Meta dijo 401: Invalid OAuth access token", str(ctx.exception))

    def test_configurado_encuentra_token_con_otro_nombre(self):
        with mock.patch.dict(os.environ, {"FACEBOOK_PAGE_TOKEN": "", "OTRO_NOMBRE": TOKEN}):
            self.assertTrue(facebook.configurado())

    def test_los_get_no_llevan_el_token_en_la_url(self):  # error #4
        http = HTTPFalso([("get", "/v21.0/pag", Resp(200, {"access_token": "EAApagina"}))]).instalar(self)
        facebook._token()
        for m, u, k in http.llamadas:
            if m == "get":
                self.assertNotIn("access_token", k.get("params") or {})
                self.assertTrue(k["headers"]["Authorization"].startswith("Bearer "))

    @unittest.expectedFailure  # error #20
    def test_un_fallo_de_red_al_canjear_el_token_no_se_queda_para_siempre(self):
        http = HTTPFalso([("get", "/v21.0/pag", [requests.ConnectionError("caida"), Resp(200, {"access_token": "EAApagina"})])]).instalar(self)
        facebook._token()
        self.assertEqual(facebook._token(), "EAApagina")


class Instagram(ConMeta):
    def reglas(self, permalink):
        return [("get", "/v21.0/pag", Resp(200, {"access_token": "EAApagina"})),
                ("post", "/ig1/media_publish", Resp(200, {"id": "m1"})),
                ("post", "/ig1/media", Resp(200, {"id": "c1", "uri": "https://rupload.facebook.com/ig-api-upload/c1"})),
                ("post", "rupload.facebook.com/ig-api-upload", Resp(200, {"success": True})),
                ("get", "/v21.0/c1", Resp(200, {"status_code": "FINISHED"})),
                ("get", "/v21.0/m1", permalink)]

    def test_reel_en_instagram(self):
        http = HTTPFalso(self.reglas(Resp(200, {"permalink": "https://www.instagram.com/reel/abc/"}))).instalar(self)
        self.assertEqual(facebook.publicar_instagram(self.video, "texto"), "https://www.instagram.com/reel/abc/")
        self.assertEqual(http.cuantas("post", "media_publish"), 1)

    def test_contenedor_con_error_pasa_a_la_siguiente_receta(self):
        reglas = self.reglas(Resp(200, {"permalink": "https://www.instagram.com/reel/abc/"}))
        reglas[4] = ("get", "/v21.0/c1", [Resp(200, {"status_code": "ERROR", "status": "2207076"}), Resp(200, {"status_code": "FINISHED"})])
        reglas.append(("get", "graph.facebook.com", Resp(200, {})))  # diagnóstico
        http = HTTPFalso(reglas).instalar(self)
        with self.assertLogs(level="ERROR"):
            self.assertTrue(facebook.publicar_instagram(self.video, "texto").startswith("https://www.instagram.com/"))
        self.assertEqual(http.cuantas("post", "media_publish"), 1)

    def test_si_falla_la_liga_despues_de_publicar_no_publica_otra_vez(self):
        http = HTTPFalso(self.reglas(requests.ConnectionError("se cayó la red al pedir la liga"))).instalar(self)
        try:
            facebook.publicar_instagram(self.video, "texto")
        except Exception:
            pass
        self.assertEqual(http.cuantas("post", "media_publish"), 1, "el mismo reel se publicó varias veces")

    def test_si_media_publish_se_corta_pero_si_publico_regresa_la_liga(self):
        ahora = time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime())
        reglas = self.reglas(Resp(200, {"permalink": "x"}))
        reglas[1] = ("post", "/ig1/media_publish", requests.Timeout("sin respuesta"))
        reglas.insert(2, ("get", "/ig1/media", Resp(200, {"data": [{"id": "m1", "caption": "texto del reel", "timestamp": ahora,
                                                                     "permalink": "https://www.instagram.com/reel/xyz/"}]})))
        http = HTTPFalso(reglas).instalar(self)
        with mock.patch("time.sleep"):
            self.assertEqual(facebook.publicar_instagram(self.video, "texto del reel"), "https://www.instagram.com/reel/xyz/")
        self.assertEqual(http.cuantas("post", "media_publish"), 1)


class YouTube(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {"YOUTUBE_CLIENT_ID": "cid", "YOUTUBE_CLIENT_SECRET": "GOCSPX-sec"})
        p.start()
        self.addCleanup(p.stop)
        self.video = os.path.join(self.tmp, "v.mp4")
        open(self.video, "wb").write(b"\x00" * 100)
        json.dump({"refresh_token": "1//guardado"}, open(youtube.ARCHIVO, "w"))

    def reglas(self, inicio=None, subida=None):
        return [("post", "oauth2.googleapis.com/token", Resp(200, {"access_token": "ya29.acceso"})),
                ("post", "upload/youtube/v3/videos", inicio or Resp(200, {}, headers={"Location": "https://subida.example/abc"})),
                ("put", "subida.example", subida or Resp(200, {"id": "vid1"}))]

    def test_sube_en_privado_con_shorts_en_el_titulo(self):
        http = HTTPFalso(self.reglas()).instalar(self)
        self.assertTrue(youtube.configurado())
        self.assertEqual(youtube.subir(self.video, "Por qué Bolivia no tiene mar\n\nDescripción"), "https://youtube.com/shorts/vid1")
        cuerpo = json.loads([k for m, u, k in http.llamadas if "upload/youtube" in u][0]["data"])
        self.assertEqual(cuerpo["status"]["privacyStatus"], "private")
        self.assertTrue(cuerpo["snippet"]["title"].endswith("#Shorts"))
        self.assertLessEqual(len(cuerpo["snippet"]["title"]), 100)

    def test_error_500_al_iniciar(self):
        HTTPFalso(self.reglas(inicio=Resp(500, texto="backendError"))).instalar(self)
        with self.assertRaises(RuntimeError) as ctx:
            youtube.subir(self.video, "t\n")
        self.assertIn("YouTube dijo 500", str(ctx.exception))

    def test_permiso_vencido_pide_reconectar(self):
        HTTPFalso([("post", "oauth2.googleapis.com/token", Resp(400, {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}))]).instalar(self)
        with self.assertRaises(RuntimeError) as ctx:
            youtube.subir(self.video, "t\n")
        self.assertIn("/youtube", str(ctx.exception))

    def test_reconocer_y_guardar_la_conexion(self):
        self.assertTrue(youtube.parece_respuesta("http://localhost:8765/?code=4/abc&scope=x"))
        self.assertFalse(youtube.parece_respuesta("hola"))
        HTTPFalso([("post", "oauth2.googleapis.com/token", [Resp(200, {"refresh_token": "1//nuevo", "access_token": "a"}),
                                                            Resp(200, {"access_token": "ya29"})]),
                   ("get", "youtube/v3/channels", Resp(200, {"items": [{"snippet": {"title": "STORY"}}]}))]).instalar(self)
        self.assertEqual(youtube.conectar("http://localhost:8765/?code=4%2Fabc&scope=x"), "STORY")
        self.assertEqual(json.load(open(youtube.ARCHIVO))["refresh_token"], "1//nuevo")

    @unittest.expectedFailure  # error #18
    def test_reconectar_gana_sobre_la_variable_vieja(self):
        HTTPFalso([("post", "oauth2.googleapis.com/token", Resp(200, {"refresh_token": "1//nuevo", "access_token": "a"})),
                   ("get", "youtube/v3/channels", Resp(200, {"items": []}))]).instalar(self)
        with mock.patch.dict(os.environ, {"YOUTUBE_REFRESH_TOKEN": "1//vencido"}):
            youtube.conectar("http://localhost:8765/?code=abc")
            self.assertEqual(youtube._refresh(), "1//nuevo")

    @unittest.expectedFailure  # error #18
    def test_titulo_sin_signos_que_youtube_rechaza(self):
        http = HTTPFalso(self.reglas()).instalar(self)
        youtube.subir(self.video, "Lo que <nadie> te dijo del mar\n\nDescripción con <b>")
        cuerpo = json.loads([k for m, u, k in http.llamadas if "upload/youtube" in u][0]["data"])
        self.assertNotRegex(cuerpo["snippet"]["title"] + cuerpo["snippet"]["description"], "[<>]")


class TikTok(Base):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.dict(os.environ, {"TIKTOK_CLIENT_KEY": "k", "TIKTOK_CLIENT_SECRET": "s"}),
                  mock.patch.object(tiktok.time, "sleep")):
            p.start()
            self.addCleanup(p.stop)
        json.dump({"access_token": "act.valido", "refresh_token": "rft.1", "vence": time.time() + 3600}, open(tiktok.ARCHIVO, "w"))
        self.video = os.path.join(self.tmp, "v.mp4")
        open(self.video, "wb").write(b"\x00" * 100)

    def reglas(self, estado):
        ok = {"code": "ok"}
        return [("post", "creator_info", Resp(200, {"data": {"privacy_level_options": ["SELF_ONLY", "PUBLIC_TO_EVERYONE"]}, "error": ok})),
                ("post", "video/init", Resp(200, {"data": {"publish_id": "p1", "upload_url": "https://subida.tiktok/x"}, "error": ok})),
                ("put", "subida.tiktok", Resp(201)),
                ("post", "status/fetch", Resp(200, {"data": estado, "error": ok}))]

    def test_publica_solo_para_mi_mientras_no_haya_auditoria(self):
        http = HTTPFalso(self.reglas({"status": "PUBLISH_COMPLETE", "publicaly_available_post_id": [123]})).instalar(self)
        self.assertTrue(tiktok.configurado())
        self.assertEqual(tiktok.subir(self.video, "Título\n\nDesc\n\nFuentes\nx"), "https://www.tiktok.com/@/video/123")
        init = [k for m, u, k in http.llamadas if "video/init" in u][0]["json"]
        self.assertEqual(init["post_info"]["privacy_level"], "SELF_ONLY")
        self.assertNotIn("Fuentes", init["post_info"]["title"])

    def test_falla_de_tiktok(self):
        HTTPFalso(self.reglas({"status": "FAILED", "fail_reason": "duration"})).instalar(self)
        with self.assertRaises(RuntimeError):
            tiktok.subir(self.video, "t\n")

    def test_token_vencido_se_renueva(self):
        json.dump({"access_token": "viejo", "refresh_token": "rft.1", "vence": 0}, open(tiktok.ARCHIVO, "w"))
        HTTPFalso([("post", "oauth/token", Resp(200, {"access_token": "nuevo", "refresh_token": "rft.2", "expires_in": 86400}))]).instalar(self)
        self.assertEqual(tiktok._acceso(), "nuevo")
        self.assertEqual(json.load(open(tiktok.ARCHIVO))["refresh_token"], "rft.2")

    @unittest.expectedFailure  # error #19
    def test_si_sigue_procesando_no_lo_reporta_como_publicado(self):
        HTTPFalso(self.reglas({"status": "PROCESSING_UPLOAD"})).instalar(self)
        with self.assertRaises(RuntimeError):
            tiktok.subir(self.video, "t\n")  # hoy regresa https://www.tiktok.com/ y el bot pone ✅
