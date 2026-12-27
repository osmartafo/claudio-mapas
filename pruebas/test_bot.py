"""bot.py con Telegram simulado: permisos, comandos, botones, producción y publicación."""
from pruebas import _entorno
from pruebas._entorno import Base, actualizacion, contexto, correr
import asyncio, os, unittest
from types import SimpleNamespace
from unittest import mock

import requests
from story import bot, ajustes, monitor, charla


def textos(msg):
    return " ".join(str(t) for _, t, _ in msg.enviados)


async def y_esperar(corrutina):
    """Corre el manejador y deja avanzar las tareas que lanzó (producir va con create_task)."""
    r = await corrutina
    for _ in range(5):
        await asyncio.sleep(0)
    return r


class BaseBot(Base):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(bot, "PERMITIDOS", {111}), mock.patch.dict(bot.hechos, clear=True),
                  mock.patch.dict(bot.ideas_guardadas, clear=True), mock.patch.dict(bot.contador),
                  mock.patch.dict(bot.ideas_modo, clear=True),
                  mock.patch.dict(bot.estado, {"ahora": None, "inicio": 0.0, "en_fila": 0}),
                  mock.patch.dict(bot.formato, clear=True), mock.patch.dict(monitor.estado_bot, {"ahora": None}),
                  mock.patch.object(bot, "_tocados", set()), mock.patch.object(bot, "_subiendo", set()),
                  mock.patch.object(bot.facebook, "configurado", return_value=True),
                  mock.patch.object(bot.youtube, "configurado", return_value=True),
                  mock.patch.object(bot.tiktok, "configurado", return_value=False)):
            p.start()
            self.addCleanup(p.stop)
        charla.historial.clear()
        self.video = os.path.join(self.tmp, "video.mp4")
        open(self.video, "wb").write(b"\x00" * 1000)


class Permisos(BaseBot):
    def test_autorizado(self):
        self.assertTrue(bot.autorizado(actualizacion(111)))
        self.assertFalse(bot.autorizado(actualizacion(999)))

    def test_sin_lista_de_usuarios_nadie_entra(self):
        with mock.patch.object(bot, "PERMITIDOS", set()):
            self.assertFalse(bot.autorizado(actualizacion(999)), "con TELEGRAM_USUARIOS vacía cualquiera usa el bot")

    def test_extrano_no_platica_ni_gasta(self):
        u, ctx = actualizacion(999, "hazme un video de Alaska"), contexto()
        with mock.patch.object(charla, "responder") as resp:
            correr(bot.texto_libre(u, ctx))
        resp.assert_not_called()
        self.assertEqual(u.message.enviados, [])

    def test_extrano_no_usa_botones(self):
        bot.ideas_guardadas[1] = "Alaska"
        u, ctx = actualizacion(999, datos="idea:1"), contexto()
        with mock.patch.object(bot, "producir") as prod:
            correr(bot.botones(u, ctx))
        prod.assert_not_called()

    def test_extrano_no_produce_con_comandos(self):
        for cmd in (bot.cmd_video, bot.cmd_horizontal, bot.cmd_esqueleto, bot.cmd_auditar, bot.cmd_piloto, bot.cmd_estilo):
            u, ctx = actualizacion(999, "/x tema largo"), contexto(["tema"])
            with mock.patch.object(bot, "producir") as prod, mock.patch.object(bot.guionista, "esqueleto") as esq:
                correr(cmd(u, ctx))
            prod.assert_not_called()
            esq.assert_not_called()

    def test_extrano_no_pide_ideas_a_la_ia(self):
        u, ctx = actualizacion(999, "/ideas"), contexto()
        with mock.patch.object(charla, "responder", return_value=("ok", None, [])) as resp:
            correr(bot.cmd_ideas(u, ctx))
        resp.assert_not_called()


class Comandos(BaseBot):
    def test_ayuda_estado_y_formato(self):
        for manejador, palabra in ((bot.ayuda, "Cómo usarme"), (bot.ver_estado, "Estado"), (bot.cmd_formato, "formato")):
            u = actualizacion(111)
            correr(manejador(u, contexto()))
            self.assertIn(palabra, textos(u.message))

    def test_inicio_muestra_menu(self):
        u = actualizacion(111, "/start")
        with mock.patch.object(bot, "BANNER", "/no/existe.jpg"):
            correr(bot.inicio(u, contexto()))
        self.assertIn("Bienvenido", textos(u.message))
        self.assertIn("111", textos(u.message))

    def test_video_sin_tema_pregunta_el_tema(self):
        u = actualizacion(111, "/video")
        correr(bot.cmd_video(u, contexto([])))
        self.assertIn("¿De qué quieres el video?", textos(u.message))

    def test_boton_de_formato(self):
        u = actualizacion(111, datos="fmt:horizontal")
        correr(bot.botones(u, contexto()))
        self.assertTrue(bot.es_horizontal(111))

    def test_boton_del_piloto_enciende_y_guarda_el_chat(self):
        u = actualizacion(111, datos="pil:onoff")
        correr(bot.botones(u, contexto()))
        p = ajustes.piloto()
        self.assertTrue(p["activo"])
        self.assertEqual(p["chat"], 111)

    def test_boton_de_video_viejo_avisa(self):
        u = actualizacion(111, datos="yt:77")
        with mock.patch.object(bot.youtube, "subir") as subir:
            correr(bot.botones(u, contexto()))
        subir.assert_not_called()
        self.assertIn("antes de una actualización", textos(u.callback_query.message))

    def test_ideas_de_la_ia_con_botones(self):
        u, ctx = actualizacion(111, bot.B_IDEAS), contexto()
        ideas = [f"¿Por qué el objeto {i} tiene una ranura?" for i in range(8)]
        with mock.patch.object(charla, "responder", return_value=("Van", None, ideas)):
            correr(bot.texto_libre(u, ctx))
        botones = u.message.enviados[-1][2]["reply_markup"].inline_keyboard
        self.assertEqual(len(botones), 10)  # 8 ideas, más ideas y menú
        self.assertEqual(set(ajustes.ideas_dadas()), set(ideas))

    def test_ideas_del_banco_si_la_ia_falla(self):
        u, ctx = actualizacion(111, bot.B_IDEAS), contexto()
        with mock.patch.object(charla, "responder", side_effect=RuntimeError("sin red")), self.assertLogs(level="ERROR"):
            correr(bot.texto_libre(u, ctx))
        self.assertGreaterEqual(len(u.message.enviados[-1][2]["reply_markup"].inline_keyboard), 4)

    def test_platica_que_pide_video_lo_produce_con_el_tipo(self):
        u, ctx = actualizacion(111, "hazme el de Alaska"), contexto()
        with mock.patch.object(charla, "responder", return_value=("Va", {"tema": "Alaska", "modo": "mapas"}, [])), \
                mock.patch.object(bot, "producir", new=mock.AsyncMock()) as prod:
            correr(y_esperar(bot.texto_libre(u, ctx)))
        prod.assert_awaited_once()
        self.assertEqual(prod.await_args.args[2], "Alaska")
        self.assertEqual(prod.await_args.kwargs["forzar"]["modo"], "mapas")

    # antes fallaba, error #22
    def test_platica_con_video_como_texto_no_truena(self):
        u, ctx = actualizacion(111, "hazme el de Alaska"), contexto()
        with mock.patch.object(charla, "responder", return_value=("Va", "Alaska", [])), \
                mock.patch.object(bot, "producir", new=mock.AsyncMock()) as prod:
            correr(y_esperar(bot.texto_libre(u, ctx)))
        prod.assert_awaited_once()
        self.assertEqual(prod.await_args.args[2], "Alaska")


class Produccion(BaseBot):
    def hacer(self, tema, horizontal, aviso, nuevo, forzar):
        aviso(1, "", 0.5)
        return self.video, "Título del video\n\nDescripción"

    def test_video_terminado_se_manda_con_botones(self):
        u, ctx = actualizacion(111), contexto()
        with mock.patch.object(bot, "hacer_video", side_effect=self.hacer):
            correr(bot.producir(u, ctx, "Alaska"))
        tipos = [t for t, _, _ in u.message.enviados]
        self.assertIn("video", tipos)
        self.assertIn("Alaska", ajustes.temas_hechos())
        self.assertEqual(bot.hechos[bot.contador["video"]][2], "Alaska")
        self.assertIsNone(bot.estado["ahora"])
        self.assertFalse(bot.cola.locked())

    def test_si_falla_ofrece_reintentar(self):
        u, ctx = actualizacion(111), contexto()
        with mock.patch.object(bot, "hacer_video", side_effect=RuntimeError("credit balance is too low")), self.assertLogs(level="ERROR"):
            correr(bot.producir(u, ctx, "Alaska"))
        tarjeta = textos(u.message)
        self.assertNotIn("Alaska", ajustes.temas_hechos())
        self.assertIsNone(bot.estado["ahora"])

    def test_video_trabado_suelta_la_cola_y_avisa(self):  # error #6
        import time as _t
        u, ctx = actualizacion(111), contexto()
        with mock.patch.object(bot, "LIMITE_VIDEO", 0.2), mock.patch.object(bot, "hacer_video", side_effect=lambda *a: _t.sleep(1)), \
                self.assertLogs(level="ERROR"):
            correr(bot.producir(u, ctx, "Alaska"))
        self.assertFalse(bot.cola.locked())
        self.assertIsNone(bot.estado["ahora"])

    def test_si_telegram_se_tarda_vuelve_a_mandar_el_video(self):
        u, ctx = actualizacion(111), contexto()
        manda, fallas = u.message.reply_video, [bot.NetworkError("Timed out")]

        async def a_la_segunda(*a, **k):
            if fallas:
                raise fallas.pop()
            return await manda(*a, **k)
        u.message.reply_video = a_la_segunda
        with mock.patch.object(bot, "ESPERA_SUBIDA", 0), mock.patch.object(bot, "hacer_video", side_effect=self.hacer), self.assertLogs(level="WARNING"):
            correr(bot.producir(u, ctx, "Alaska"))
        self.assertEqual([t for t, _, _ in u.message.enviados].count("video"), 1)
        self.assertNotIn("falló", textos(u.message))

    def test_la_fila_queda_en_disco_y_se_borra_al_terminar(self):
        vistos = []

        def hacer(*a):
            vistos.extend(bot._leer_fila())
            return self.hacer(*a)
        with mock.patch.object(bot, "hacer_video", side_effect=hacer):
            correr(bot.producir(actualizacion(111), contexto(), "Alaska"))
        self.assertEqual([(p["tema"], p["fase"]) for p in vistos], [("Alaska", "haciendo")])
        self.assertEqual(bot._leer_fila(), [])

    def test_tras_un_reinicio_retoma_lo_pedido_y_avisa(self):
        bot.guardar_json(bot._ruta_fila(), [
            {"id": 1, "chat": 111, "tema": "Texas", "fase": "haciendo", "intentos": 0, "nuevo": True},
            {"id": 2, "chat": 111, "tema": "Llantas", "fase": "fila", "intentos": 0, "nuevo": True}])
        ctx = contexto()

        async def todo():
            await bot.retomar_fila(ctx.bot and SimpleNamespace(bot=ctx.bot))
            await asyncio.gather(*[t for t in asyncio.all_tasks() if t is not asyncio.current_task()])
        with mock.patch.object(bot, "hacer_video", side_effect=self.hacer) as hv:
            correr(todo())
        self.assertEqual([(c.args[0], c.args[3]) for c in hv.call_args_list], [("Texas", False), ("Llantas", True)])  # Texas reusa lo ya pagado
        self.assertEqual([x[0] for x in ctx.bot.enviados].count("video"), 2)
        self.assertIn("Me reinicié", ctx.bot.enviados[0][2])
        self.assertEqual(bot._leer_fila(), [])

    def test_un_video_que_tumba_al_bot_dos_veces_no_se_repite(self):
        bot.guardar_json(bot._ruta_fila(), [{"id": 1, "chat": 111, "tema": "Texas", "fase": "haciendo", "intentos": 1}])
        ctx = contexto()
        with mock.patch.object(bot, "hacer_video") as hv:
            correr(y_esperar(bot.retomar_fila(SimpleNamespace(bot=ctx.bot))))
        hv.assert_not_called()
        self.assertIn("dos veces", ctx.bot.enviados[0][2])
        self.assertEqual(bot._leer_fila(), [])

    def test_si_se_apaga_a_la_mitad_el_pedido_se_conserva(self):
        async def corta():
            t = asyncio.create_task(bot.producir(actualizacion(111), contexto(), "Alaska"))
            await asyncio.sleep(0.1)
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)
        import time as _t
        with mock.patch.object(bot, "hacer_video", side_effect=lambda *a: _t.sleep(0.3)):
            correr(corta())
        self.assertEqual([p["tema"] for p in bot._leer_fila()], ["Alaska"])

    def test_tipo_apagado_no_se_produce(self):
        u, ctx = actualizacion(111), contexto()
        with mock.patch.object(bot.generos, "APAGADOS", {"amor"}), mock.patch.object(bot, "hacer_video") as hv:
            correr(bot.producir(u, ctx, "Corto de amor: la playlist"))
        hv.assert_not_called()

    # antes fallaba, error #15
    def test_salud_deja_de_decir_produciendo_al_terminar(self):
        u, ctx = actualizacion(111), contexto()
        with mock.patch.object(bot, "hacer_video", side_effect=self.hacer):
            correr(bot.producir(u, ctx, "Alaska"))
        self.assertIsNone(monitor.estado_bot["ahora"])

    # error #14
    def test_tocar_una_idea_del_menu_de_tipo_no_deja_un_tema_pendiente(self):
        ctx = contexto()
        correr(bot.texto_libre(actualizacion(111, bot.B_CURIOSIDAD), ctx))
        idea = max(bot.ideas_guardadas)
        with mock.patch.object(bot, "producir", new=mock.AsyncMock()) as prod:
            correr(y_esperar(bot.botones(actualizacion(111, datos=f"idea:{idea}"), ctx)))
            with mock.patch.object(charla, "responder", return_value=("De nada", None, [])):
                correr(y_esperar(bot.texto_libre(actualizacion(111, "gracias, quedó muy bien"), ctx)))
        self.assertEqual(prod.await_count, 1, "el 'gracias' se volvió un video y se cobró")

    def test_tu_idea_tras_el_menu_pide_confirmar_y_usa_el_tipo(self):  # error #14
        ctx = contexto()
        correr(bot.texto_libre(actualizacion(111, bot.B_MAPA), ctx))
        u = actualizacion(111, "dame ideas de cocina")
        with mock.patch.object(bot, "producir", new=mock.AsyncMock()) as prod:
            correr(y_esperar(bot.texto_libre(u, ctx)))
            prod.assert_not_awaited()                     # escribir no cobra: hay que tocar el botón
            boton = u.message.enviados[-1][2]["reply_markup"].inline_keyboard[0][0]
            correr(y_esperar(bot.botones(actualizacion(111, datos=boton.callback_data), ctx)))
        prod.assert_awaited_once()
        self.assertEqual(prod.await_args.args[2], "dame ideas de cocina")
        self.assertEqual(prod.await_args.kwargs["forzar"]["modo"], "mapas")

    def test_el_tema_pendiente_vence(self):  # error #14
        ctx = contexto()
        correr(bot.texto_libre(actualizacion(111, bot.B_CURIOSIDAD), ctx))
        ctx.chat_data["modo_pendiente"]["hasta"] = 0
        with mock.patch.object(charla, "responder", return_value=("Hola", None, [])) as resp:
            correr(y_esperar(bot.texto_libre(actualizacion(111, "hola, ¿cómo vas?"), ctx)))
        resp.assert_called_once()

    def test_la_direccion_de_youtube_no_se_vuelve_tema(self):  # error #14
        ctx = contexto()
        correr(bot.texto_libre(actualizacion(111, bot.B_CURIOSIDAD), ctx))
        with mock.patch.object(bot.youtube, "parece_respuesta", return_value=True), \
                mock.patch.object(bot.youtube, "conectar", return_value="Mi canal") as con:
            correr(bot.texto_libre(actualizacion(111, "http://localhost/?code=abc"), ctx))
        con.assert_called_once()

    # antes fallaba, error #16
    def test_boton_de_idea_viejo_no_produce_otra_idea_tras_reiniciar(self):
        viejo = bot.botones_ideas(["Tema A"]).inline_keyboard[0][0].callback_data
        bot.ideas_guardadas.clear()            # así queda la memoria después de un reinicio
        bot.botones_ideas(["Tema B"])
        u = actualizacion(111, datos=viejo)
        with mock.patch.object(bot, "producir", new=mock.AsyncMock()) as prod:
            correr(y_esperar(bot.botones(u, contexto())))
        prod.assert_not_awaited()


class Publicar(BaseBot):
    def test_lineas_y_ligas(self):
        with mock.patch.object(bot.facebook, "publicar_reel", return_value="https://www.facebook.com/reel/1"), \
                mock.patch.object(bot.youtube, "subir", side_effect=RuntimeError("YouTube dijo 403: quotaExceeded")), \
                self.assertLogs(level="ERROR"):
            lineas, ligas = correr(bot.publicar_en(["fb", "yt"], self.video, "t"))
        self.assertTrue(lineas[0].startswith("✅"))
        self.assertTrue(lineas[1].startswith("❌") and "quotaExceeded" in lineas[1])
        self.assertEqual(ligas, [("Ver en 📘 Facebook", "https://www.facebook.com/reel/1")])

    def test_instagram_2207076_programa_reintentos(self):
        app = contexto().application
        with mock.patch.object(bot.facebook, "publicar_instagram", side_effect=RuntimeError("Meta dijo 400: 2207076")), \
                mock.patch.object(bot, "reintentar_instagram", new=mock.AsyncMock()) as re_, self.assertLogs(level="ERROR"):
            lineas, _ = correr(y_esperar(bot.publicar_en(["ig"], self.video, "t", chat=111, app=app)))
        re_.assert_awaited_once()
        self.assertIn("reintento", lineas[0])

    # error #4
    def test_el_token_no_sale_en_el_mensaje_de_error(self):
        err = requests.ConnectionError("HTTPSConnectionPool(host='graph.facebook.com', port=443): Max retries exceeded with "
                                       "url: /v21.0/123?fields=instagram_business_account&access_token=EAAsecreto123456789012345")
        with mock.patch.object(bot.facebook, "publicar_reel", side_effect=err), self.assertLogs(level="ERROR"):
            lineas, _ = correr(bot.publicar_en(["fb"], self.video, "t"))
        self.assertNotIn("EAAsecreto", lineas[0])

    # error #11
    def test_doble_toque_no_sube_dos_veces(self):
        bot.hechos[5] = (self.video, "Título\n\nDesc", "Alaska", False)
        with mock.patch.object(bot.youtube, "subir", return_value="https://youtube.com/shorts/x") as subir:
            for _ in range(2):
                correr(bot.botones(actualizacion(111, datos="yt:5"), contexto()))
        self.assertEqual(subir.call_count, 1)

    def test_doble_toque_en_meta_no_publica_dos_reels(self):  # error #11
        bot.hechos[6] = (self.video, "Título\n\nDesc", "Alaska", False)
        with mock.patch.object(bot.facebook, "publicar_reel", return_value="https://www.facebook.com/reel/1") as fb, \
                mock.patch.object(bot.facebook, "publicar_instagram", return_value="https://www.instagram.com/reel/1") as ig:
            for _ in range(2):
                correr(bot.botones(actualizacion(111, datos="meta:6"), contexto()))
        self.assertEqual((fb.call_count, ig.call_count), (1, 1))

    def test_subida_manual_a_youtube_cuenta_para_el_cupo(self):  # error #11
        bot.hechos[7] = (self.video, "Título\n\nDesc", "Alaska", False)
        with mock.patch.object(bot.youtube, "subir", return_value="https://youtube.com/shorts/x"):
            correr(bot.botones(actualizacion(111, datos="yt:7"), contexto()))
        self.assertEqual(ajustes.visto_hoy("yt", bot.dia_youtube()), 1)


class DobleToque(BaseBot):
    def test_idea_y_otra_version_se_producen_una_vez(self):  # error #11
        bot.contador["idea"] = 40
        datos = bot.botones_ideas(["Alaska"]).inline_keyboard[0][0].callback_data
        bot.hechos[8] = (self.video, "Título\n\nDesc", "Alaska", False)
        with mock.patch.object(bot, "producir", new=mock.AsyncMock()) as prod:
            for d in (datos, datos, "otra:8", "otra:8"):
                correr(y_esperar(bot.botones(actualizacion(111, datos=d), contexto())))
        self.assertEqual(prod.await_count, 2)

    def test_empezar_uno_del_piloto_dos_veces_hace_uno(self):  # error #11
        corriendo = asyncio.Event()

        async def lento(app, chat):
            await corriendo.wait()

        async def dos_toques():
            with mock.patch.object(bot, "piloto_uno", side_effect=lento) as uno:
                for _ in range(2):
                    await y_esperar(bot.botones(actualizacion(111, datos="pil:ya"), contexto()))
                corriendo.set()
                await y_esperar(asyncio.sleep(0))
                return uno.call_count
        with mock.patch.dict(bot.estado, {"piloto_ya": False}):
            self.assertEqual(correr(dos_toques()), 1)
            self.assertFalse(bot.estado["piloto_ya"])
