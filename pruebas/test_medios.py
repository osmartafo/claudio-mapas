"""Errores medios 15 a 27 de la auditoría: casos que las pruebas anteriores no cubrían."""
from pruebas import _entorno
from pruebas._entorno import Base, BotTG, HTTPFalso, Resp, correr
import glob, json, os, sys, types, unittest
from unittest import mock

import requests
from story import ajustes, bot, charla, datos, fabrica, facebook, guion_ficcion, monitor, tiktok, voz, youtube


class Ajustes(Base):
    def test_un_archivo_ilegible_se_recupera_del_respaldo_y_se_guarda_aparte(self):
        ajustes.anotar_tema("Uno")
        ajustes.anotar_tema("Dos")
        open(ajustes.ARCHIVO, "w").write("\x00\x00basura")
        with self.assertLogs(level="ERROR"):
            self.assertEqual(ajustes.temas_hechos(), ["Uno", "Dos"])
        self.assertEqual(len(glob.glob(ajustes.ARCHIVO + ".danado-*")), 1)
        self.assertEqual(ajustes.temas_hechos(), ["Uno", "Dos"])  # la segunda lectura ya no está dañada

    def test_guardar_a_medias_no_rompe_el_archivo(self):
        ruta = os.path.join(self.tmp, "x.json")
        datos.guardar_json(ruta, {"a": 1})
        with self.assertRaises(TypeError):
            datos.guardar_json(ruta, {"a": object()})
        self.assertEqual(json.load(open(ruta)), {"a": 1})
        self.assertEqual(os.listdir(self.tmp).count("x.json"), 1)
        self.assertEqual([f for f in os.listdir(self.tmp) if f.endswith(".tmp")], [])


class Charla(Base):
    def test_si_la_api_falla_el_mensaje_no_se_queda_en_el_historial(self):
        with mock.patch.object(charla, "_responder", side_effect=RuntimeError("sin red")):
            with self.assertRaises(RuntimeError):
                charla.responder("c1", "hola")
        self.assertEqual(list(charla.historial["c1"]), [])

    def test_pedido_acepta_texto_y_rechaza_lo_que_no_es_tema(self):
        self.assertEqual(charla._pedido("Alaska"), {"tema": "Alaska"})
        for malo in (None, "", "null", [], 3, {"tema": None}, {"tema": " "}, True):
            self.assertIsNone(charla._pedido(malo), malo)


class Voz(Base):
    def test_acotaciones(self):
        def palabras(t):
            n = list(range(len(t)))
            return [w["p"] for w in voz.a_palabras(*voz.sin_acotaciones(list(t), n, n))]
        self.assertEqual(palabras("[en voz baja] Ya no[sighs]duele."), ["Ya", "no", "duele."])
        self.assertEqual(palabras("Se fue [ayer"), ["Se", "fue", "ayer"], "un corchete sin cerrar no borra la frase")


class Ficcion(Base):
    def test_dos_puntos_que_no_son_un_nombre(self):
        self.assertFalse(guion_ficcion._es_nombre("Eran las 2", {}))
        self.assertFalse(guion_ficcion._es_nombre("Solo dijo una cosa antes de irse", {}))
        self.assertTrue(guion_ficcion._es_nombre("Ana", {}))
        self.assertTrue(guion_ficcion._es_nombre("narrador", {}))

    def test_personajes_como_texto_o_repetidos(self):
        p = guion_ficcion._normalizar_personajes(["José Luis", {"nombre": "José Luis"}, {}, None, 4])
        self.assertEqual([x["id"] for x in p[:2]], ["jose_luis", "jose_luis_b"])


class YouTube(Base):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.dict(os.environ, {"YOUTUBE_CLIENT_ID": "c", "YOUTUBE_CLIENT_SECRET": "s"}), mock.patch.object(youtube.time, "sleep")):
            p.start()
            self.addCleanup(p.stop)
        self.video = os.path.join(self.tmp, "v.mp4")
        open(self.video, "wb").write(bytes(range(100)))
        json.dump({"refresh_token": "1//archivo"}, open(youtube.ARCHIVO, "w"))

    def reglas(self, puts):
        return [("post", "oauth2.googleapis.com/token", Resp(200, {"access_token": "ya29.a"})),
                ("post", "upload/youtube/v3/videos", Resp(200, {}, headers={"Location": "https://subida.example/abc"})),
                ("put", "subida.example", puts)]

    def test_si_se_corta_sigue_donde_iba_sin_abrir_otra_subida(self):
        cuerpos = []

        def final(url, k):
            cuerpos.append((k["headers"]["Content-Range"], k["data"].read()))
            return Resp(200, {"id": "v9"})
        # un corte de red, YouTube dice que ya tiene 40 bytes, y se manda solo el resto
        http = HTTPFalso(self.reglas([requests.ConnectionError("corte"), Resp(308, headers={"Range": "bytes=0-39"}), final])).instalar(self)
        self.assertTrue(youtube.subir(self.video, "t\n").endswith("/v9"))
        self.assertEqual(http.cuantas("post", "upload/youtube"), 1)
        self.assertEqual(cuerpos, [("bytes 40-99/100", bytes(range(40, 100)))])

    def test_corte_despues_del_ultimo_byte_no_sube_dos_veces(self):
        http = HTTPFalso(self.reglas([Resp(503, texto="x"), Resp(200, {"id": "v1"})])).instalar(self)
        self.assertTrue(youtube.subir(self.video, "t\n").endswith("/v1"))
        self.assertEqual(http.cuantas("post", "upload/youtube"), 1)

    def test_horizontal_no_lleva_shorts(self):
        http = HTTPFalso(self.reglas(Resp(200, {"id": "v1"}))).instalar(self)
        self.assertEqual(youtube.subir(self.video, "Tema\n", horizontal=True), "https://www.youtube.com/watch?v=v1")
        cuerpo = json.loads([k for m, u, k in http.llamadas if "upload/youtube" in u][0]["data"])
        self.assertNotIn("#shorts", cuerpo["snippet"]["title"].lower())

    def test_si_el_permiso_del_archivo_vencio_prueba_el_de_la_variable(self):
        usados = []

        def token(url, k):
            usados.append(k["data"]["refresh_token"])
            return Resp(200, {"access_token": "ya29.v"}) if usados[-1] == "1//variable" else Resp(400, {"error": "invalid_grant"})
        HTTPFalso([("post", "oauth2.googleapis.com/token", token)]).instalar(self)
        with mock.patch.dict(os.environ, {"YOUTUBE_REFRESH_TOKEN": "1//variable"}):
            self.assertEqual(youtube._acceso(), "ya29.v")
        self.assertEqual(usados, ["1//archivo", "1//variable"])


class TikTok(Base):
    def test_seguimiento_avisa_y_no_deja_subir_dos_veces(self):
        app, video = types.SimpleNamespace(bot=BotTG()), os.path.join(self.tmp, "v.mp4")
        respuestas = [None, requests.ConnectionError("corte"), "https://www.tiktok.com/@story/video/5"]
        with mock.patch.dict(bot.publicados, clear=True), mock.patch.object(bot.asyncio, "sleep", mock.AsyncMock()), \
                mock.patch.object(tiktok, "subir", side_effect=tiktok.EnProceso("p1", "story")) as subir, \
                mock.patch.object(tiktok, "estado", side_effect=respuestas):
            async def todo():
                lineas, _ = await bot.publicar_en(["tt"], video, "t", chat=111, app=app)
                otra, _ = await bot.publicar_en(["tt"], video, "t", chat=111, app=app)  # segundo toque
                while bot._tareas:
                    await bot.asyncio.wait(set(bot._tareas))
                return lineas, otra
            lineas, otra = correr(todo())
            self.assertEqual(bot.publicados[video], {"tt": "https://www.tiktok.com/@story/video/5"})
        self.assertTrue(lineas[0].startswith("⏳") and otra[0].startswith("⏳"))
        self.assertEqual(subir.call_count, 1)
        self.assertNotIn((video, "tt"), bot._subiendo)

    def test_tras_reiniciar_pregunta_por_el_pendiente_antes_de_subir(self):
        with mock.patch.dict(bot.publicados, {"v": {"tt_pendiente": "p1|story"}}, clear=True), \
                mock.patch.object(tiktok, "estado", return_value="https://t/1") as est, mock.patch.object(tiktok, "subir") as subir:
            self.assertEqual(correr(bot._subir_tiktok("v", "t")), "https://t/1")
            est.assert_called_once_with("p1", "story")
            subir.assert_not_called()

    def test_respuesta_que_no_es_json(self):
        HTTPFalso([("post", "status/fetch", Resp(502, texto="<html>Bad gateway"))]).instalar(self)
        with self.assertRaisesRegex(RuntimeError, "TikTok dijo 502"):
            tiktok.estado("p", token="t")


class Meta(Base):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.dict(os.environ, {"FACEBOOK_PAGE_ID": "pag", "FACEBOOK_PAGE_TOKEN": "EAA" + "x" * 90, "INSTAGRAM_ID": "ig1"}),
                  mock.patch.dict(facebook._cache, clear=True), mock.patch.dict(facebook._subidos, clear=True), mock.patch.object(facebook.time, "sleep"),
                  mock.patch.object(facebook, "_duracion", return_value=40.0), mock.patch.object(facebook, "_copia_para_instagram", side_effect=lambda r, *a: r)):
            p.start()
            self.addCleanup(p.stop)
        self.video = os.path.join(self.tmp, "v.mp4")
        open(self.video, "wb").write(b"0" * 10)

    def reel(self, finales, estado):
        return HTTPFalso([("get", "/v21.0/pag", Resp(200, {"access_token": "EAAp"})), ("get", "/v21.0/v1", Resp(200, {"status": estado})),
                          ("post", "/pag/video_reels", [Resp(200, {"video_id": "v1"})] + finales),
                          ("post", "rupload.facebook.com", Resp(200, {}))]).instalar(self)

    def test_corte_al_cerrar_pero_el_reel_si_salio(self):
        http = self.reel([requests.Timeout("corte")], {"publishing_phase": {"status": "complete"}})
        self.assertTrue(facebook.publicar_reel(self.video, "t").endswith("/v1"))
        self.assertEqual(http.cuantas("post", "/pag/video_reels"), 2)

    def test_corte_al_cerrar_y_no_salio_repite_solo_el_cierre(self):
        http = self.reel([Resp(500, {"error": {"message": "x"}}), Resp(200, {})], {"publishing_phase": {"status": "not_started"}})
        facebook.publicar_reel(self.video, "t")
        self.assertEqual(http.cuantas("post", "rupload"), 1, "el video no se sube dos veces")

    def test_token_vencido_no_repite_instagram(self):
        http = HTTPFalso([("get", "/v21.0/pag", Resp(200, {"access_token": "EAAp"})),
                          ("post", "/ig1/media", Resp(400, {"error": {"code": 190, "message": "expired"}}))]).instalar(self)
        with self.assertRaisesRegex(RuntimeError, "expired"):
            facebook.publicar_instagram(self.video, "t")
        self.assertEqual(http.cuantas("post", "/ig1/media"), 1)


class Monitor(Base):
    def test_rangos(self):
        self.assertEqual(monitor._rango("bytes=0-9", 100), (0, 9))
        self.assertEqual(monitor._rango("bytes=90-", 100), (90, 99))
        self.assertEqual(monitor._rango("bytes=-10", 100), (90, 99))
        self.assertIs(monitor._rango("bytes=100-", 100), False)
        for malo in (None, "", "bytes=-", "bytes=a-b", "bytes=9-2", "bytes=0-1,5-6"):
            self.assertIsNone(monitor._rango(malo, 100), malo)

    def test_errores_solo_con_la_clave_correcta(self):
        web = types.SimpleNamespace(headers={}, path="/errores?clave=buena")
        with mock.patch.dict(os.environ, {"STORY_MONITOR_CLAVE": "buena"}):
            self.assertTrue(monitor._Web._con_clave(web))
            web.path = "/errores?clave=mala"
            self.assertFalse(monitor._Web._con_clave(web))
        web.path = "/errores?clave="
        self.assertFalse(monitor._Web._con_clave(web), "sin la variable nadie entra")


class TextosPublicos(Base):
    def test_limpia_lo_que_escribe_la_ia(self):
        t, d, f = fabrica.textos_publicos({"titulo": "Mira <b>esto</b>\nya https://malo.com/x", "descripcion": "Sigue a @otro en www.malo.com y malo.net/oferta. Dato #real",
                                           "fuentes": ["https://www.unam.mx/a?b=1", "NASA (https://nasa.gov/x)", "Un libro", "unam.mx", 7]}, "tema")
        for x in (t, d):
            self.assertNotRegex(x, r"[<>@]|https?:|malo\.")
        self.assertIn("#real", d)
        self.assertEqual(f, ["unam.mx", "nasa.gov"])

    def test_titulo_largo_o_vacio(self):
        t, _, f = fabrica.textos_publicos({"titulo": "palabra " * 40, "fuentes": None}, "tema")
        self.assertLessEqual(len(t), 100)
        self.assertEqual(f, [])
        self.assertEqual(fabrica.textos_publicos({}, "Mi tema")[0], "Mi tema")


class Piloto(Base):
    def setUp(self):
        super().setUp()
        self.video = os.path.join(self.tmp, "v.mp4")
        open(self.video, "wb").write(b"0" * 100)
        self.app = types.SimpleNamespace(bot=BotTG())
        for p in (mock.patch.dict(bot.hechos, clear=True), mock.patch.dict(bot.contador), mock.patch.object(bot.facebook, "configurado", return_value=True),
                  mock.patch.object(bot.youtube, "configurado", return_value=False), mock.patch.object(bot.tiktok, "configurado", return_value=False)):
            p.start()
            self.addCleanup(p.stop)
        ajustes.fijar_piloto(activo=True, chat=111)
        ajustes.guardar_ideas_piloto(["¿Por qué bostezamos?"])

    def test_con_visto_bueno_no_publica_y_manda_el_boton(self):
        ajustes.fijar_piloto(visto_bueno=True)
        with mock.patch.object(bot, "hacer_video", return_value=(self.video, "T\n\nD")), mock.patch.object(bot, "publicar_en", new=mock.AsyncMock()) as pub:
            correr(bot.piloto_uno(self.app, 111))
        pub.assert_not_awaited()
        self.assertIn("video", [x[0] for x in self.app.bot.enviados])
        self.assertIsNone(ajustes.piloto()["en_curso"])

    def test_durante_la_produccion_queda_anotado_lo_que_hace(self):
        visto = []

        def hacer(*a):
            visto.append(ajustes.piloto()["en_curso"]["tema"])
            raise RuntimeError("x")
        with mock.patch.object(bot, "hacer_video", side_effect=hacer), self.assertLogs(level="ERROR"):
            correr(bot.piloto_uno(self.app, 111))
        self.assertEqual(visto, ["¿Por qué bostezamos?"])
        self.assertIsNone(ajustes.piloto()["en_curso"])

    def test_al_reiniciar_avisa_del_video_cortado_una_vez(self):
        ajustes.fijar_piloto(en_curso={"tema": "Alaska", "desde": 1})
        app = types.SimpleNamespace(bot=BotTG())
        correr(bot.avisar_actualizacion(app))
        self.assertTrue(any("Alaska" in str(x) for x in app.bot.enviados))
        app.bot.enviados.clear()
        correr(bot.avisar_actualizacion(app))
        self.assertFalse(any("Alaska" in str(x) for x in app.bot.enviados))


class Render(Base):
    def test_si_un_cuadro_truena_no_queda_ffmpeg_ni_archivo_a_medias(self):
        from story import motor
        procesos, popen = [], motor.subprocess.Popen

        def abrir(cmd, **k):
            procesos.append(popen([sys.executable, "-c", "import sys; sys.stdin.buffer.read()"], **k))
            open(cmd[-1], "wb").close()
            return procesos[-1]
        s = types.SimpleNamespace(W=8, H=8, duracion=1.0, dibujar=mock.Mock(side_effect=RuntimeError("cuadro roto")))
        salida = os.path.join(self.tmp, "x.mp4")
        with mock.patch.object(motor.subprocess, "Popen", side_effect=abrir):
            with self.assertRaisesRegex(RuntimeError, "cuadro roto"):
                motor.Short.render(s, salida)
        self.assertIsNotNone(procesos[0].poll())
        self.assertEqual(os.listdir(self.tmp), [x for x in os.listdir(self.tmp) if not x.endswith(".mp4")])


class Catalogo(Base):
    """El modelo más popular de una categoría no siempre es el objeto: "guitar" daba a Stitch y "blanket" un cadáver."""
    def _primero(self, categoria, *modelos):
        from story import catalogo
        ind = {categoria: [dict(uid=n, nombre=n, ruta="r", licencia="by", autor="a", url="u", p=p, tam=t) for n, p, t in modelos]}
        with mock.patch.object(catalogo, "indice", return_value=ind), mock.patch.object(catalogo, "_bajar", side_effect=lambda m: m["uid"]):
            return catalogo.obtener(categoria)

    def test_no_salen_personajes_ajenos(self):
        self.assertEqual(self._primero("guitar", ("Stitch", 9000, 1_000_000), ("Guitar", 50, 6_000_000)), "Guitar")
        self.assertIsNone(self._primero("blanket", ("Corpse", 9000, 3_000_000)))

    def test_prefiere_el_objeto_real_al_de_juguete(self):
        self.assertEqual(self._primero("cup", ("Lowpoly cup", 900, 1_000_000), ("Cup of Coffee", 100, 5_000_000), ("Planos", 999, 5_000_000)), "Cup of Coffee")



if __name__ == "__main__":
    unittest.main()